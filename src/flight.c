#include "flight.h"

#include <string.h>

/* Telemetry older than this is not trusted. */
#define STALE_MS 3000
#define AIRBORNE_ALT_M 1.0f
#define COPTER_LAND 9

void flight_init(flight_t *f)
{
    memset(f, 0, sizeof *f);
}

void flight_update(flight_t *f, const mavlink_message_t *msg, int64_t now_ms)
{
    if (msg->compid != MAV_COMP_ID_AUTOPILOT1)
        return;

    if (msg->msgid == MAVLINK_MSG_ID_HEARTBEAT) {
        mavlink_heartbeat_t hb;
        mavlink_msg_heartbeat_decode(msg, &hb);
        if (hb.autopilot == MAV_AUTOPILOT_INVALID)
            return;
        if (f->drone_sysid == 0)
            f->drone_sysid = msg->sysid;
        if (msg->sysid != f->drone_sysid)
            return;
        f->armed = (hb.base_mode & MAV_MODE_FLAG_SAFETY_ARMED) != 0;
        f->mode = hb.custom_mode;
        f->heartbeat_ms = now_ms;
    } else if (msg->sysid != f->drone_sysid) {
        return;
    } else if (msg->msgid == MAVLINK_MSG_ID_EXTENDED_SYS_STATE) {
        f->landed_state = mavlink_msg_extended_sys_state_get_landed_state(msg);
        f->landed_ms = now_ms;
    } else if (msg->msgid == MAVLINK_MSG_ID_GLOBAL_POSITION_INT) {
        f->rel_alt_m = mavlink_msg_global_position_int_get_relative_alt(msg) / 1000.0f;
    }
}

flight_state_t flight_state(const flight_t *f, int64_t now_ms)
{
    if (f->drone_sysid == 0 || now_ms - f->heartbeat_ms > STALE_MS)
        return FS_UNKNOWN;
    if (!f->armed)
        return FS_DISARMED;

    int landed = now_ms - f->landed_ms > STALE_MS ? MAV_LANDED_STATE_UNDEFINED
                                                  : f->landed_state;
    int airborne = landed == MAV_LANDED_STATE_IN_AIR ||
                   landed == MAV_LANDED_STATE_TAKEOFF ||
                   landed == MAV_LANDED_STATE_LANDING ||
                   f->rel_alt_m > AIRBORNE_ALT_M;

    if (landed == MAV_LANDED_STATE_TAKEOFF)
        return FS_TAKEOFF;
    if (landed == MAV_LANDED_STATE_LANDING ||
        (airborne && f->mode == COPTER_LAND))
        return FS_LANDING;
    return airborne ? FS_MISSION : FS_ARMED;
}

int flight_in_air(flight_state_t s)
{
    return s == FS_TAKEOFF || s == FS_MISSION || s == FS_LANDING;
}

const char *flight_state_name(flight_state_t s)
{
    static const char *const names[] = {
        "UNKNOWN", "DISARMED", "ARMED", "TAKEOFF", "MISSION", "LANDING"
    };
    return names[s];
}
