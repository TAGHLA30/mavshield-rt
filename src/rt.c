#include "rt.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
    void *(*entry)(void *);
    void *arg;
    const char *name;
    int priority;
} start_t;

void rt_set_self(const char *name, int priority)
{
#ifdef __QNX__
    pthread_setname_np(pthread_self(), name);
    if (priority > 0) {
        struct sched_param param;
        memset(&param, 0, sizeof param);
        param.sched_priority = priority;
        int err = pthread_setschedparam(pthread_self(), SCHED_RR, &param);
        if (err != 0)
            fprintf(stderr, "priority %d for %s: %s\n", priority, name, strerror(err));
    }
#else
    (void)name;
    (void)priority;
#endif
}

static void *trampoline(void *arg)
{
    start_t s = *(start_t *)arg;
    free(arg);
    rt_set_self(s.name, s.priority);
    return s.entry(s.arg);
}

int rt_start_thread(pthread_t *thread, const char *name, int priority,
                    void *(*entry)(void *), void *arg)
{
    start_t *s = malloc(sizeof *s);
    if (!s)
        return -1;
    *s = (start_t){ entry, arg, name, priority };
    int err = pthread_create(thread, NULL, trampoline, s);
    if (err != 0)
        free(s);
    return err;
}
