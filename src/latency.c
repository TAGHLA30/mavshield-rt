#include "latency.h"

#include <stdio.h>
#include <string.h>
#include <time.h>

#ifdef __QNX__
#include <sys/neutrino.h>
#include <sys/syspage.h>

uint64_t latency_now(void)
{
    return ClockCycles();
}

uint64_t latency_ns(uint64_t from, uint64_t to)
{
    uint64_t per_sec = SYSPAGE_ENTRY(qtime)->cycles_per_sec;
    return (uint64_t)((double)(to - from) * 1e9 / (double)per_sec);
}
#else
uint64_t latency_now(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000000000u + (uint64_t)ts.tv_nsec;
}

uint64_t latency_ns(uint64_t from, uint64_t to)
{
    return to - from;
}
#endif

void latency_init(latency_t *l)
{
    memset(l, 0, sizeof *l);
}

void latency_add(latency_t *l, uint64_t ns)
{
    uint64_t bucket = ns / LATENCY_BUCKET_NS;
    if (bucket >= LATENCY_BUCKETS)
        bucket = LATENCY_BUCKETS - 1;
    l->hist[bucket]++;
    if (l->count == 0 || ns < l->min_ns)
        l->min_ns = ns;
    if (ns > l->max_ns)
        l->max_ns = ns;
    l->sum_ns += ns;
    l->count++;
}

uint64_t latency_percentile(const latency_t *l, double percent)
{
    uint64_t wanted = (uint64_t)(percent / 100.0 * (double)l->count);
    uint64_t seen = 0;
    for (int i = 0; i < LATENCY_BUCKETS; i++) {
        seen += l->hist[i];
        if (seen > wanted) {
            /* upper edge of the bucket, but never above the real maximum */
            uint64_t edge = (uint64_t)(i + 1) * LATENCY_BUCKET_NS;
            return edge < l->max_ns ? edge : l->max_ns;
        }
    }
    return l->max_ns;
}

void latency_print(const latency_t *l)
{
    if (l->count == 0)
        return;
    printf("[latency] messages=%llu min_us=%.1f avg_us=%.1f p95_us=%.1f p99_us=%.1f max_us=%.1f\n",
           (unsigned long long)l->count, l->min_ns / 1000.0,
           (double)l->sum_ns / (double)l->count / 1000.0,
           latency_percentile(l, 95.0) / 1000.0,
           latency_percentile(l, 99.0) / 1000.0, l->max_ns / 1000.0);
}

int latency_write_csv(const latency_t *l, const char *path)
{
    FILE *f = fopen(path, "w");
    if (!f) {
        perror(path);
        return -1;
    }
    fprintf(f, "latency_us,count\n");
    const int step = 1000 / LATENCY_BUCKET_NS;
    for (int i = 0; i < LATENCY_BUCKETS; i += step) {
        unsigned long long n = 0;
        for (int j = i; j < i + step; j++)
            n += l->hist[j];
        if (n)
            fprintf(f, "%d,%llu\n", i / step, n);
    }
    return fclose(f);
}
