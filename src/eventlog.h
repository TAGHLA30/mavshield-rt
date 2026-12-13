/*
 * Security event log. On QNX the events go to slog2, the system logger (read
 * them with "slog2info"). Elsewhere they are appended to a text file.
 */
#ifndef MAVSHIELD_EVENTLOG_H
#define MAVSHIELD_EVENTLOG_H

typedef enum { EVENT_INFO, EVENT_ALERT, EVENT_BLOCK } event_level_t;

/* `path` is used only where there is no slog2. Returns -1 on error. */
int eventlog_open(const char *path);
void eventlog_write(event_level_t level, const char *format, ...)
    __attribute__((format(printf, 2, 3)));
void eventlog_close(void);

#endif
