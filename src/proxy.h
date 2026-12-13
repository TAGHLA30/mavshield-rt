/* MAVShield-RT: UDP proxy between the ground station (GCS) and the drone. */
#ifndef MAVSHIELD_PROXY_H
#define MAVSHIELD_PROXY_H

#include <signal.h>
#include <stdint.h>

typedef struct {
    uint16_t gcs_port;    /* UDP port the GCS sends to */
    uint16_t drone_port;  /* UDP port the drone sends to */
    int verbose;          /* print one line per forwarded message */
    int isolated;         /* QNX: detectors in a separate process (-m) */
    const char *self;     /* path of this program */
    int priority;         /* safety thread priority on QNX; 0 = keep default */
    const char *baseline_log;   /* normal-flight CSV to learn from, or NULL */
    const char *latency_csv;    /* histogram of GCS-side latency, or NULL */
    const char *key_file;       /* require signed GCS messages, or NULL */
    const char *event_log;      /* security events (ignored on QNX: slog2) */
    const char *status_file;    /* status as a text file (Linux), or NULL */
    const char *quarantine_log; /* CSV file for blocked messages, or NULL */
} proxy_config_t;

/* Run until *stop becomes non-zero. Returns 0 on clean exit, -1 on setup error. */
int proxy_run(const proxy_config_t *cfg, const volatile sig_atomic_t *stop);

#endif
