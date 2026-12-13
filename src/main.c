/* MAVShield-RT: command line entry point. */
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "engine.h"
#include "proxy.h"
#include "rt.h"

static volatile sig_atomic_t stop_flag;

static void on_signal(int sig)
{
    (void)sig;
    stop_flag = 1;
}

static int parse_port(const char *s, uint16_t *out)
{
    char *end;
    long v = strtol(s, &end, 10);
    if (*s == '\0' || *end != '\0' || v < 1 || v > 65535)
        return -1;
    *out = (uint16_t)v;
    return 0;
}

static void usage(const char *prog)
{
    fprintf(stderr,
            "usage: %s [-g gcs_port] [-d drone_port] [-b file] [-k file] [-q file] [-l file] [-s file] [-S file] [-P prio] [-m] [-v]\n"
            "  -g  UDP port for the ground station (default 14550)\n"
            "  -d  UDP port for the drone          (default 14560)\n"
            "  -b  learn normal traffic from this CSV (drone_sim.py --log)\n"
            "  -k  require MAVLink 2 signed GCS messages (key: 64 hex characters)\n"
            "  -q  write blocked messages to this CSV file\n"
            "  -l  on exit, write the latency histogram to this CSV file\n"
            "  -s  security event log (default mavshield-events.log; QNX uses slog2)\n"
            "  -S  write the status text to this file every second\n"
            "  -P  QNX: priority of the safety thread (default 20, 0 = no priorities)\n"
            "  -m  QNX: run the detectors in a separate, supervised process\n"
            "  -v  print every forwarded message\n",
            prog);
}

int main(int argc, char **argv)
{
    proxy_config_t cfg = { .gcs_port = 14550, .drone_port = 14560,
                           .event_log = "mavshield-events.log",
                           .priority = PRIO_SAFETY };
    int opt;
    const char *detector_name = NULL;   /* set in the detector process */
    cfg.self = argv[0];

    while ((opt = getopt(argc, argv, "g:d:b:k:q:l:s:S:P:D:mvh")) != -1) {
        switch (opt) {
        case 'g':
            if (parse_port(optarg, &cfg.gcs_port) == 0)
                break;
            usage(argv[0]);
            return 2;
        case 'd':
            if (parse_port(optarg, &cfg.drone_port) == 0)
                break;
            usage(argv[0]);
            return 2;
        case 'b':
            cfg.baseline_log = optarg;
            break;
        case 'l':
            cfg.latency_csv = optarg;
            break;
        case 'k':
            cfg.key_file = optarg;
            break;
        case 's':
            cfg.event_log = optarg;
            break;
        case 'S':
            cfg.status_file = optarg;
            break;
        case 'P': {
            int p = atoi(optarg);
            if (p >= 0 && p <= 63) {
                cfg.priority = p;
                break;
            }
            usage(argv[0]);
            return 2;
        }
        case 'm':
            cfg.isolated = 1;
            break;
        case 'D':
            detector_name = optarg;
            break;
        case 'q':
            cfg.quarantine_log = optarg;
            break;
        case 'v':
            cfg.verbose = 1;
            break;
        default:
            usage(argv[0]);
            return opt == 'h' ? 0 : 2;
        }
    }

    setvbuf(stdout, NULL, _IOLBF, 0);

#ifdef __QNX__
    if (detector_name)
        return detector_main(detector_name, cfg.baseline_log);
#else
    (void)detector_name;
#endif

    struct sigaction sa;
    memset(&sa, 0, sizeof sa);
    sa.sa_handler = on_signal;
    sigaction(SIGINT, &sa, NULL);
    sigaction(SIGTERM, &sa, NULL);

    return proxy_run(&cfg, &stop_flag) == 0 ? 0 : 1;
}
