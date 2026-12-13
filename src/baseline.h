/*
 * Learned baseline: a message-ID transition matrix (bigram).
 *
 * From a normal flight log we count how often message B follows message A on
 * the GCS side. Live, a transition that (almost) never happened in training is
 * "rare". Several rare ones close together raise an alert.
 */
#ifndef MAVSHIELD_BASELINE_H
#define MAVSHIELD_BASELINE_H

#include <stdint.h>

#define BASELINE_IDS 64     /* distinct message IDs; the last one is "other" */
#define BASELINE_WINDOW 10  /* transitions looked at together */

typedef struct {
    int trained;
    int n_ids;
    uint32_t ids[BASELINE_IDS];
    uint32_t count[BASELINE_IDS][BASELINE_IDS];
    uint32_t row_total[BASELINE_IDS];
    /* live state */
    int prev;                       /* -1 before the first message */
    uint8_t rare[BASELINE_WINDOW];
    unsigned pos, rare_count;
    int alerting;
} baseline_t;

void baseline_init(baseline_t *b);
/* Train from a CSV made by "drone_sim.py --log". Returns transitions, or -1. */
long baseline_load(baseline_t *b, const char *path);
/* Returns 1 when the traffic starts to look unusual. */
int baseline_observe(baseline_t *b, uint32_t msgid);

#endif
