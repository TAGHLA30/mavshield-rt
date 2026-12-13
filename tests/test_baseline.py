"""The learned message-ID detector."""
import os
import tempfile
import unittest

from test_proxy import ROOT, GatewayCase, mavlink


class BaselineTest(GatewayCase):
    """Trained on: HEARTBEAT and SYSTEM_TIME taking turns."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir=os.path.join(ROOT, "build", "tmp"))
        self.addCleanup(folder.cleanup)
        training = os.path.join(folder.name, "normal.csv")
        with open(training, "w") as f:
            f.write("time_s,dir,sysid,compid,msgid,name\n")
            for i in range(100):
                f.write(f"{i}.0,rx,255,190,{0 if i % 2 == 0 else 2},x\n")
        self.extra_args = ["-b", training]
        super().setUp()
        self.mav = mavlink.MAVLink(None, srcSystem=255, srcComponent=190)

    def send(self, msg):
        frame = msg.pack(self.mav)
        self.gcs.sendto(frame, self.gcs_addr)
        self.assertEqual(self.drone.recv(2048), frame)  # alerts never hold

    def normal(self, n=10):
        for _ in range(n):
            self.send(self.mav.system_time_encode(1, 1))
            self.send(self.mav.heartbeat_encode(6, 8, 0, 0, 0))

    def test_normal_traffic_has_no_alert(self):
        self.normal()
        self.assertNotIn("ANOMALY", self.log_since_start())

    def test_unusual_message_raises_an_alert(self):
        self.normal()
        self.send(self.mav.log_request_list_encode(1, 1, 0, 0xFFFF))
        self.send(self.mav.heartbeat_encode(6, 8, 0, 0, 0))
        self.assertIn("ANOMALY", self.log_since_start())


if __name__ == "__main__":
    unittest.main()
