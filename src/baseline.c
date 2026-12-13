#include "baseline.h"

#include <stdio.h>
#include <string.h>

#define OTHER (BASELINE_IDS - 1)
#define RARE_PROBABILITY 0.002
/* One strange message makes two rare transitions: into it and out of it. */
#define ALERT_COUNT 2

void baseline_init(baseline_t *b)
{
    memset(b, 0, sizeof *b);
    b->prev = -1;
}

/* Index of a message ID. `add` is used during training only. */
static int index_of(baseline_t *b, uint32_t msgid, int add)
{
    for (int i = 0; i < b->n_ids; i++)
        if (b->ids[i] == msgid)
            return i;
    if (!add || b->n_ids >= OTHER)
        return OTHER;
    b->ids[b->n_ids] = msgid;
    return b->n_ids++;
}

long baseline_load(baseline_t *b, const char *path)
{
    FILE *f = fopen(path, "r");
    if (!f) {
        perror(path);
        return -1;
    }

    char line[256];
    long total = 0;
    int prev = -1;
    double last_time = 0;

    while (fgets(line, sizeof line, f)) {
        double t;
        char dir[4];
        unsigned sysid, compid, msgid;
        if (sscanf(line, "%lf,%3[^,],%u,%u,%u", &t, dir, &sysid, &compid, &msgid) != 5)
            continue;   /* header or damaged line */
        if (strcmp(dir, "rx") != 0 || sysid == 1)
            continue;   /* only what the ground station sent */
        if (t < last_time)
            prev = -1;  /* a new flight starts in the same file */
        last_time = t;

        int cur = index_of(b, msgid, 1);
        if (prev >= 0) {
            b->count[prev][cur]++;
            b->row_total[prev]++;
            total++;
        }
        prev = cur;
    }
    fclose(f);
    b->trained = total > 0;
    return b->trained ? total : -1;
}

int baseline_observe(baseline_t *b, uint32_t msgid)
{
    if (!b->trained)
        return 0;

    int cur = index_of(b, msgid, 0);
    int prev = b->prev;
    b->prev = cur;
    if (prev < 0)
        return 0;

    int rare = b->row_total[prev] == 0 ||
               b->count[prev][cur] < RARE_PROBABILITY * b->row_total[prev];
    b->rare_count += rare - b->rare[b->pos];
    b->rare[b->pos] = (uint8_t)rare;
    b->pos = (b->pos + 1) % BASELINE_WINDOW;

    int unusual = b->rare_count >= ALERT_COUNT;
    int started = unusual && !b->alerting;
    b->alerting = unusual;
    return started;
}
