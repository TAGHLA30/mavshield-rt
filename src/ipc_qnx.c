/*
 * Detectors in their own QNX process.
 *
 *   forwarder (sockets, parser, signing)  --MsgSend-->  detector (all rules)
 *        |  supervisor thread: posix_spawn + waitpid        MsgReceive/MsgReply
 *        +--------------------- restarts ------------------------^
 *
 * A detector that does not answer is killed and started again. While there is no
 * detector the forwarder fails closed.
 *
 * TimerTimeout() alone is not enough: once the server has received a message,
 * QNX asks the server to release a timed-out client, and a frozen server cannot.
 * So the supervisor also watches how long the current call takes.
 */
#ifdef __QNX__
#include <errno.h>
#include <pthread.h>
#include <signal.h>
#include <spawn.h>
#include <stdatomic.h>
#include <stdio.h>
#include <string.h>
#include <sys/dispatch.h>
#include <sys/neutrino.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#include "engine.h"
#include "eventlog.h"
#include "rt.h"

#define REPLY_TIMEOUT_NS 100000000ull   /* 100 ms */
#define WATCH_EVERY_US 20000
/* message types above the range QNX uses for I/O messages */
#define REQ_BASE 0x4000

typedef struct {
    uint16_t type;          /* REQ_BASE + kind; must be the first member */
    uint16_t primary;
    uint64_t source;
    int64_t now_ms;
    mavlink_message_t msg;
} request_t;

extern char **environ;

/* ---------------------------------------------------------------- detector */

int detector_main(const char *name, const char *baseline_log)
{
    static detector_t detector;
    detect_init(&detector);
    if (baseline_log && engine_load_baseline(&detector, baseline_log) != 0)
        return 1;
    signal(SIGINT, SIG_IGN);    /* Ctrl+C is for the forwarder; we follow it */

    name_attach_t *attach = name_attach(NULL, name, 0);
    if (!attach) {
        perror("name_attach");
        return 1;
    }
    for (;;) {
        union {
            struct _pulse pulse;
            request_t request;
        } in;
        int rcvid = MsgReceive(attach->chid, &in, sizeof in, NULL);
        if (rcvid == -1)
            continue;
        if (rcvid == 0) {
            if (in.pulse.code == _PULSE_CODE_DISCONNECT) {
                ConnectDetach(in.pulse.scoid);
                break;          /* the forwarder is gone */
            }
            continue;
        }
        if (in.request.type == _IO_CONNECT) {   /* sent by name_open() */
            MsgReply(rcvid, EOK, NULL, 0);
            continue;
        }
        if (in.request.type < REQ_BASE || in.request.type > REQ_BASE + 2) {
            MsgError(rcvid, ENOSYS);
            continue;
        }

        const request_t *r = &in.request;
        verdict_t v = { R_ALLOW, 0, FS_UNKNOWN };
        if (r->type == REQ_BASE) {
            v = engine_local_gcs(&detector, &r->msg, r->source, r->primary, r->now_ms);
        } else {
            if (r->type == REQ_BASE + 1)
                v.reason = detect_drone_msg(&detector, &r->msg, r->now_ms);
            v.state = flight_state(&detector.flight, r->now_ms);
        }
        MsgReply(rcvid, EOK, &v, sizeof v);
    }
    name_detach(attach, 0);
    return 0;
}

/* -------------------------------------------------- forwarder + supervisor */

static engine_config_t config;
static char name[32];
static atomic_int child;            /* detector pid, 0 while there is none */
static atomic_uint restarts;
static atomic_int stopping;
static atomic_ullong call_started;  /* ns; 0 while no call is waiting */
static int coid = -1;               /* used by the safety thread only */
static pthread_t supervisor;

static uint64_t monotonic_ns(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000000000u + (uint64_t)ts.tv_nsec;
}

/* Wait until the detector ends. Kill it if a call is waiting too long. */
static int watch(pid_t pid)
{
    int status = 0;
    for (;;) {
        pid_t ended = waitpid(pid, &status, WNOHANG);
        if (ended == pid || (ended == -1 && errno != EINTR))
            return status;
        uint64_t since = call_started;
        if (since && monotonic_ns() - since > REPLY_TIMEOUT_NS) {
            printf("[supervisor] detector does not answer, killing pid %d\n", (int)pid);
            eventlog_write(EVENT_ALERT, "detector does not answer, killing it");
            call_started = 0;
            kill(pid, SIGKILL);     /* also releases the blocked forwarder */
        }
        usleep(WATCH_EVERY_US);
    }
}

static void *supervise(void *arg)
{
    (void)arg;
    while (!stopping) {
        char *argv[] = { (char *)config.self, "-D", name,
                         config.baseline_log ? "-b" : NULL,
                         (char *)config.baseline_log, NULL };
        pid_t pid;
        int err = posix_spawn(&pid, config.self, NULL, NULL, argv, environ);
        if (err != 0) {
            fprintf(stderr, "[supervisor] cannot start detector: %s\n", strerror(err));
            sleep(1);
            continue;
        }
        child = pid;
        printf("[supervisor] detector started, pid %d\n", (int)pid);
        eventlog_write(EVENT_INFO, "detector started, pid %d", (int)pid);

        int status = watch(pid);
        child = 0;
        if (stopping)
            break;
        restarts++;
        printf("[supervisor] detector pid %d died (%s %d), restarting\n", (int)pid,
               WIFSIGNALED(status) ? "signal" : "exit",
               WIFSIGNALED(status) ? WTERMSIG(status) : WEXITSTATUS(status));
        eventlog_write(EVENT_ALERT, "detector died, restarting");
        usleep(100000);     /* never spin if it dies at once */
    }
    return NULL;
}

static void disconnect(void)
{
    if (coid != -1)
        name_close(coid);
    coid = -1;
}

int ipc_call(int kind, const mavlink_message_t *msg, uint64_t source, int primary,
             int64_t now_ms, verdict_t *out)
{
    if (coid == -1 && (coid = name_open(name, 0)) == -1)
        return -1;          /* not (yet) there */

    request_t r;
    memset(&r, 0, sizeof r);
    r.type = (uint16_t)(REQ_BASE + kind);
    r.primary = (uint16_t)primary;
    r.source = source;
    r.now_ms = now_ms;
    if (msg)
        r.msg = *msg;

    call_started = monotonic_ns();
    uint64_t timeout = REPLY_TIMEOUT_NS;     /* covers a call not yet received */
    TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, NULL,
                 &timeout, NULL);
    long rc = MsgSend(coid, &r, sizeof r, out, sizeof *out);
    int error = errno;
    call_started = 0;
    if (rc != -1)
        return 0;

    if (error == ETIMEDOUT && child > 0) {
        printf("[supervisor] detector does not answer, killing pid %d\n", (int)child);
        kill(child, SIGKILL);
    }
    disconnect();
    return -1;
}

int ipc_start(const engine_config_t *cfg)
{
    config = *cfg;
    snprintf(name, sizeof name, "mavshield_det_%d", (int)getpid());
    stopping = 0;
    /* above the safety thread, so a restart is not delayed by a flood */
    if (rt_start_thread(&supervisor, "supervisor", PRIO_SAFETY + 1, supervise, NULL) != 0)
        return -1;
    for (int i = 0; i < 300; i++) {     /* wait up to 3 s for the first one */
        if ((coid = name_open(name, 0)) != -1)
            return 0;
        usleep(10000);
    }
    fprintf(stderr, "detector process did not start\n");
    ipc_stop();
    return -1;
}

void ipc_stop(void)
{
    stopping = 1;
    disconnect();
    if (child > 0)
        kill(child, SIGKILL);   /* works on a frozen process; it has no files */
    pthread_join(supervisor, NULL);
}

void ipc_info(int *pid, unsigned *count)
{
    *pid = child;
    *count = restarts;
}
#else
typedef int ipc_qnx_unused;     /* nothing to build on other systems */
#endif
