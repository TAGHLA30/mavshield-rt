#!/usr/bin/env python3
"""Fake ArduCopter drone.

Sends HEARTBEAT, GLOBAL_POSITION_INT, SYS_STATUS, EXTENDED_SYS_STATE and
ATTITUDE. Flies takeoff -> mission -> land. It obeys commands, so you can see
when an attack reaches it (for example: a forced disarm in flight = crash).

  --auto   fly by itself (no ground station needed)
  --log    save every sent/received message ID to a CSV file
"""
import argparse
import csv
import math
import os
import signal
import socket
import time

os.environ["MAVLINK20"] = "1"
from pymavlink import mavutil  # noqa: E402

mav = mavutil.mavlink

# ArduCopter flight modes
STABILIZE, AUTO, GUIDED, LAND = 0, 3, 4, 9
MODE_NAMES = {STABILIZE: "STABILIZE", AUTO: "AUTO", GUIDED: "GUIDED", LAND: "LAND"}

FORCE_DISARM = 21196  # ArduPilot "magic number" for a forced disarm
HOME_LAT, HOME_LON = 36.7538, 3.0588
M_PER_DEG = 111_320.0
CLIMB_MS, DESCEND_MS, CRUISE_MS = 4.0, 2.0, 5.0


class Drone:
    def __init__(self, mission_side):
        self.mode = STABILIZE
        self.armed = False
        self.x = self.y = self.alt = 0.0  # metres from home (x=east, y=north)
        self.vx = self.vy = self.vz = 0.0
        self.target_alt = 0.0
        s = mission_side
        self.waypoints = [(s, 0.0), (s, s), (0.0, s), (0.0, 0.0)]
        self.wp = 0
        self.crashed = False
        self.gps_offset_m = 0.0  # set by a simulated GPS spoofer

    def landed_state(self):
        if self.alt <= 0.1 and self.vz <= 0:
            return mav.MAV_LANDED_STATE_ON_GROUND
        if self.mode == LAND:
            return mav.MAV_LANDED_STATE_LANDING
        if self.mode == GUIDED and self.alt < self.target_alt - 0.5:
            return mav.MAV_LANDED_STATE_TAKEOFF
        return mav.MAV_LANDED_STATE_IN_AIR

    def set_mode(self, mode):
        if mode not in MODE_NAMES:
            return False
        self.mode = mode
        print(f"[drone] mode -> {MODE_NAMES[mode]}")
        return True

    def arm(self, on, force=False):
        in_air = self.alt > 0.5
        if on:
            if self.crashed:
                return False
            self.armed = True
        elif in_air:
            if not force:
                return False
            self.armed = False
            self.crashed = True
            print(f"[drone] !!! DISARMED IN FLIGHT at {self.alt:.1f} m - CRASH !!!")
        else:
            self.armed = False
        print(f"[drone] armed = {self.armed}")
        return True

    def takeoff(self, alt):
        if not self.armed or self.mode != GUIDED or not alt > 0:
            return False
        self.target_alt = alt
        print(f"[drone] takeoff to {alt:.0f} m")
        return True

    def step(self, dt):
        self.vx = self.vy = self.vz = 0.0
        if self.crashed:
            self.vz = -15.0 if self.alt > 0 else 0.0
        elif not self.armed:
            return
        elif self.mode == GUIDED:
            if self.alt < self.target_alt:
                self.vz = min(CLIMB_MS, (self.target_alt - self.alt) / dt)
        elif self.mode == AUTO and self.alt > 0.5 and self.wp < len(self.waypoints):
            tx, ty = self.waypoints[self.wp]
            dx, dy = tx - self.x, ty - self.y
            dist = math.hypot(dx, dy)
            if dist <= CRUISE_MS * dt:
                self.x, self.y = tx, ty
                self.wp += 1
                print(f"[drone] waypoint {self.wp}/{len(self.waypoints)} reached")
            else:
                self.vx, self.vy = CRUISE_MS * dx / dist, CRUISE_MS * dy / dist
        elif self.mode == LAND:
            self.vz = -DESCEND_MS

        self.x += self.vx * dt
        self.y += self.vy * dt
        self.alt = max(0.0, self.alt + self.vz * dt)

        if self.mode == LAND and self.armed and self.alt == 0.0:
            print("[drone] landed")
            self.arm(False)
            self.target_alt = 0.0
            self.wp = 0

    def command(self, msg):
        """Handle a command message. Returns a MAV_RESULT."""
        cmd = msg.command
        if cmd == mav.MAV_CMD_COMPONENT_ARM_DISARM:
            ok = self.arm(msg.param1 == 1, force=int(msg.param2) == FORCE_DISARM)
        elif cmd == mav.MAV_CMD_NAV_TAKEOFF:
            ok = self.takeoff(msg.param7)
        elif cmd == mav.MAV_CMD_NAV_LAND:
            ok = self.armed and self.set_mode(LAND)
        elif cmd == mav.MAV_CMD_DO_SET_MODE:
            ok = self.set_mode(int(msg.param2))
        elif cmd == mav.MAV_CMD_MISSION_START:
            ok = self.armed and self.set_mode(AUTO)
        else:
            return mav.MAV_RESULT_UNSUPPORTED
        return mav.MAV_RESULT_ACCEPTED if ok else mav.MAV_RESULT_DENIED

    def autopilot(self, t):
        """The --auto script: fly one full mission."""
        if not self.armed and t > 3 and self.alt == 0 and not hasattr(self, "flown"):
            self.set_mode(GUIDED)
            self.arm(True)
            self.takeoff(20.0)
            self.flown = True
        elif self.mode == GUIDED and self.armed and self.alt >= 19.9:
            self.set_mode(AUTO)
        elif self.mode == AUTO and self.wp >= len(self.waypoints):
            self.set_mode(LAND)


class Link:
    """pymavlink connection that can write every message ID to a CSV file."""

    def __init__(self, url, log_path):
        self.conn = mavutil.mavlink_connection(url, source_system=1, source_component=1)
        self.log = None
        if log_path:
            self.file = open(log_path, "w", newline="")
            self.log = csv.writer(self.file)
            self.log.writerow(["time_s", "dir", "sysid", "compid", "msgid", "name"])
        self.start = time.monotonic()

    def record(self, direction, sysid, compid, msg):
        if self.log:
            self.log.writerow([f"{time.monotonic() - self.start:.3f}", direction,
                               sysid, compid, msg.get_msgId(), msg.get_type()])

    def send(self, msg):
        self.conn.mav.send(msg)
        self.record("tx", 1, 1, msg)

    def receive(self):
        while True:
            msg = self.conn.recv_match(blocking=False)
            if msg is None:
                return
            if msg.get_type() == "BAD_DATA":
                continue
            self.record("rx", msg.get_srcSystem(), msg.get_srcComponent(), msg)
            yield msg


def send_telemetry(link, d, tick, boot_ms):
    """Called at 10 Hz. tick % 10 == 0 is once per second."""
    enc = link.conn.mav
    heading = math.atan2(d.vx, d.vy) if d.vx or d.vy else 0.0
    link.send(enc.attitude_encode(boot_ms, 0.0, 0.0, heading, 0.0, 0.0, 0.0))

    if tick % 2 == 0:  # 5 Hz
        lat = HOME_LAT + (d.y + d.gps_offset_m) / M_PER_DEG
        lon = HOME_LON + d.x / (M_PER_DEG * math.cos(math.radians(HOME_LAT)))
        link.send(enc.global_position_int_encode(
            boot_ms, int(lat * 1e7), int(lon * 1e7),
            int((d.alt + 100) * 1000), int(d.alt * 1000),
            int(d.vy * 100), int(d.vx * 100), int(-d.vz * 100),
            int(math.degrees(heading) % 360 * 100)))

    if tick % 5 == 0:  # 2 Hz
        link.send(enc.extended_sys_state_encode(
            mav.MAV_VTOL_STATE_UNDEFINED, d.landed_state()))

    if tick % 10 == 0:  # 1 Hz
        base = mav.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED
        if d.armed:
            base |= mav.MAV_MODE_FLAG_SAFETY_ARMED
        link.send(enc.heartbeat_encode(
            mav.MAV_TYPE_QUADROTOR, mav.MAV_AUTOPILOT_ARDUPILOTMEGA, base, d.mode,
            mav.MAV_STATE_ACTIVE if d.armed else mav.MAV_STATE_STANDBY))
        link.send(enc.sys_status_encode(0, 0, 0, 250, 12600, 1500, 87, 0, 0, 0, 0, 0, 0))


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", default="udpout:127.0.0.1:14560",
                    help="where to send (the gateway drone port)")
    ap.add_argument("--auto", action="store_true", help="fly without a ground station")
    ap.add_argument("--log", help="CSV file for the normal-flight log")
    ap.add_argument("--control-port", type=int, default=14570,
                    help="local port for the simulated GPS spoofer (0 = off)")
    ap.add_argument("--duration", type=float, default=0, help="stop after N seconds")
    ap.add_argument("--mission-side", type=float, default=30.0,
                    help="side of the square mission, metres")
    args = ap.parse_args()

    # Stop cleanly on Ctrl+C and on kill, also when started in the background
    # (a shell then starts us with SIGINT ignored). The CSV log gets flushed.
    signal.signal(signal.SIGINT, signal.default_int_handler)
    signal.signal(signal.SIGTERM, signal.default_int_handler)

    # GPS spoofing happens over the air, not over MAVLink. To simulate it, the
    # attacker script sends "gps <metres>" to this local port.
    control = None
    if args.control_port:
        control = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        control.bind(("127.0.0.1", args.control_port))
        control.setblocking(False)

    link = Link(args.url, args.log)
    drone = Drone(args.mission_side)
    dt, tick = 0.1, 0
    next_time = time.monotonic()
    print(f"[drone] sending to {args.url}", flush=True)
    try:
        while not args.duration or tick * dt < args.duration:
            for msg in link.receive():
                kind = msg.get_type()
                if kind == "COMMAND_LONG" and msg.target_system in (0, 1):
                    result = drone.command(msg)
                    print(f"[drone] command {msg.command} from sys {msg.get_srcSystem()}: "
                          f"{'accepted' if result == 0 else 'refused'}")
                    link.send(link.conn.mav.command_ack_encode(msg.command, result))
                elif kind == "SET_MODE" and msg.target_system in (0, 1):
                    drone.set_mode(msg.custom_mode)
            if control:
                try:
                    word, value = control.recv(64).decode().split()
                    if word == "gps":
                        drone.gps_offset_m = float(value)
                        print(f"[drone] GPS spoofed: position shifted {float(value):.0f} m")
                except (BlockingIOError, ValueError):
                    pass
            if args.auto:
                drone.autopilot(tick * dt)
            drone.step(dt)
            send_telemetry(link, drone, tick, int(tick * dt * 1000))
            tick += 1
            next_time += dt
            time.sleep(max(0.0, next_time - time.monotonic()))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
