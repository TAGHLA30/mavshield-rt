/*
 * The logger thread. Writing to the screen, a file or slog2 can block, so the
 * safety thread only puts a record into a queue and goes on. If the queue is
 * full the record is dropped and counted; the safety thread never waits.
 */
#ifndef MAVSHIELD_LOGGER_H
#define MAVSHIELD_LOGGER_H

#include <stddef.h>
#include <stdint.h>

#define LOGGER_RECORD_MAX 640

typedef void (*logger_write_fn)(const void *record);

/* Start the thread. Without it, logger_post() writes directly. */
int logger_start(logger_write_fn write, size_t record_size, int priority);
void logger_post(const void *record);
/* Write what is still queued and stop. Returns the number of dropped records. */
uint64_t logger_stop(void);

#endif
