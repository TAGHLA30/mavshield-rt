#include "engine.h"

#include <stdio.h>

static detector_t detector;     /* used when not isolated */
static int isolated;
static flight_state_t last_state = FS_UNKNOWN;

int engine_load_baseline(detector_t *d, const char *path)
{
    long n = baseline_load(&d->baseline, path);
    if (n < 0) {
        fprintf(stderr, "no usable training data in %s\n", path);
        return -1;
    }
    printf("[baseline] learned %ld transitions from %s\n", n, path);
    return 0;
}

verdict_t engine_local_gcs(detector_t *d, const mavlink_message_t *msg,
                           uint64_t source, int primary, int64_t now_ms)
{
    verdict_t v;
    v.reason = detect_gcs_msg(d, msg, source, primary, now_ms);
    /* Rate-limited messages would only hide the normal pattern. */
    v.anomaly = v.reason != R_RATE_LIMIT && detect_anomaly(d, msg) != R_ALLOW;
    v.state = flight_state(&d->flight, now_ms);
    return v;
}

int engine_start(const engine_config_t *cfg)
{
    isolated = cfg->isolated;
    if (isolated) {
#ifdef __QNX__
        return ipc_start(cfg);
#else
        fprintf(stderr, "-m (separate detector process) works on QNX only\n");
        return -1;
#endif
    }
    detect_init(&detector);
    return cfg->baseline_log ? engine_load_baseline(&detector, cfg->baseline_log) : 0;
}

void engine_stop(void)
{
#ifdef __QNX__
    if (isolated)
        ipc_stop();
#endif
}

verdict_t engine_gcs(const mavlink_message_t *msg, uint64_t source, int primary,
                     int64_t now_ms)
{
#ifdef __QNX__
    if (isolated) {
        verdict_t v;
        if (ipc_call(0, msg, source, primary, now_ms, &v) == 0) {
            last_state = v.state;
        } else {    /* no detector: fail closed */
            v.reason = detect_fail_closed(msg, primary);
            v.anomaly = 0;
            v.state = last_state = FS_UNKNOWN;
        }
        return v;
    }
#endif
    return engine_local_gcs(&detector, msg, source, primary, now_ms);
}

verdict_t engine_drone(const mavlink_message_t *msg, int64_t now_ms)
{
    verdict_t v = { R_ALLOW, 0, FS_UNKNOWN };
#ifdef __QNX__
    if (isolated) {
        /* telemetry goes to the operator even when the detector is down */
        if (ipc_call(1, msg, 0, 0, now_ms, &v) != 0)
            v.reason = R_ALLOW;
        last_state = v.state;
        return v;
    }
#endif
    v.reason = detect_drone_msg(&detector, msg, now_ms);
    v.state = flight_state(&detector.flight, now_ms);
    return v;
}

flight_state_t engine_state(int64_t now_ms)
{
    if (!isolated)
        return flight_state(&detector.flight, now_ms);
#ifdef __QNX__
    /* Ask again only now and then. The ping also finds a hung detector. */
    static int64_t asked_ms;
    if (now_ms - asked_ms >= 200) {
        verdict_t v;
        asked_ms = now_ms;
        last_state = ipc_call(2, NULL, 0, 0, now_ms, &v) == 0 ? v.state : FS_UNKNOWN;
    }
#endif
    return last_state;
}

void engine_info(int *pid, unsigned *restarts)
{
    *pid = 0;
    *restarts = 0;
#ifdef __QNX__
    if (isolated)
        ipc_info(pid, restarts);
#endif
}
