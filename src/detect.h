/*
 * The safety decision: may this GCS message go to the drone?
 * No sockets and no files here, so it can later run in its own QNX process.
 */
#ifndef MAVSHIELD_DETECT_H
#define MAVSHIELD_DETECT_H

#include <stdint.h>

#include "baseline.h"
#include "flight.h"
#include "gps.h"
#include "rate.h"

typedef enum {
    R_ALLOW = 0,
    R_RATE_LIMIT,
    R_SPOOFED_DRONE_ID,
    R_NO_TELEMETRY,
    R_FORCED_ARM_DISARM,
    R_DISARM_IN_FLIGHT,
    R_FLIGHT_TERMINATION,
    R_UNSAFE_MODE_CHANGE,
    R_TAKEOFF_IN_FLIGHT,
    R_CONFIG_IN_FLIGHT,
    R_REPLAY,
    R_UNKNOWN_SOURCE,
    R_BAD_SIGNATURE,
    R_DETECTOR_DOWN,
    /* alerts: reported, but the message is not held. Keep them last. */
    R_GPS_JUMP,
    R_ANOMALY,
    R_EMERGENCY_DURING_TAKEOFF,
    R_COUNT
} reason_t;

#define REPLAY_SLOTS 64

typedef struct {
    uint32_t msgid;
    uint16_t checksum;
    uint8_t seq, sysid, compid;
    int64_t ms;
} seen_t;

typedef struct {
    flight_t flight;
    gps_t gps;
    rate_t rate;
    baseline_t baseline;
    seen_t seen[REPLAY_SLOTS];  /* last accepted commands */
    unsigned next_seen;
} detector_t;

void detect_init(detector_t *d);
/* Learns the flight state. Returns R_ALLOW, or an alert. */
reason_t detect_drone_msg(detector_t *d, const mavlink_message_t *msg,
                          int64_t now_ms);
/* `source` identifies the sender's address; `primary` = main ground station. */
reason_t detect_gcs_msg(detector_t *d, const mavlink_message_t *msg,
                        uint64_t source, int primary, int64_t now_ms);
/* Used when the detector process is not there: only the operator's emergency
 * commands and messages that change nothing may pass. */
reason_t detect_fail_closed(const mavlink_message_t *msg, int primary);
/* The learned detector. Returns R_ANOMALY (an alert) or R_ALLOW. */
reason_t detect_anomaly(detector_t *d, const mavlink_message_t *msg);
const char *reason_name(reason_t r);
/* Alerts are reported but the message still goes on. */
int reason_is_alert(reason_t r);

#endif
