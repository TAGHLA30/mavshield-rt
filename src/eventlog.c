#include "eventlog.h"

#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <time.h>

#ifdef __QNX__
#include <string.h>
#include <sys/slog2.h>

static slog2_buffer_t buffer;
static int ready;

int eventlog_open(const char *path)
{
    (void)path;     /* slog2 does not need a file */
    slog2_buffer_set_config_t config;
    memset(&config, 0, sizeof config);
    config.buffer_set_name = "mavshield";
    config.num_buffers = 1;
    config.verbosity_level = SLOG2_INFO;
    config.buffer_config[0].buffer_name = "security";
    config.buffer_config[0].num_pages = 8;
    if (slog2_register(&config, &buffer, 0) != 0) {
        perror("slog2_register");
        return -1;
    }
    ready = 1;
    return 0;
}

static void write_line(event_level_t level, const char *line)
{
    static const uint8_t severity[] = { SLOG2_INFO, SLOG2_WARNING, SLOG2_ERROR };
    if (ready)
        slog2c(buffer, 0, severity[level], line);
}

void eventlog_close(void)
{
    ready = 0;      /* the buffer lives as long as the process */
}
#else
static FILE *file;

int eventlog_open(const char *path)
{
    file = fopen(path, "a");
    if (!file) {
        perror(path);
        return -1;
    }
    setvbuf(file, NULL, _IOLBF, 0);
    return 0;
}

static void write_line(event_level_t level, const char *line)
{
    static const char *const names[] = { "INFO", "ALERT", "BLOCK" };
    if (!file)
        return;
    char when[32];
    time_t now = time(NULL);
    struct tm tm;
    strftime(when, sizeof when, "%Y-%m-%dT%H:%M:%SZ", gmtime_r(&now, &tm));
    fprintf(file, "%s %s %s\n", when, names[level], line);
}

void eventlog_close(void)
{
    if (file)
        fclose(file);
    file = NULL;
}
#endif

void eventlog_write(event_level_t level, const char *format, ...)
{
    char line[200];
    va_list args;
    va_start(args, format);
    vsnprintf(line, sizeof line, format, args);
    va_end(args);
    write_line(level, line);
}
