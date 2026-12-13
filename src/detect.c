#include "detect.h"

#include <string.h>

#define REPLAY_WINDOW_MS 30000

/* ArduCopter flight modes */
enum {
    MODE_AUTO = 3, MODE_GUIDED = 4, MODE_LOITER = 5, MODE_RTL = 6,
    MODE_LAND = 9, MODE_POSHOLD = 16, MODE_BRAKE = 17, MODE_SMART_RTL = 21,
    MODE_ALT_HOLD = 2
};

/* Messages that change something on the drone. */
static int is_write(uint32_t msgid)
{
    switch (msgid) {
    case MAVLINK_MSG_ID_COMMAND_LONG:
    case MAVLINK_MSG_ID_COMMAND_INT:
    case MAVLINK_MSG_ID_SET_MODE:
    case MAVLINK_MSG_ID_PARAM_SET:
    case MAVLINK_MSG_ID_PARAM_EXT_SET:
    case MAVLINK_MSG_ID_MISSION_COUNT:
    case MAVLINK_MSG_ID_MISSION_ITEM:
    case MAVLINK_MSG_ID_MISSION_ITEM_INT:
    case MAVLINK_MSG_ID_MISSION_CLEAR_ALL:
    case MAVLINK_MSG_ID_MISSION_SET_CURRENT:
    case MAVLINK_MSG_ID_MISSION_WRITE_PARTIAL_LIST:
    case MAVLINK_MSG_ID_MANUAL_CONTROL:
    case MAVLINK_MSG_ID_RC_CHANNELS_OVERRIDE:
    case MAVLINK_MSG_ID_SET_ATTITUDE_TARGET:
    case MAVLINK_MSG_ID_SET_POSITION_TARGET_LOCAL_NED:
    case MAVLINK_MSG_ID_SET_POSITION_TARGET_GLOBAL_INT:
    case MAVLINK_MSG_ID_FILE_TRANSFER_PROTOCOL:
    case MAVLINK_MSG_ID_LOG_ERASE:
    case MAVLINK_MSG_ID_SERIAL_CONTROL:
    case MAVLINK_MSG_ID_SETUP_SIGNING:
    case MAVLINK_MSG_ID_GPS_INPUT:
    case MAVLINK_MSG_ID_HIL_GPS:
        return 1;
    default:
        return 0;
    }
}

/* One-time commands. Streams (joystick, setpoints) repeat by design. */
static int is_one_shot(uint32_t msgid)
{
    return msgid == MAVLINK_MSG_ID_COMMAND_LONG ||
           msgid == MAVLINK_MSG_ID_COMMAND_INT ||
           msgid == MAVLINK_MSG_ID_SET_MODE ||
           msgid == MAVLINK_MSG_ID_PARAM_SET ||
           msgid == MAVLINK_MSG_ID_MISSION_CLEAR_ALL;
}

/* Modes that bring the drone to safety. */
static int is_emergency_mode(int mode)
{
    return mode == MODE_LAND || mode == MODE_RTL || mode == MODE_BRAKE ||
           mode == MODE_SMART_RTL;
}

static reason_t check_mode(flight_state_t s, int mode)
{
    if (is_emergency_mode(mode))
        return R_ALLOW;
    if (s == FS_UNKNOWN)
        return R_NO_TELEMETRY;
    if (s == FS_TAKEOFF) {
        if (mode != MODE_GUIDED && mode != MODE_AUTO && mode != MODE_LOITER)
            return R_UNSAFE_MODE_CHANGE;
    } else if (flight_in_air(s)) {
        /* In flight, manual and acrobatic modes are not expected. */
        if (mode != MODE_AUTO && mode != MODE_GUIDED && mode != MODE_LOITER &&
            mode != MODE_ALT_HOLD && mode != MODE_POSHOLD)
            return R_UNSAFE_MODE_CHANGE;
    }
    return R_ALLOW;
}

/* A float parameter as a mode number; -1 if it is not a sensible one. */
static int mode_from_param(float p)
{
    return (p >= 0.0f && p < 1000.0f) ? (int)p : -1;
}

static int is_emergency_command(int command, float p1, float p2)
{
    switch (command) {
    case MAV_CMD_NAV_LAND:
    case MAV_CMD_NAV_RETURN_TO_LAUNCH:
    case MAV_CMD_DO_PARACHUTE:
        return 1;
    case MAV_CMD_DO_PAUSE_CONTINUE:
        return p1 == 0.0f;  /* pause */
    case MAV_CMD_DO_SET_MODE:
        return is_emergency_mode(mode_from_param(p2));
    default:
        return 0;
    }
}

/* LAND, RTL and other commands that must always reach the drone. */
static int is_emergency(const mavlink_message_t *msg)
{
    switch (msg->msgid) {
    case MAVLINK_MSG_ID_COMMAND_LONG: {
        mavlink_command_long_t c;
        mavlink_msg_command_long_decode(msg, &c);
        return is_emergency_command(c.command, c.param1, c.param2);
    }
    case MAVLINK_MSG_ID_COMMAND_INT: {
        mavlink_command_int_t c;
        mavlink_msg_command_int_decode(msg, &c);
        return is_emergency_command(c.command, c.param1, c.param2);
    }
    case MAVLINK_MSG_ID_SET_MODE: {
        uint32_t mode = mavlink_msg_set_mode_get_custom_mode(msg);
        return mode < 1000 && is_emergency_mode((int)mode);
    }
    default:
        return 0;
    }
}

/* Rules for COMMAND_LONG and COMMAND_INT. */
static reason_t check_command(flight_state_t s, int command, float p1, float p2)
{
    int unknown = s == FS_UNKNOWN;
    int in_air = flight_in_air(s);

    switch (command) {
    case MAV_CMD_COMPONENT_ARM_DISARM:
        /* "force" skips the autopilot's own safety checks. A forced disarm
         * is accepted only when we know the drone is on the ground. */
        if (p2 != 0.0f && (p1 != 0.0f || unknown || in_air))
            return R_FORCED_ARM_DISARM;
        if (unknown)
            return R_NO_TELEMETRY;
        if (p1 != 1.0f && in_air)
            return R_DISARM_IN_FLIGHT;
        return R_ALLOW;
    case MAV_CMD_DO_FLIGHTTERMINATION:
        return R_FLIGHT_TERMINATION;
    case MAV_CMD_NAV_TAKEOFF:
        if (unknown)
            return R_NO_TELEMETRY;
        return in_air ? R_TAKEOFF_IN_FLIGHT : R_ALLOW;
    case MAV_CMD_DO_SET_MODE:
        return check_mode(s, mode_from_param(p2));
    case MAV_CMD_PREFLIGHT_REBOOT_SHUTDOWN:
        if (unknown)
            return R_NO_TELEMETRY;
        return in_air ? R_CONFIG_IN_FLIGHT : R_ALLOW;
    default:
        return R_ALLOW;
    }
}

static reason_t check_state_rules(flight_state_t s, const mavlink_message_t *msg)
{
    switch (msg->msgid) {
    case MAVLINK_MSG_ID_COMMAND_LONG: {
        mavlink_command_long_t c;
        mavlink_msg_command_long_decode(msg, &c);
        return check_command(s, c.command, c.param1, c.param2);
    }
    case MAVLINK_MSG_ID_COMMAND_INT: {
        mavlink_command_int_t c;
        mavlink_msg_command_int_decode(msg, &c);
        return check_command(s, c.command, c.param1, c.param2);
    }
    case MAVLINK_MSG_ID_SET_MODE: {
        uint32_t mode = mavlink_msg_set_mode_get_custom_mode(msg);
        return check_mode(s, mode < 1000 ? (int)mode : -1);
    }
    case MAVLINK_MSG_ID_PARAM_SET:
    case MAVLINK_MSG_ID_PARAM_EXT_SET:
    case MAVLINK_MSG_ID_MISSION_CLEAR_ALL:
    case MAVLINK_MSG_ID_SERIAL_CONTROL:
    case MAVLINK_MSG_ID_SETUP_SIGNING:
    case MAVLINK_MSG_ID_GPS_INPUT:  /* fake GPS given to the autopilot */
    case MAVLINK_MSG_ID_HIL_GPS:
        if (s == FS_UNKNOWN)
            return R_NO_TELEMETRY;
        return flight_in_air(s) ? R_CONFIG_IN_FLIGHT : R_ALLOW;
    default:
        return R_ALLOW;
    }
}

/* Is this an exact copy of a command we accepted a short time ago? */
static int is_replay(const detector_t *d, const mavlink_message_t *msg, int64_t now_ms)
{
    for (int i = 0; i < REPLAY_SLOTS; i++) {
        const seen_t *s = &d->seen[i];
        if (s->ms && now_ms - s->ms < REPLAY_WINDOW_MS && s->msgid == msg->msgid &&
            s->checksum == msg->checksum && s->seq == msg->seq &&
            s->sysid == msg->sysid && s->compid == msg->compid)
            return 1;
    }
    return 0;
}

static void remember(detector_t *d, const mavlink_message_t *msg, int64_t now_ms)
{
    seen_t *s = &d->seen[d->next_seen++ % REPLAY_SLOTS];
    s->msgid = msg->msgid;
    s->checksum = msg->checksum;
    s->seq = msg->seq;
    s->sysid = msg->sysid;
    s->compid = msg->compid;
    s->ms = now_ms;
}

void detect_init(detector_t *d)
{
    memset(d, 0, sizeof *d);
    flight_init(&d->flight);
    rate_init(&d->rate);
    baseline_init(&d->baseline);
}

reason_t detect_drone_msg(detector_t *d, const mavlink_message_t *msg,
                          int64_t now_ms)
{
    flight_update(&d->flight, msg, now_ms);
    if (msg->msgid == MAVLINK_MSG_ID_GLOBAL_POSITION_INT &&
        msg->sysid == d->flight.drone_sysid &&
        msg->compid == MAV_COMP_ID_AUTOPILOT1 && gps_check(&d->gps, msg))
        return R_GPS_JUMP;
    return R_ALLOW;
}

reason_t detect_gcs_msg(detector_t *d, const mavlink_message_t *msg,
                        uint64_t source, int primary, int64_t now_ms)
{
    int write = is_write(msg->msgid);

    /* Safety first: the operator's LAND, RTL, ... skip every check, also the
     * rate guard and the replay check. They are reported during takeoff. */
    if (primary && is_emergency(msg))
        return flight_state(&d->flight, now_ms) == FS_TAKEOFF
                   ? R_EMERGENCY_DURING_TAKEOFF : R_ALLOW;

    if (!rate_allow(&d->rate, source, primary, msg->msgid,
                    is_one_shot(msg->msgid), now_ms))
        return R_RATE_LIMIT;
    if (d->flight.drone_sysid && msg->sysid == d->flight.drone_sysid)
        return R_SPOOFED_DRONE_ID;
    if (!write)
        return R_ALLOW;

    reason_t r = check_state_rules(flight_state(&d->flight, now_ms), msg);
    if (r != R_ALLOW)
        return r;
    if (is_one_shot(msg->msgid) && is_replay(d, msg, now_ms))
        return R_REPLAY;
    if (!primary)  /* only the main ground station may change things */
        return R_UNKNOWN_SOURCE;
    if (is_one_shot(msg->msgid))
        remember(d, msg, now_ms);
    return R_ALLOW;
}

reason_t detect_anomaly(detector_t *d, const mavlink_message_t *msg)
{
    return baseline_observe(&d->baseline, msg->msgid) ? R_ANOMALY : R_ALLOW;
}

reason_t detect_fail_closed(const mavlink_message_t *msg, int primary)
{
    if (primary && (is_emergency(msg) || !is_write(msg->msgid)))
        return R_ALLOW;
    return R_DETECTOR_DOWN;
}

int reason_is_alert(reason_t r)
{
    return r >= R_GPS_JUMP;
}

const char *reason_name(reason_t r)
{
    static const char *const names[R_COUNT] = {
        "ALLOW", "RATE_LIMIT", "SPOOFED_DRONE_ID", "NO_TELEMETRY",
        "FORCED_ARM_DISARM", "DISARM_IN_FLIGHT", "FLIGHT_TERMINATION",
        "UNSAFE_MODE_CHANGE", "TAKEOFF_IN_FLIGHT",
        "CONFIG_IN_FLIGHT", "REPLAY", "UNKNOWN_SOURCE", "BAD_SIGNATURE", "DETECTOR_DOWN", "GPS_JUMP",
        "ANOMALY", "EMERGENCY_DURING_TAKEOFF"
    };
    return names[r];
}
