/*
 * Quarantine: blocked messages are never forwarded. We keep the last ones in
 * memory and write them to a log. Log output is limited per reason, so that a
 * flood of attacks cannot slow the gateway down with disk writes.
 */
#ifndef MAVSHIELD_QUARANTINE_H
#define MAVSHIELD_QUARANTINE_H

#include <stdint.h>
#include <stdio.h>

#include "detect.h"

#define QUARANTINE_SLOTS 64

typedef struct {
    int64_t ms;
    reason_t reason;
    mavlink_message_t msg;
} held_t;

typedef struct {
    held_t held[QUARANTINE_SLOTS];  /* ring: newest overwrite oldest */
    uint64_t blocked;
    uint64_t count[R_COUNT];
    FILE *log;
    int64_t window_ms[R_COUNT];
    unsigned lines[R_COUNT];
} quarantine_t;

/* `log_path` may be NULL. Returns -1 if the file cannot be opened. */
int quarantine_open(quarantine_t *q, const char *log_path);
void quarantine_add(quarantine_t *q, reason_t reason, const mavlink_message_t *msg,
                    const char *source, int64_t now_ms);
void quarantine_close(quarantine_t *q);  /* prints the totals */

#endif
