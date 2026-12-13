#include "logger.h"

#include <pthread.h>
#include <string.h>

#include "rt.h"

#define SLOTS 256

static unsigned char queue[SLOTS][LOGGER_RECORD_MAX];
static unsigned head, tail;     /* tail - head = records waiting */
static uint64_t dropped;
static int running, stopping;
static size_t size;
static logger_write_fn writer;
static pthread_t thread;
/* QNX mutexes use priority inheritance: the safety thread cannot be held up
 * by a lower thread that is preempted while it holds the lock. */
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t ready = PTHREAD_COND_INITIALIZER;

static void *run(void *arg)
{
    unsigned char record[LOGGER_RECORD_MAX];
    (void)arg;
    pthread_mutex_lock(&lock);
    for (;;) {
        while (head == tail && !stopping)
            pthread_cond_wait(&ready, &lock);
        if (head == tail)
            break;
        memcpy(record, queue[head % SLOTS], size);
        head++;
        pthread_mutex_unlock(&lock);
        writer(record);         /* slow work, outside the lock */
        pthread_mutex_lock(&lock);
    }
    pthread_mutex_unlock(&lock);
    return NULL;
}

int logger_start(logger_write_fn write, size_t record_size, int priority)
{
    writer = write;
    size = record_size;
    if (record_size > LOGGER_RECORD_MAX)
        return -1;
    head = tail = 0;
    dropped = 0;
    stopping = 0;
    if (rt_start_thread(&thread, "logger", priority, run, NULL) != 0)
        return -1;
    running = 1;
    return 0;
}

void logger_post(const void *record)
{
    if (!running) {
        if (writer)
            writer(record);
        return;
    }
    pthread_mutex_lock(&lock);
    if (tail - head < SLOTS) {
        memcpy(queue[tail % SLOTS], record, size);
        tail++;
        pthread_cond_signal(&ready);
    } else {
        dropped++;
    }
    pthread_mutex_unlock(&lock);
}

uint64_t logger_stop(void)
{
    if (!running)
        return 0;
    pthread_mutex_lock(&lock);
    stopping = 1;
    pthread_cond_signal(&ready);
    pthread_mutex_unlock(&lock);
    /* Waiting for a thread does not lend it our priority: give it ours, so a
     * busy system cannot delay the last lines and the shutdown. */
    int policy;
    struct sched_param mine;
    if (pthread_getschedparam(pthread_self(), &policy, &mine) == 0)
        pthread_setschedparam(thread, policy, &mine);   /* no-op if not allowed */
    pthread_join(thread, NULL);
    running = 0;
    return dropped;
}
