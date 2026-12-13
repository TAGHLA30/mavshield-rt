/*
 * Latency measurement: how long one message takes inside the gateway.
 * Uses ClockCycles() on QNX and clock_gettime() on Linux.
 */
#ifndef MAVSHIELD_LATENCY_H
#define MAVSHIELD_LATENCY_H

#include <stdint.h>

/* 0.1 us steps up to 20 ms; slower values go into the last bucket */
#define LATENCY_BUCKET_NS 100
#define LATENCY_BUCKETS 200000

typedef struct {
    uint64_t count;
    uint64_t sum_ns, min_ns, max_ns;
    uint32_t hist[LATENCY_BUCKETS];
} latency_t;

uint64_t latency_now(void);                     /* in clock ticks */
uint64_t latency_ns(uint64_t from, uint64_t to);
void latency_init(latency_t *l);
void latency_add(latency_t *l, uint64_t ns);
uint64_t latency_percentile(const latency_t *l, double percent);
void latency_print(const latency_t *l);
/* CSV "latency_us,count" with 1 us steps. Returns -1 on error. */
int latency_write_csv(const latency_t *l, const char *path);

#endif
