#include "signing.h"

#include <stdio.h>
#include <string.h>
#include <time.h>

/* MAVLink time: 10 microsecond steps since 1 January 2015 */
#define EPOCH_2015 1420070400

static mavlink_signing_t signing;
static mavlink_signing_streams_t streams;
static int enabled;

int signing_load(const char *path)
{
    enabled = 0;
    memset(&signing, 0, sizeof signing);
    memset(&streams, 0, sizeof streams);

    FILE *f = fopen(path, "r");
    if (!f) {
        perror(path);
        return -1;
    }
    int ok = 1;
    for (int i = 0; i < 32 && ok; i++) {
        unsigned byte;
        ok = fscanf(f, "%2x", &byte) == 1;
        signing.secret_key[i] = (uint8_t)byte;
    }
    fclose(f);
    if (!ok) {
        fprintf(stderr, "%s: need 64 hex characters\n", path);
        return -1;
    }
    enabled = 1;    /* accept_unsigned_callback stays NULL: nothing unsigned */
    return 0;
}

int signing_enabled(void)
{
    return enabled;
}

void signing_attach(mavlink_status_t *parser)
{
    if (!enabled)
        return;
    /* A first message from a new sender may be at most 60 s old, so our clock
     * must move on even when nobody talks. */
    uint64_t now = (uint64_t)(time(NULL) - EPOCH_2015) * 100000u;
    if (now > signing.timestamp)
        signing.timestamp = now;
    parser->signing = &signing;
    parser->signing_streams = &streams;
}
