#include "gps.h"

#include <math.h>

#define MAX_SPEED_MS 40.0   /* faster than any small drone */
#define NOISE_M 5.0         /* normal GPS noise */
#define M_PER_DEG 111320.0
#define DEG_TO_RAD 0.017453292519943295

int gps_check(gps_t *g, const mavlink_message_t *msg)
{
    mavlink_global_position_int_t p;
    mavlink_msg_global_position_int_decode(msg, &p);
    if (p.lat == 0 && p.lon == 0)   /* no GPS fix yet */
        return 0;

    int jump = 0;
    /* A smaller time than before means the drone rebooted: start again. */
    if (g->has_fix && p.time_boot_ms >= g->boot_ms) {
        double dt = (p.time_boot_ms - g->boot_ms) / 1000.0;
        double north = (p.lat - (double)g->lat) * 1e-7 * M_PER_DEG;
        double east = (p.lon - (double)g->lon) * 1e-7 * M_PER_DEG *
                      cos(p.lat * 1e-7 * DEG_TO_RAD);
        jump = hypot(north, east) > MAX_SPEED_MS * dt + NOISE_M;
    }
    g->has_fix = 1;
    g->lat = p.lat;
    g->lon = p.lon;
    g->boot_ms = p.time_boot_ms;
    return jump;
}
