"""End-to-end tests of the gateway binary over real UDP sockets."""
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest

os.environ["MAVLINK20"] = "1"
from pymavlink.dialects.v20 import ardupilotmega as mavlink  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BINARY = os.path.join(ROOT, "build", "linux", "mavshield")


def free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def udp_socket():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    s.settimeout(1.0)
    return s


def heartbeat(sysid):
    mav = mavlink.MAVLink(None, srcSystem=sysid, srcComponent=1)
    return mav.heartbeat_encode(2, 3, 0, 0, 3).pack(mav)


class GatewayCase(unittest.TestCase):
    """A running gateway with one socket on each side."""

    extra_args = []

    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir=os.path.join(ROOT, "build", "tmp"))
        self.addCleanup(folder.cleanup)
        self.log_path = os.path.join(folder.name, "quarantine.csv")
        self.events_path = os.path.join(folder.name, "events.log")
        self.start_gateway()
        self.addCleanup(self.stop)
        self.gcs, self.drone = udp_socket(), udp_socket()
        self.addCleanup(self.gcs.close)
        self.addCleanup(self.drone.close)
        self.handshake()

    def start_gateway(self, attempts=3):
        # A "free" port can be taken again before the gateway binds it: retry.
        for _ in range(attempts):
            gcs_port, drone_port = free_port(), free_port()
            self.gcs_addr = ("127.0.0.1", gcs_port)
            self.drone_addr = ("127.0.0.1", drone_port)
            self.proc = subprocess.Popen(
                [BINARY, "-g", str(gcs_port), "-d", str(drone_port), "-q", self.log_path,
                 "-s", self.events_path, *self.extra_args],
                stdout=subprocess.PIPE, text=True)
            while line := self.proc.stdout.readline():
                if "listening" in line:
                    return
            self.proc.communicate()
        self.fail("gateway stopped during startup")

    def handshake(self):
        """Each side says hello so the proxy learns its address."""
        self.drone.sendto(heartbeat(1), self.drone_addr)
        time.sleep(0.05)
        self.gcs.sendto(heartbeat(255), self.gcs_addr)
        self.assertEqual(self.drone.recv(2048), heartbeat(255))

    def stop(self):
        if self.proc.stdout.closed:
            return
        if self.proc.poll() is None:
            self.proc.send_signal(signal.SIGINT)
        self.proc.communicate(timeout=5)

    def log_since_start(self):
        with open(self.log_path) as f:
            return f.read()

    def assertLogged(self, text, timeout=1.0):
        end = time.monotonic() + timeout
        while text not in self.log_since_start() and time.monotonic() < end:
            time.sleep(0.02)
        self.assertIn(text, self.log_since_start())

    def assertNothingArrives(self, sock):
        sock.settimeout(0.3)
        with self.assertRaises(socket.timeout):
            sock.recv(2048)

class ProxyTest(GatewayCase):
    def test_drone_to_gcs_is_byte_exact(self):
        self.drone.sendto(heartbeat(1), self.drone_addr)
        self.assertEqual(self.gcs.recv(2048), heartbeat(1))

    def test_junk_and_bad_crc_are_dropped(self):
        broken = bytearray(heartbeat(255))
        broken[-1] ^= 0xFF
        self.gcs.sendto(b"not mavlink at all", self.gcs_addr)
        self.gcs.sendto(bytes(broken), self.gcs_addr)
        self.assertNothingArrives(self.drone)

    def test_cut_frame_does_not_eat_the_next_one(self):
        self.gcs.sendto(heartbeat(255)[:8], self.gcs_addr)
        self.gcs.sendto(heartbeat(255), self.gcs_addr)
        self.assertEqual(self.drone.recv(2048), heartbeat(255))

    def test_two_frames_in_one_datagram(self):
        self.gcs.sendto(heartbeat(255) * 2, self.gcs_addr)
        self.assertEqual(self.drone.recv(2048), heartbeat(255))
        self.assertEqual(self.drone.recv(2048), heartbeat(255))

    def test_stranger_cannot_talk_as_the_drone(self):
        with udp_socket() as stranger:
            stranger.sendto(heartbeat(1), self.drone_addr)
            self.assertNothingArrives(self.gcs)

    def test_stranger_cannot_steal_telemetry(self):
        with udp_socket() as stranger:
            stranger.sendto(heartbeat(255), self.gcs_addr)
            self.drone.recv(2048)  # still inspected and forwarded (for now)
            self.drone.sendto(heartbeat(1), self.drone_addr)
            self.assertEqual(self.gcs.recv(2048), heartbeat(1))
            self.assertNothingArrives(stranger)


class JunkFirstTest(GatewayCase):
    """Junk packets reach both ports before the real drone and ground station."""

    def handshake(self):
        self.junk = udp_socket()
        self.addCleanup(self.junk.close)
        bad_crc = bytearray(heartbeat(255))
        bad_crc[-1] ^= 0xFF
        for data in (b"not mavlink", bytes(bad_crc), heartbeat(255)[:8]):
            self.junk.sendto(data, self.gcs_addr)
            self.junk.sendto(data, self.drone_addr)
        time.sleep(0.2)
        super().handshake()

    def test_real_drone_and_operator_still_get_their_roles(self):
        # the drone's telemetry reaches the operator, not the junk sender
        self.drone.sendto(heartbeat(1), self.drone_addr)
        self.assertEqual(self.gcs.recv(2048), heartbeat(1))
        self.assertNothingArrives(self.junk)
        # and only the operator may change things
        mav = mavlink.MAVLink(None, srcSystem=255, srcComponent=190)
        arm = mav.command_long_encode(1, 1, 400, 0, 1, 0, 0, 0, 0, 0, 0).pack(mav)
        self.gcs.sendto(arm, self.gcs_addr)
        self.assertEqual(self.drone.recv(2048), arm)


class EventLogTest(GatewayCase):
    def test_security_events_reach_the_file_log(self):
        broken_in = heartbeat(1)  # drone ID on the GCS side
        self.gcs.sendto(broken_in, self.gcs_addr)
        self.assertNothingArrives(self.drone)
        self.stop()
        with open(self.events_path) as f:
            text = f.read()
        for expected in ("INFO gateway started", "BLOCK SPOOFED_DRONE_ID",
                         "INFO totals: blocked=1 ", "INFO gateway stopped"):
            self.assertIn(expected, text)


class StatusTest(GatewayCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir=os.path.join(ROOT, "build", "tmp"))
        self.addCleanup(folder.cleanup)
        self.status_path = os.path.join(folder.name, "status.txt")
        self.extra_args = ["-S", self.status_path]
        super().setUp()

    def test_status_text_counts_what_happened(self):
        self.gcs.sendto(heartbeat(1), self.gcs_addr)  # drone ID on the GCS side
        self.assertNothingArrives(self.drone)
        self.stop()
        with open(self.status_path) as f:
            values = f.read().splitlines()
        for line in ("flight_state DISARMED", "gcs_received 2", "gcs_forwarded 1",
                     "blocked 1", "alerts 0", "block SPOOFED_DRONE_ID 1"):
            self.assertIn(line, values)


class LatencyTest(GatewayCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir=os.path.join(ROOT, "build", "tmp"))
        self.addCleanup(folder.cleanup)
        self.csv_path = os.path.join(folder.name, "latency.csv")
        self.extra_args = ["-l", self.csv_path]
        super().setUp()

    def test_statistics_and_histogram_on_exit(self):
        self.proc.send_signal(signal.SIGINT)
        out, _ = self.proc.communicate(timeout=5)
        # one GCS message was sent in setUp
        self.assertIn("[latency] messages=1 ", out)
        with open(self.csv_path) as f:
            rows = f.read().splitlines()
        self.assertEqual(rows[0], "latency_us,count")
        self.assertEqual(sum(int(r.split(",")[1]) for r in rows[1:]), 1)


class FlightTest(unittest.TestCase):
    def test_full_flight_through_the_proxy(self):
        gcs_port, drone_port = free_port(), free_port()
        proxy = subprocess.Popen([BINARY, "-g", str(gcs_port), "-d", str(drone_port)],
                                 stdout=subprocess.DEVNULL)
        self.addCleanup(proxy.wait)
        self.addCleanup(proxy.terminate)
        drone = subprocess.Popen(
            [sys.executable, os.path.join(ROOT, "sim", "drone_sim.py"),
             "--url", f"udpout:127.0.0.1:{drone_port}", "--mission-side", "5",
             "--control-port", "0"],
            stdout=subprocess.DEVNULL)
        self.addCleanup(drone.wait)
        self.addCleanup(drone.terminate)
        gcs = subprocess.run(
            [sys.executable, os.path.join(ROOT, "sim", "gcs_sim.py"),
             "--url", f"udpout:127.0.0.1:{gcs_port}", "--alt", "6",
             "--mission-time", "5"],
            capture_output=True, text=True, timeout=60)
        self.assertEqual(gcs.returncode, 0, gcs.stdout + gcs.stderr)
        self.assertIn("flight complete", gcs.stdout)


if __name__ == "__main__":
    unittest.main()
