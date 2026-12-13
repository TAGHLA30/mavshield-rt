/*
 * The safety decision as the forwarder sees it. The detectors run either in
 * the same process (default) or, on QNX with option -m, in a second process
 * that is reached with MsgSend and restarted by a supervisor if it fails.
 */
#ifndef MAVSHIELD_ENGINE_H
#define MAVSHIELD_ENGINE_H

#include "detect.h"

typedef struct {
    reason_t reason;        /* verdict or alert */
    int anomaly;            /* the learned detector raised an alert */
    flight_state_t state;
} verdict_t;

typedef struct {
    int isolated;               /* detectors in their own process (QNX) */
    const char *self;           /* path of this program, to start the detector */
    const char *baseline_log;   /* or NULL */
} engine_config_t;

int engine_start(const engine_config_t *cfg);
void engine_stop(void);
verdict_t engine_gcs(const mavlink_message_t *msg, uint64_t source, int primary,
                     int64_t now_ms);
verdict_t engine_drone(const mavlink_message_t *msg, int64_t now_ms);
flight_state_t engine_state(int64_t now_ms);
/* For the status page: detector process id (0 = same process) and restarts. */
void engine_info(int *pid, unsigned *restarts);

/* Run the detectors on one message in this process (used by both modes). */
verdict_t engine_local_gcs(detector_t *d, const mavlink_message_t *msg,
                           uint64_t source, int primary, int64_t now_ms);
int engine_load_baseline(detector_t *d, const char *path);

#ifdef __QNX__
int ipc_start(const engine_config_t *cfg);
void ipc_stop(void);
/* kind: 0 = GCS message, 1 = drone message, 2 = ping (msg may be NULL).
 * Returns -1 if the detector did not answer. */
int ipc_call(int kind, const mavlink_message_t *msg, uint64_t source, int primary,
             int64_t now_ms, verdict_t *out);
void ipc_info(int *pid, unsigned *restarts);
/* main() of the detector process */
int detector_main(const char *name, const char *baseline_log);
#endif

#endif
