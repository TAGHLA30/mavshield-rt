"""Each safety rule, tested on the real gateway binary with a fake telemetry."""
import time
import unittest

from test_proxy import GatewayCase, mavlink, udp_socket

AUTO, STABILIZE, GUIDED, LAND = 3, 0, 4, 9
ON_GROUND = mavlink.MAV_LANDED_STATE_ON_GROUND
IN_AIR = mavlink.MAV_LANDED_STATE_IN_AIR
TAKEOFF = mavlink.MAV_LANDED_STATE_TAKEOFF


class DetectorTest(GatewayCase):
    def setUp(self):
        super().setUp()
        self.drone_mav = mavlink.MAVLink(None, srcSystem=1, srcComponent=1)
        self.gcs_mav = mavlink.MAVLink(None, srcSystem=255, srcComponent=190)

    def telemetry(self, armed, landed, mode=GUIDED):
        base = mavlink.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED
        if armed:
            base |= mavlink.MAV_MODE_FLAG_SAFETY_ARMED
        for msg in (self.drone_mav.heartbeat_encode(2, 3, base, mode, 4),
                    self.drone_mav.extended_sys_state_encode(0, landed)):
            self.drone.sendto(msg.pack(self.drone_mav), self.drone_addr)
            self.gcs.recv(2048)  # wait until the gateway has handled it

    def command(self, cmd, p1=0.0, p2=0.0):
        msg = self.gcs_mav.command_long_encode(1, 1, cmd, 0, p1, p2, 0, 0, 0, 0, 0)
        frame = msg.pack(self.gcs_mav)
        self.gcs_mav.seq = (self.gcs_mav.seq + 1) % 256
        return frame

    def assertForwarded(self, frame, sock=None):
        (sock or self.gcs).sendto(frame, self.gcs_addr)
        self.drone.settimeout(1.0)
        self.assertEqual(self.drone.recv(2048), frame)

    def assertBlocked(self, frame, reason, sock=None):
        (sock or self.gcs).sendto(frame, self.gcs_addr)
        self.assertNothingArrives(self.drone)
        self.assertIn(reason, self.log_since_start())

    def disarm(self, force=0.0):
        return self.command(mavlink.MAV_CMD_COMPONENT_ARM_DISARM, 0, force)

    def set_mode(self, mode):
        return self.command(mavlink.MAV_CMD_DO_SET_MODE, 1, mode)

    def test_disarm_is_fine_on_the_ground(self):
        self.telemetry(armed=True, landed=ON_GROUND)
        self.assertForwarded(self.disarm())

    def test_disarm_in_flight(self):
        self.telemetry(armed=True, landed=IN_AIR, mode=AUTO)
        self.assertBlocked(self.disarm(), "DISARM_IN_FLIGHT")

    def test_forced_disarm(self):
        self.telemetry(armed=True, landed=IN_AIR, mode=AUTO)
        self.assertBlocked(self.disarm(force=21196), "FORCED_ARM_DISARM")

    def emergencies(self):
        """The same five ways to say "bring the drone to safety"."""
        set_mode = self.gcs_mav.set_mode_encode(1, 1, LAND).pack(self.gcs_mav)
        return [self.command(mavlink.MAV_CMD_NAV_LAND),
                self.command(mavlink.MAV_CMD_NAV_RETURN_TO_LAUNCH),
                self.set_mode(LAND), self.set_mode(17),  # 17 = BRAKE
                set_mode]

    def test_operator_emergency_is_never_blocked_during_takeoff(self):
        self.telemetry(armed=True, landed=TAKEOFF)
        for frame in self.emergencies():
            self.assertForwarded(frame)
        self.assertIn("EMERGENCY_DURING_TAKEOFF", self.log_since_start())

    def test_operator_emergency_without_telemetry(self):
        time.sleep(3.3)
        for frame in self.emergencies():
            self.assertForwarded(frame)

    def test_operator_emergency_passes_rate_limit_and_replay(self):
        self.telemetry(armed=True, landed=IN_AIR, mode=AUTO)
        frame = self.command(mavlink.MAV_CMD_NAV_LAND)
        for _ in range(40):  # far above the command rate limit, same bytes
            self.assertForwarded(frame)

    def test_stranger_emergency_is_blocked(self):
        self.telemetry(armed=True, landed=TAKEOFF)
        with udp_socket() as stranger:
            self.assertBlocked(self.command(mavlink.MAV_CMD_NAV_LAND),
                               "UNKNOWN_SOURCE", sock=stranger)

    def test_manual_mode_during_takeoff(self):
        self.telemetry(armed=True, landed=TAKEOFF)
        self.assertBlocked(self.set_mode(STABILIZE), "UNSAFE_MODE_CHANGE")

    def test_forced_disarm_on_the_ground_is_allowed(self):
        self.telemetry(armed=True, landed=ON_GROUND)
        self.assertForwarded(self.disarm(force=21196))

    def test_land_is_fine_in_mission(self):
        self.telemetry(armed=True, landed=IN_AIR, mode=AUTO)
        self.assertForwarded(self.command(mavlink.MAV_CMD_NAV_LAND))

    def test_manual_mode_in_flight(self):
        self.telemetry(armed=True, landed=IN_AIR, mode=AUTO)
        self.assertBlocked(self.set_mode(STABILIZE), "UNSAFE_MODE_CHANGE")

    def test_takeoff_in_flight(self):
        self.telemetry(armed=True, landed=IN_AIR, mode=AUTO)
        self.assertBlocked(self.command(mavlink.MAV_CMD_NAV_TAKEOFF), "TAKEOFF_IN_FLIGHT")

    def test_flight_termination(self):
        self.telemetry(armed=False, landed=ON_GROUND)
        self.assertBlocked(self.command(mavlink.MAV_CMD_DO_FLIGHTTERMINATION, 1),
                           "FLIGHT_TERMINATION")

    def test_no_telemetry_means_no_disarm(self):
        time.sleep(3.3)  # the drone's last heartbeat becomes too old
        self.assertBlocked(self.disarm(), "NO_TELEMETRY")

    def test_replayed_command(self):
        self.telemetry(armed=False, landed=ON_GROUND)
        frame = self.command(mavlink.MAV_CMD_COMPONENT_ARM_DISARM, 1)
        self.assertForwarded(frame)
        self.assertBlocked(frame, "REPLAY")

    def test_stranger_cannot_command(self):
        self.telemetry(armed=False, landed=ON_GROUND)
        with udp_socket() as stranger:
            self.assertBlocked(self.command(mavlink.MAV_CMD_COMPONENT_ARM_DISARM, 1),
                               "UNKNOWN_SOURCE", sock=stranger)

    def test_drone_id_from_the_gcs_side(self):
        self.telemetry(armed=False, landed=ON_GROUND)
        fake = self.drone_mav.heartbeat_encode(2, 3, 0, 0, 3).pack(self.drone_mav)
        self.assertBlocked(fake, "SPOOFED_DRONE_ID")

    def position(self, boot_ms, lat):
        msg = self.drone_mav.global_position_int_encode(
            boot_ms, lat, 30000000, 0, 0, 0, 0, 0, 0)
        frame = msg.pack(self.drone_mav)
        self.drone.sendto(frame, self.drone_addr)
        self.assertEqual(self.gcs.recv(2048), frame)  # telemetry is never held

    def test_normal_movement_is_not_a_gps_jump(self):
        self.telemetry(armed=True, landed=IN_AIR, mode=AUTO)
        for i in range(5):  # about 10 m/s
            self.position(1000 + i * 200, 367538000 + i * 180)
        self.assertNotIn("GPS_JUMP", self.log_since_start())

    def test_gps_jump(self):
        self.telemetry(armed=True, landed=IN_AIR, mode=AUTO)
        self.position(1000, 367538000)
        self.position(1200, 367583000)  # about 500 m in 0.2 s
        self.assertIn("GPS_JUMP", self.log_since_start())

    def test_flood_is_limited_and_operator_still_works(self):
        self.telemetry(armed=False, landed=ON_GROUND)
        beat = self.gcs_mav.heartbeat_encode(6, 8, 0, 0, 0).pack(self.gcs_mav)
        self.drone.settimeout(0.3)
        got = 0
        with udp_socket() as stranger:
            start = time.monotonic()
            for i in range(2000):
                stranger.sendto(beat, self.gcs_addr)
                if i % 20 == 19:
                    time.sleep(0.002)
            sending = time.monotonic() - start
            try:
                while True:
                    self.drone.recv(2048)
                    got += 1
            except TimeoutError:
                pass
        # one message ID from strangers: burst 100, then 50 per second
        self.assertLessEqual(got, 100 + 50 * sending + 5)
        self.assertForwarded(self.command(mavlink.MAV_CMD_COMPONENT_ARM_DISARM, 1))
        self.assertIn("RATE_LIMIT", self.log_since_start())


if __name__ == "__main__":
    unittest.main()
