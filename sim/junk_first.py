#!/usr/bin/env python3
"""Junk packets first, then a normal flight: the operator must still be trusted.

Runs on Linux, or on QNX when MAVSHIELD_SSH is set (see scripts/qnx_vm.sh).
Exit code 0 means the flight worked and the junk sender got nothing back.
"""
import socket
import sys
import time

from harness import DRONE_PORT, GCS_PORT, TARGET, Flight, mav_frames


def main():
    junk = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    junk.settimeout(0.5)

    def send_junk():
        bad_crc = bytearray(mav_frames(255).heartbeat())
        bad_crc[-1] ^= 0xFF
        for data in (b"not mavlink", bytes(bad_crc), bytes(bad_crc[:8])):
            junk.sendto(data, ("127.0.0.1", GCS_PORT))
            junk.sendto(data, ("127.0.0.1", DRONE_PORT))
        time.sleep(0.5)

    with Flight("junk", drone_args=["--mission-side", "5"], before_drone=send_junk) as flight:
        flight.start_gcs(alt=6, mission_time=5)
        flight_ok = flight.finish_gcs(timeout=60) if flight.gcs else False
        try:
            junk_got = len(junk.recv(2048))
        except TimeoutError:
            junk_got = 0

    print(f"gateway on {TARGET}")
    print(f"operator flight ok: {flight_ok}")
    print(f"bytes sent back to the junk sender: {junk_got}")
    for line in flight.read("gateway.txt").splitlines():
        if "peer is" in line or line.startswith(("[proxy] GCS:", "[proxy] DRONE:", "[quarantine]")):
            print(line)
    if not flight_ok:
        print(flight.read("gcs.txt"))
    sys.exit(0 if flight_ok and not junk_got else 1)


if __name__ == "__main__":
    main()
