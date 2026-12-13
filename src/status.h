/*
 * Gateway status: a snapshot of the counters and the flight state, as text.
 * On QNX it is read with "cat /dev/mavshield" (src/resmgr_qnx.c). On Linux it
 * can be written to a file (option -S).
 */
#ifndef MAVSHIELD_STATUS_H
#define MAVSHIELD_STATUS_H

#include <stddef.h>
#include <stdint.h>

#include "detect.h"

typedef struct {
    uint64_t received;   /* complete MAVLink frames seen */
    uint64_t forwarded;
    uint64_t bad;        /* broken frame or bad CRC */
    uint64_t dropped;    /* stranger on the drone link, or no destination yet */
} status_link_t;

typedef struct {
    status_link_t gcs, drone;
    uint64_t blocked;
    uint64_t by_reason[R_COUNT];  /* blocked messages and alerts */
    flight_state_t state;
    int detector_pid;             /* 0: detectors run in this process */
    unsigned detector_restarts;
    int64_t start_ms;             /* monotonic time when the gateway started */
} status_t;

/* Called by the safety thread. Never waits: skips if a reader holds the lock. */
void status_publish(const status_t *s);
/* Write the latest snapshot as text. Returns the length. */
size_t status_format(char *out, size_t size, int64_t now_ms);
/* Replace `path` with the current text. Returns -1 on error. */
int status_write_file(const char *path, int64_t now_ms);

#ifdef __QNX__
/* Serve /dev/mavshield from its own thread. Returns -1 on error. */
int status_resmgr_start(int priority);
#endif

#endif
