#include "quarantine.h"

#include <string.h>

#include "eventlog.h"
#include "logger.h"

#define MAX_LINES_PER_SECOND 5

int quarantine_open(quarantine_t *q, const char *log_path)
{
    memset(q, 0, sizeof *q);
    if (!log_path)
        return 0;
    q->log = fopen(log_path, "w");
    if (!q->log) {
        perror(log_path);
        return -1;
    }
    setvbuf(q->log, NULL, _IOLBF, 0);
    fprintf(q->log, "time_ms,reason,source,sysid,compid,msgid,command,frame_hex\n");
    return 0;
}

static int command_of(const mavlink_message_t *msg)
{
    if (msg->msgid == MAVLINK_MSG_ID_COMMAND_LONG)
        return mavlink_msg_command_long_get_command(msg);
    if (msg->msgid == MAVLINK_MSG_ID_COMMAND_INT)
        return mavlink_msg_command_int_get_command(msg);
    return -1;
}

void quarantine_add(quarantine_t *q, reason_t reason, const mavlink_message_t *msg,
                    const char *source, int64_t now_ms)
{
    if (!reason_is_alert(reason)) {
        held_t *h = &q->held[q->blocked % QUARANTINE_SLOTS];
        h->ms = now_ms;
        h->reason = reason;
        h->msg = *msg;
        q->blocked++;
    }
    q->count[reason]++;

    if (now_ms - q->window_ms[reason] >= 1000) {
        q->window_ms[reason] = now_ms;
        q->lines[reason] = 0;
    }
    if (q->lines[reason]++ >= MAX_LINES_PER_SECOND)
        return;

    qrecord_t record;
    memset(&record, 0, sizeof record);
    record.q = q;
    record.reason = reason;
    record.ms = now_ms;
    snprintf(record.source, sizeof record.source, "%s", source);
    record.msg = *msg;
    logger_post(&record);
}

void quarantine_note(quarantine_t *q, const char *text)
{
    qrecord_t record;
    memset(&record, 0, sizeof record);
    record.q = q;
    record.reason = R_ALLOW;
    snprintf(record.text, sizeof record.text, "%s", text);
    logger_post(&record);
}

void quarantine_write(const void *data)
{
    const qrecord_t *record = data;
    reason_t reason = record->reason;
    if (reason == R_ALLOW) {
        printf("[event] %s\n", record->text);
        eventlog_write(EVENT_INFO, "%s", record->text);
        return;
    }

    const mavlink_message_t *msg = &record->msg;
    quarantine_t *q = record->q;
    printf("[%s] %s msg=%u command=%d sys=%u from %s\n",
           reason_is_alert(reason) ? "ALERT" : "BLOCKED", reason_name(reason),
           (unsigned)msg->msgid, command_of(msg), (unsigned)msg->sysid, record->source);
    eventlog_write(reason_is_alert(reason) ? EVENT_ALERT : EVENT_BLOCK,
                   "%s msg=%u command=%d sys=%u from %s", reason_name(reason),
                   (unsigned)msg->msgid, command_of(msg), (unsigned)msg->sysid,
                   record->source);

    if (!q->log)
        return;
    uint8_t wire[MAVLINK_MAX_PACKET_LEN];
    uint16_t len = mavlink_msg_to_send_buffer(wire, msg);
    fprintf(q->log, "%lld,%s,%s,%u,%u,%u,%d,", (long long)record->ms,
            reason_name(reason), record->source, (unsigned)msg->sysid,
            (unsigned)msg->compid, (unsigned)msg->msgid, command_of(msg));
    for (uint16_t i = 0; i < len; i++)
        fprintf(q->log, "%02x", wire[i]);
    fputc('\n', q->log);
}

void quarantine_close(quarantine_t *q)
{
    unsigned long long alerts = 0;
    for (int r = 1; r < R_COUNT; r++)
        if (reason_is_alert((reason_t)r))
            alerts += q->count[r];
    printf("[quarantine] blocked=%llu alerts=%llu\n",
           (unsigned long long)q->blocked, alerts);
    for (int r = 1; r < R_COUNT; r++)
        if (q->count[r])
            printf("[quarantine] %s=%llu\n", reason_name((reason_t)r),
                   (unsigned long long)q->count[r]);
    eventlog_write(EVENT_INFO, "totals: blocked=%llu alerts=%llu",
                   (unsigned long long)q->blocked, alerts);
    if (q->log)
        fclose(q->log);
    q->log = NULL;
}
