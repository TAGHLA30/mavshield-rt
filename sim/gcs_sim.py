#!/usr/bin/env python3
"""Fake ground station: runs one normal flight through the gateway.

arm -> takeoff -> mission (AUTO) -> land. Exit code 0 means every command was
accepted by the drone.
"""
import argparse
import os
import sys
import time

os.environ["MAVLINK20"] = "1"
from pymavlink import mavutil  # noqa: E402

mav = mavutil.mavlink
AUTO, GUIDED = 3, 4


class GCS:
    def __init__(self, url):
        self.conn = mavutil.mavlink_connection(url, source_system=255, source_component=190)
        self.last_heartbeat = 0.0
        self.capture = None  # file that records the commands we send
        self.beats = 0
        self.state = {}  # latest message of each type

    def pump(self):
        """Send our periodic messages and read what arrived."""
        if time.monotonic() - self.last_heartbeat >= 1.0:
            self.conn.mav.heartbeat_send(mav.MAV_TYPE_GCS, mav.MAV_AUTOPILOT_INVALID, 0, 0, 0)
            self.last_heartbeat = time.monotonic()
            # like a real ground station: clock messages too
            self.conn.mav.system_time_send(int(time.time() * 1e6), 0)
            if self.beats % 5 == 2:
                self.conn.mav.timesync_send(0, time.monotonic_ns())
            self.beats += 1
        msg = self.conn.recv_match(blocking=True, timeout=0.05)
        if msg is not None:
            self.state[msg.get_type()] = msg
        return msg

    def wait(self, what, condition, timeout=60.0):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            self.pump()
            if condition(self.state):
                print(f"[gcs] OK: {what}", flush=True)
                return
        sys.exit(f"[gcs] TIMEOUT waiting for: {what}")

    def command(self, name, cmd, *params):
        params = list(params) + [0.0] * (7 - len(params))
        self.state.pop("COMMAND_ACK", None)
        msg = self.conn.mav.command_long_encode(1, 1, cmd, 0, *params)
        self.conn.mav.send(msg)
        if self.capture:
            # what an attacker listening on the radio link would get
            self.capture.write(f"{cmd} {msg.get_msgbuf().hex()}\n")
            self.capture.flush()
        self.wait(f"{name} acknowledged",
                  lambda s: "COMMAND_ACK" in s and s["COMMAND_ACK"].command == cmd, 5.0)
        if self.state["COMMAND_ACK"].result != mav.MAV_RESULT_ACCEPTED:
            sys.exit(f"[gcs] drone refused {name}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--url", default="udpout:127.0.0.1:14550",
                    help="where to send (the gateway GCS port)")
    ap.add_argument("--alt", type=float, default=20.0, help="takeoff height, metres")
    ap.add_argument("--mission-time", type=float, default=26.0, help="seconds in AUTO")
    ap.add_argument("--key", help="file with 64 hex characters: sign our messages")
    ap.add_argument("--capture", help="save sent command frames (for the replay attack)")
    args = ap.parse_args()

    gcs = GCS(args.url)
    if args.key:
        with open(args.key) as f:
            key = bytes.fromhex(f.read().strip())
        # telemetry from the drone is not signed, so accept it
        gcs.conn.setup_signing(key, sign_outgoing=True,
                               allow_unsigned_callback=lambda *_: True)
    if args.capture:
        gcs.capture = open(args.capture, "w")
    gcs.wait("drone heartbeat", lambda s: "HEARTBEAT" in s, 10.0)
    # what a ground station asks for when it connects
    gcs.conn.mav.request_data_stream_send(1, 1, mav.MAV_DATA_STREAM_ALL, 4, 1)
    gcs.conn.mav.param_request_list_send(1, 1)
    gcs.conn.mav.mission_request_list_send(1, 1)
    gcs.command("GUIDED mode", mav.MAV_CMD_DO_SET_MODE,
                mav.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED, GUIDED)
    gcs.command("arm", mav.MAV_CMD_COMPONENT_ARM_DISARM, 1)
    gcs.command("takeoff", mav.MAV_CMD_NAV_TAKEOFF, 0, 0, 0, 0, 0, 0, args.alt)
    gcs.wait("takeoff height", lambda s: "GLOBAL_POSITION_INT" in s
             and s["GLOBAL_POSITION_INT"].relative_alt >= (args.alt - 0.5) * 1000)
    gcs.command("mission start", mav.MAV_CMD_MISSION_START)

    end = time.monotonic() + args.mission_time
    while time.monotonic() < end:
        gcs.pump()

    gcs.command("land", mav.MAV_CMD_NAV_LAND)
    gcs.wait("disarmed on the ground", lambda s: "HEARTBEAT" in s
             and not s["HEARTBEAT"].base_mode & mav.MAV_MODE_FLAG_SAFETY_ARMED)
    print("[gcs] flight complete")


if __name__ == "__main__":
    main()
