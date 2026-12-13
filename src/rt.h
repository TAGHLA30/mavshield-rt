/*
 * Thread names and real-time priorities. Priorities are set on QNX only (on
 * Linux they would need root). Priority 0 means "keep the default".
 */
#ifndef MAVSHIELD_RT_H
#define MAVSHIELD_RT_H

#include <pthread.h>

/* Safety thread: above normal programs (10), just below the network stack (21). */
#define PRIO_SAFETY 20
/* Not below 10: under strict priorities a thread lower than the busy programs
 * would never run, and security events would never be written. */
#define PRIO_STATUS 10
#define PRIO_LOGGER 10

/* Name the calling thread and set its priority. */
void rt_set_self(const char *name, int priority);
/* pthread_create() with that name and priority. Returns 0 or an error number. */
int rt_start_thread(pthread_t *thread, const char *name, int priority,
                    void *(*entry)(void *), void *arg);

#endif
