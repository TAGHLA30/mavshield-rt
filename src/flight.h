/* Flight-state machine, built only from telemetry that comes from the drone. */
#ifndef MAVSHIELD_FLIGHT_H
#define MAVSHIELD_FLIGHT_H

#include <stdint.h>

#include <ardupilotmega/mavlink.h>

typedef enum {
    FS_UNKNOWN,   /* no recent heartbeat from the drone */
    FS_DISARMED,
    FS_ARMED,     /* armed, still on the ground */
    FS_TAKEOFF,
    FS_MISSION,   /* in the air */
    FS_LANDING
} flight_state_t;

typedef struct {
    uint32_t drone_sysid;   /* 0 until the first autopilot heartbeat */
    int armed;
    uint32_t mode;          /* ArduCopter custom mode */
    int landed_state;       /* MAV_LANDED_STATE_* */
    float rel_alt_m;
    int64_t heartbeat_ms;
    int64_t landed_ms;
} flight_t;

void flight_init(flight_t *f);
/* Call for every message from the drone side. */
void flight_update(flight_t *f, const mavlink_message_t *msg, int64_t now_ms);
flight_state_t flight_state(const flight_t *f, int64_t now_ms);
int flight_in_air(flight_state_t s);
const char *flight_state_name(flight_state_t s);

#endif
