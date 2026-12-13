/*
 * MAVShield-RT: UDP proxy.
 *
 * Both sides send to us first; we learn their address from the first packet.
 * Every datagram is split into MAVLink frames. Only frames with a good CRC are
 * forwarded; everything else is dropped (fail closed). Messages from the GCS
 * side must also pass the detectors, or they go to quarantine.
 */
#include "proxy.h"

#include <arpa/inet.h>
#include <errno.h>
#include <netinet/in.h>
#include <poll.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

#include <ardupilotmega/mavlink.h>

#include "detect.h"
#include "eventlog.h"
#include "latency.h"
#include "logger.h"
#include "quarantine.h"
#include "rt.h"
#include "signing.h"
#include "status.h"

/* A peer keeps its "lock" until it is silent for this long. It is longer on the
 * GCS side: whoever takes that lock is allowed to send commands. */
static const int64_t peer_timeout_ms[2] = { 30000, 3000 };

typedef enum { SIDE_GCS = 0, SIDE_DRONE = 1 } side_t;

typedef struct {
    int fd;
    struct sockaddr_in peer;
    int has_peer;
    int64_t last_seen_ms;
    uint64_t received;   /* complete frames, good or bad */
    uint64_t forwarded;  /* frames received on this side and sent on */
    uint64_t bad;        /* broken frames (CRC, unknown ID) */
    uint64_t dropped;    /* datagrams from a stranger, or no destination yet */
} link_t;

static const char *const side_name[] = { "GCS", "DRONE" };

static detector_t detector;
static quarantine_t quarantine;
static latency_t latency;    /* GCS side: the security path */

static int64_t now_ms(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (int64_t)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
}

static int open_udp(uint16_t port)
{
    int fd = socket(AF_INET, SOCK_DGRAM, 0);
    if (fd < 0) {
        perror("socket");
        return -1;
    }

    struct sockaddr_in addr;
    memset(&addr, 0, sizeof addr);
    addr.sin_family = AF_INET;
    addr.sin_addr.s_addr = htonl(INADDR_ANY);
    addr.sin_port = htons(port);
    if (bind(fd, (struct sockaddr *)&addr, sizeof addr) < 0) {
        fprintf(stderr, "bind port %u: %s\n", (unsigned)port, strerror(errno));
        close(fd);
        return -1;
    }
    /* Room for bursts, so a flood does not push out good packets. */
    int rcvbuf = 1 << 20;
    setsockopt(fd, SOL_SOCKET, SO_RCVBUF, &rcvbuf, sizeof rcvbuf);
    return fd;
}

static int same_addr(const struct sockaddr_in *a, const struct sockaddr_in *b)
{
    return a->sin_addr.s_addr == b->sin_addr.s_addr && a->sin_port == b->sin_port;
}

/*
 * Lock the first sender as the peer of this link. Returns 1 if `from` is the
 * locked peer. A second sender cannot steal the replies while the peer is alive,
 * unless it proved who it is (`take` = valid signature).
 */
static int update_peer(link_t *l, side_t side, const struct sockaddr_in *from,
                       int take)
{
    int64_t now = now_ms();
    if (!l->has_peer || (take && !same_addr(&l->peer, from)) ||
        (!same_addr(&l->peer, from) && now - l->last_seen_ms > peer_timeout_ms[side])) {
        l->peer = *from;
        l->has_peer = 1;
        printf("[proxy] %s peer is %s:%u\n", side_name[side],
               inet_ntoa(from->sin_addr), (unsigned)ntohs(from->sin_port));
    }
    if (!same_addr(&l->peer, from))
        return 0;
    l->last_seen_ms = now;
    return 1;
}

static void forward(link_t *in, link_t *out, side_t side,
                    const mavlink_message_t *msg, int verbose)
{
    uint8_t wire[MAVLINK_MAX_PACKET_LEN];
    uint16_t len = mavlink_msg_to_send_buffer(wire, msg);

    if (!out->has_peer ||
        sendto(out->fd, wire, len, 0, (const struct sockaddr *)&out->peer,
               sizeof out->peer) != (ssize_t)len) {
        in->dropped++;
        return;
    }
    in->forwarded++;
    if (verbose)
        printf("[proxy] %s sys=%u msg=%u len=%u\n", side_name[side],
               (unsigned)msg->sysid, (unsigned)msg->msgid, (unsigned)len);
}

/* Run the detectors, then forward or quarantine. */
static void inspect(link_t *in, link_t *out, side_t side,
                    const mavlink_message_t *msg, const struct sockaddr_in *from,
                    int primary, int verbose)
{
    int64_t now = now_ms();

    if (side == SIDE_DRONE) {
        /* Alerts are reported; telemetry still goes to the operator. */
        reason_t alert = detect_drone_msg(&detector, msg, now);
        if (alert != R_ALLOW)
            quarantine_add(&quarantine, alert, msg, "drone", now);
    } else {
        uint64_t source = (uint64_t)ntohl(from->sin_addr.s_addr) << 16 |
                          ntohs(from->sin_port);
        reason_t reason = detect_gcs_msg(&detector, msg, source, primary, now);
        char name[32];
        snprintf(name, sizeof name, "%s:%u", inet_ntoa(from->sin_addr),
                 (unsigned)ntohs(from->sin_port));
        /* Rate-limited messages would only hide the normal pattern. */
        if (reason != R_RATE_LIMIT &&
            detect_anomaly(&detector, msg) != R_ALLOW)
            quarantine_add(&quarantine, R_ANOMALY, msg, name, now);
        if (reason != R_ALLOW) {
            quarantine_add(&quarantine, reason, msg, name, now);
            if (!reason_is_alert(reason))
                return;
        }
    }
    forward(in, out, side, msg, verbose);
}

static void print_state_changes(void)
{
    static flight_state_t last = FS_UNKNOWN;
    flight_state_t s = flight_state(&detector.flight, now_ms());
    if (s != last) {
        char text[64];
        snprintf(text, sizeof text, "flight state %s -> %s",
                 flight_state_name(last), flight_state_name(s));
        quarantine_note(&quarantine, text);
        last = s;
    }
}

static void publish_status(const link_t *links, int64_t start_ms)
{
    status_t s;
    memset(&s, 0, sizeof s);
    status_link_t *out[2] = { &s.gcs, &s.drone };
    for (int i = 0; i < 2; i++) {
        out[i]->received = links[i].received;
        out[i]->forwarded = links[i].forwarded;
        out[i]->bad = links[i].bad;
        out[i]->dropped = links[i].dropped;
    }
    s.blocked = quarantine.blocked;
    memcpy(s.by_reason, quarantine.count, sizeof s.by_reason);
    s.state = flight_state(&detector.flight, now_ms());
    s.start_ms = start_ms;
    status_publish(&s);
}

/* Read one datagram from `in` and check every good frame in it. */
static void handle_datagram(link_t *in, link_t *out, side_t side, int verbose)
{
    static uint8_t buf[65535];
    struct sockaddr_in from;
    socklen_t from_len = sizeof from;
    ssize_t n = recvfrom(in->fd, buf, sizeof buf, 0,
                         (struct sockaddr *)&from, &from_len);
    if (n <= 0)
        return;

    /* The drone link accepts one source only. Other sources on the GCS link are
     * still read, so that their messages are inspected. */
    /* With signing, the address proves nothing: only a signed message may
     * claim the GCS role (see below). */
    int signed_link = side == SIDE_GCS && signing_enabled();
    int primary = signed_link ? 0 : update_peer(in, side, &from, 0);
    if (!primary && side == SIDE_DRONE) {
        in->dropped++;
        return;
    }

    /* Fresh parser for each datagram: a broken or cut frame from one sender
     * can never change how the next sender's bytes are read. */
    mavlink_message_t rx, msg;
    mavlink_status_t state, status;
    memset(&rx, 0, sizeof rx);
    memset(&state, 0, sizeof state);
    if (side == SIDE_GCS)
        signing_attach(&state);

    uint64_t start = latency_now();
    for (ssize_t i = 0; i < n; i++) {
        uint8_t r = mavlink_frame_char_buffer(&rx, &state, buf[i], &msg, &status);
        if (r != MAVLINK_FRAMING_INCOMPLETE)
            in->received++;
        if (r == MAVLINK_FRAMING_BAD_SIGNATURE) {
            char name[32];
            snprintf(name, sizeof name, "%s:%u", inet_ntoa(from.sin_addr),
                     (unsigned)ntohs(from.sin_port));
            quarantine_add(&quarantine, R_BAD_SIGNATURE, &msg, name, now_ms());
            uint64_t end = latency_now();
            latency_add(&latency, latency_ns(start, end));
            start = end;
        } else if (r == MAVLINK_FRAMING_OK) {
            if (signed_link)
                primary = update_peer(in, side, &from, 1);
            inspect(in, out, side, &msg, &from, primary, verbose);
            /* parse + detect + send (or quarantine) of this message */
            uint64_t end = latency_now();
            if (side == SIDE_GCS)
                latency_add(&latency, latency_ns(start, end));
            start = end;
        } else if (r != MAVLINK_FRAMING_INCOMPLETE) {
            in->bad++;
            state.parse_state = MAVLINK_PARSE_STATE_IDLE;
        }
    }
}

int proxy_run(const proxy_config_t *cfg, const volatile sig_atomic_t *stop)
{
    link_t links[2];
    memset(links, 0, sizeof links);
    detect_init(&detector);
    if (cfg->key_file) {
        if (signing_load(cfg->key_file) < 0)
            return -1;
        printf("[signing] GCS messages must be signed\n");
    }
    latency_init(&latency);
    if (cfg->baseline_log) {
        long n = baseline_load(&detector.baseline, cfg->baseline_log);
        if (n < 0) {
            fprintf(stderr, "no usable training data in %s\n", cfg->baseline_log);
            return -1;
        }
        printf("[baseline] learned %ld transitions from %s\n", n, cfg->baseline_log);
    }
    if (quarantine_open(&quarantine, cfg->quarantine_log) < 0)
        return -1;

    links[SIDE_GCS].fd = open_udp(cfg->gcs_port);
    if (links[SIDE_GCS].fd < 0)
        return -1;
    links[SIDE_DRONE].fd = open_udp(cfg->drone_port);
    if (links[SIDE_DRONE].fd < 0) {
        close(links[SIDE_GCS].fd);
        return -1;
    }

    if (cfg->event_log && eventlog_open(cfg->event_log) < 0)
        return -1;
    eventlog_write(EVENT_INFO, "gateway started, signing %s",
                   signing_enabled() ? "required" : "not required");

    printf("[proxy] listening: GCS side udp/%u, drone side udp/%u\n",
           (unsigned)cfg->gcs_port, (unsigned)cfg->drone_port);

    struct pollfd fds[2] = {
        { links[SIDE_GCS].fd, POLLIN, 0 },
        { links[SIDE_DRONE].fd, POLLIN, 0 },
    };

    int64_t start_ms = now_ms(), written_ms = 0;
    publish_status(links, start_ms);
#ifdef __QNX__
    if (status_resmgr_start(cfg->priority ? PRIO_STATUS : 0) != 0)
        fprintf(stderr, "[status] running without /dev/mavshield\n");
#endif
    /* Screen, file and slog2 output happen on a lower-priority thread. */
    if (logger_start(quarantine_write, sizeof(qrecord_t),
                     cfg->priority ? PRIO_LOGGER : 0) != 0)
        fprintf(stderr, "[logger] no thread, writing directly\n");
    rt_set_self("safety", cfg->priority);

    while (!*stop) {
        print_state_changes();
        publish_status(links, start_ms);
        if (cfg->status_file && now_ms() - written_ms >= 1000) {
            written_ms = now_ms();
            status_write_file(cfg->status_file, written_ms);
        }
        if (poll(fds, 2, 200) <= 0)
            continue;
        if (fds[SIDE_GCS].revents & POLLIN)
            handle_datagram(&links[SIDE_GCS], &links[SIDE_DRONE], SIDE_GCS,
                            cfg->verbose);
        if (fds[SIDE_DRONE].revents & POLLIN)
            handle_datagram(&links[SIDE_DRONE], &links[SIDE_GCS], SIDE_DRONE,
                            cfg->verbose);
    }

    uint64_t lost = logger_stop();
    if (lost)
        printf("[logger] %llu lines dropped (queue full)\n", (unsigned long long)lost);
    publish_status(links, start_ms);
    if (cfg->status_file)
        status_write_file(cfg->status_file, now_ms());
    for (int s = 0; s < 2; s++) {
        printf("[proxy] %s: forwarded=%llu bad=%llu dropped=%llu\n", side_name[s],
               (unsigned long long)links[s].forwarded,
               (unsigned long long)links[s].bad,
               (unsigned long long)links[s].dropped);
        close(links[s].fd);
    }
    quarantine_close(&quarantine);
    eventlog_write(EVENT_INFO, "gateway stopped");
    eventlog_close();
    latency_print(&latency);
    if (cfg->latency_csv && latency_write_csv(&latency, cfg->latency_csv) != 0)
        return -1;
    return 0;
}
