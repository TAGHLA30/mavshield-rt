/* GPS jump check: the drone cannot move faster than physics allows. */
#ifndef MAVSHIELD_GPS_H
#define MAVSHIELD_GPS_H

#include <stdint.h>

#include <ardupilotmega/mavlink.h>

typedef struct {
    int has_fix;
    int32_t lat, lon;   /* degrees * 1e7 */
    uint32_t boot_ms;
} gps_t;

/* Call for every GLOBAL_POSITION_INT from the drone. Returns 1 on a jump. */
int gps_check(gps_t *g, const mavlink_message_t *msg);

#endif
