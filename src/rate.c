#include "rate.h"

#include <string.h>

/* messages per second, and how many may come in one burst */
#define SOURCE_RATE 100.0
#define SOURCE_BURST 200.0
#define COMMAND_RATE 5.0
#define COMMAND_BURST 15.0
#define OTHERS_RATE 200.0
#define OTHERS_BURST 400.0
#define MSGID_RATE 50.0
#define MSGID_BURST 100.0

static int take(bucket_t *b, double rate, double burst, int64_t now_ms)
{
    if (!b->used) {
        b->used = 1;
        b->tokens = burst;
    } else {
        b->tokens += (now_ms - b->last_ms) * rate / 1000.0;
        if (b->tokens > burst)
            b->tokens = burst;
    }
    b->last_ms = now_ms;
    if (b->tokens < 1.0)
        return 0;
    b->tokens -= 1.0;
    return 1;
}

/* Find the source, or reuse the slot that was silent for the longest time. */
static rate_source_t *find_source(rate_t *r, uint64_t key)
{
    rate_source_t *oldest = &r->others[0];
    for (int i = 0; i < RATE_SOURCES; i++) {
        if (r->others[i].key == key)
            return &r->others[i];
        if (r->others[i].last_ms < oldest->last_ms)
            oldest = &r->others[i];
    }
    memset(oldest, 0, sizeof *oldest);
    oldest->key = key;
    return oldest;
}

/* IDs that do not fit in the table share the last slot. */
static bucket_t *find_msgid(rate_t *r, uint32_t msgid)
{
    for (int i = 0; i < RATE_MSGIDS - 1; i++) {
        if (!r->per_msgid[i].used)
            r->msgid[i] = msgid;
        if (r->msgid[i] == msgid)
            return &r->per_msgid[i];
    }
    return &r->per_msgid[RATE_MSGIDS - 1];
}

void rate_init(rate_t *r)
{
    memset(r, 0, sizeof *r);
}

int rate_allow(rate_t *r, uint64_t source, int primary, uint32_t msgid,
               int is_command, int64_t now_ms)
{
    rate_source_t *s = primary ? &r->primary : find_source(r, source);
    s->last_ms = now_ms;

    /* The source's own limit is first: what it sends above that limit does
     * not use up the shared buckets. */
    if (!take(&s->all, SOURCE_RATE, SOURCE_BURST, now_ms))
        return 0;
    if (is_command && !take(&s->commands, COMMAND_RATE, COMMAND_BURST, now_ms))
        return 0;
    if (primary)
        return 1;
    return take(find_msgid(r, msgid), MSGID_RATE, MSGID_BURST, now_ms) &&
           take(&r->others_total, OTHERS_RATE, OTHERS_BURST, now_ms);
}
