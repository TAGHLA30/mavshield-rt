#include "status.h"

#include <pthread.h>
#include <stdarg.h>
#include <stdio.h>
#include <time.h>

static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static status_t latest;

void status_publish(const status_t *s)
{
    if (pthread_mutex_trylock(&lock) != 0)
        return;     /* the next loop publishes again */
    latest = *s;
    pthread_mutex_unlock(&lock);
}

static void append(char *out, size_t size, size_t *len, const char *format, ...)
    __attribute__((format(printf, 4, 5)));

static void append(char *out, size_t size, size_t *len, const char *format, ...)
{
    if (*len >= size)
        return;
    va_list args;
    va_start(args, format);
    int n = vsnprintf(out + *len, size - *len, format, args);
    va_end(args);
    if (n > 0)
        *len += (size_t)n < size - *len ? (size_t)n : size - *len - 1;
}

static void append_link(char *out, size_t size, size_t *len, const char *name,
                        const status_link_t *l)
{
    append(out, size, len, "%s_received %llu\n%s_forwarded %llu\n%s_bad %llu\n%s_dropped %llu\n",
           name, (unsigned long long)l->received, name, (unsigned long long)l->forwarded,
           name, (unsigned long long)l->bad, name, (unsigned long long)l->dropped);
}

size_t status_format(char *out, size_t size, int64_t now_ms)
{
    pthread_mutex_lock(&lock);
    status_t s = latest;
    pthread_mutex_unlock(&lock);

    unsigned long long alerts = 0;
    for (int r = 1; r < R_COUNT; r++)
        if (reason_is_alert((reason_t)r))
            alerts += s.by_reason[r];

    size_t len = 0;
    append(out, size, &len, "uptime_s %lld\n", (long long)((now_ms - s.start_ms) / 1000));
    append(out, size, &len, "flight_state %s\n", flight_state_name(s.state));
    if (s.detector_pid || s.detector_restarts)
        append(out, size, &len, "detector_pid %d\ndetector_restarts %u\n",
               s.detector_pid, s.detector_restarts);
    else
        append(out, size, &len, "detector in-process\n");
    append_link(out, size, &len, "gcs", &s.gcs);
    append_link(out, size, &len, "drone", &s.drone);
    append(out, size, &len, "blocked %llu\n", (unsigned long long)s.blocked);
    append(out, size, &len, "alerts %llu\n", alerts);
    for (int r = 1; r < R_COUNT; r++)
        if (s.by_reason[r])
            append(out, size, &len, "%s %s %llu\n",
                   reason_is_alert((reason_t)r) ? "alert" : "block",
                   reason_name((reason_t)r), (unsigned long long)s.by_reason[r]);
    return len;
}

int status_write_file(const char *path, int64_t now_ms)
{
    char text[2048], tmp[512];
    size_t len = status_format(text, sizeof text, now_ms);
    snprintf(tmp, sizeof tmp, "%s.tmp", path);
    FILE *f = fopen(tmp, "w");
    if (!f)
        return -1;
    int ok = fwrite(text, 1, len, f) == len;
    ok = fclose(f) == 0 && ok;
    return ok ? rename(tmp, path) : -1;  /* readers never see half a file */
}
