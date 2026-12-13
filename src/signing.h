/*
 * MAVLink 2 message signing enforcement (optional, "-k keyfile").
 *
 * MAVLink 2 has signing, but it must be switched on. When the gateway has the
 * key, every message from the ground side must carry a valid signature and a
 * new timestamp, or it is quarantined. The check itself is the one in the
 * official c_library_v2 headers (SHA-256).
 */
#ifndef MAVSHIELD_SIGNING_H
#define MAVSHIELD_SIGNING_H

#include <ardupilotmega/mavlink.h>

/* Read 64 hex characters (32 bytes) from `path`. Returns -1 on error. */
int signing_load(const char *path);
int signing_enabled(void);
/* Make this parser verify signatures. Does nothing without a key. */
void signing_attach(mavlink_status_t *parser);

#endif
