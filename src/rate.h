/*
 * Rate guard: token buckets against flooding.
 *
 * Every source has its own buckets. The main ground station (the first one we
 * saw) does not share any bucket with other sources, so a flood from a stranger
 * cannot use up the operator's budget.
 */
#ifndef MAVSHIELD_RATE_H
#define MAVSHIELD_RATE_H

#include <stdint.h>

#define RATE_SOURCES 32
#define RATE_MSGIDS 64

typedef struct {
    double tokens;
    int64_t last_ms;
    int used;
} bucket_t;

typedef struct {
    uint64_t key;
    int64_t last_ms;
    bucket_t all;
    bucket_t commands;
} rate_source_t;

typedef struct {
    rate_source_t primary;
    rate_source_t others[RATE_SOURCES];
    bucket_t others_total;              /* all strangers together */
    uint32_t msgid[RATE_MSGIDS];
    bucket_t per_msgid[RATE_MSGIDS];    /* strangers only, per message ID */
} rate_t;

void rate_init(rate_t *r);
/* Returns 1 if the message is within the limits, 0 if it must be blocked. */
int rate_allow(rate_t *r, uint64_t source, int primary, uint32_t msgid,
               int is_command, int64_t now_ms);

#endif
