"""MAVLink 2 signing enforcement (gateway option -k)."""
import os
import secrets
import subprocess
import sys
import tempfile
import time
import unittest

from test_proxy import BINARY, ROOT, GatewayCase, free_port, heartbeat, mavlink, udp_socket

KEY = secrets.token_bytes(32)


def signer(key=KEY, age_s=0.0):
    """A ground station that signs, with a clock `age_s` seconds in the past."""
    m = mavlink.MAVLink(None, srcSystem=255, srcComponent=190)
    m.signing.secret_key = key
    m.signing.sign_outgoing = True
    m.signing.link_id = 1
    m.signing.timestamp = int((time.time() - 1420070400 - age_s) * 100_000)
    return m


def key_file(case, key=KEY):
    folder = tempfile.TemporaryDirectory(dir=os.path.join(ROOT, "build", "tmp"))
    case.addCleanup(folder.cleanup)
    path = os.path.join(folder.name, "test.key")
    with open(path, "w") as f:
        f.write(key.hex() + "\n")
    return path


class SigningTest(GatewayCase):
    def setUp(self):
        self.extra_args = ["-k", key_file(self)]
        super().setUp()

    def hello(self, m):
        return m.heartbeat_encode(6, 8, 0, 0, 0).pack(m)

    def operator_hello(self):
        self.gcs.sendto(self.hello(self.operator), self.gcs_addr)
        self.drone.recv(2048)

    def handshake(self):
        """Replaces the unsigned GCS hello of the other tests."""
        self.operator = signer()
        self.drone.sendto(heartbeat(1), self.drone_addr)
        time.sleep(0.05)
        self.operator_hello()

    def arm(self, m):
        return m.command_long_encode(1, 1, 400, 0, 1, 0, 0, 0, 0, 0, 0).pack(m)

    def assertBadSignature(self, frame, sock=None):
        (sock or self.gcs).sendto(frame, self.gcs_addr)
        self.assertNothingArrives(self.drone)
        self.assertIn("BAD_SIGNATURE", self.log_since_start())

    def test_signed_command_is_forwarded_unchanged(self):
        frame = self.arm(self.operator)
        self.gcs.sendto(frame, self.gcs_addr)
        self.assertEqual(self.drone.recv(2048), frame)

    def test_unsigned_is_blocked(self):
        plain = mavlink.MAVLink(None, srcSystem=255, srcComponent=190)
        self.assertBadSignature(self.arm(plain))

    def test_wrong_key_is_blocked(self):
        self.assertBadSignature(self.arm(signer(key=secrets.token_bytes(32))))

    def test_old_timestamp_is_blocked(self):
        old = signer(age_s=120)
        old.signing.link_id = 2  # a sender the gateway has not seen yet
        self.assertBadSignature(self.arm(old))

    def test_replayed_frame_is_blocked(self):
        frame = self.arm(self.operator)
        self.gcs.sendto(frame, self.gcs_addr)
        self.drone.recv(2048)
        self.assertBadSignature(frame)

    def test_unsigned_stranger_cannot_take_the_telemetry(self):
        with udp_socket() as stranger:
            stranger.sendto(heartbeat(255), self.gcs_addr)
            self.assertNothingArrives(self.drone)
            self.drone.sendto(heartbeat(1), self.drone_addr)
            self.assertEqual(self.gcs.recv(2048), heartbeat(1))
            self.assertNothingArrives(stranger)


class SignedFlightTest(unittest.TestCase):
    def test_full_flight_with_signing(self):
        path = key_file(self)
        gcs_port, drone_port = free_port(), free_port()
        proxy = subprocess.Popen(
            [BINARY, "-g", str(gcs_port), "-d", str(drone_port), "-k", path],
            stdout=subprocess.PIPE, text=True)
        drone = subprocess.Popen(
            [sys.executable, os.path.join(ROOT, "sim", "drone_sim.py"),
             "--url", f"udpout:127.0.0.1:{drone_port}", "--mission-side", "5",
             "--control-port", "0"], stdout=subprocess.DEVNULL)
        try:
            gcs = subprocess.run(
                [sys.executable, os.path.join(ROOT, "sim", "gcs_sim.py"),
                 "--url", f"udpout:127.0.0.1:{gcs_port}", "--alt", "6",
                 "--mission-time", "5", "--key", path],
                capture_output=True, text=True, timeout=60)
        finally:
            drone.terminate()
            drone.wait()
            proxy.terminate()
            out, _ = proxy.communicate()
        self.assertEqual(gcs.returncode, 0, gcs.stdout + gcs.stderr)
        self.assertIn("[quarantine] blocked=0 ", out)


if __name__ == "__main__":
    unittest.main()
