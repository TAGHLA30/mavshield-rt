"""Start a gateway and a simulated flight from a script."""
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BINARY = os.path.join(ROOT, "build", "linux", "mavshield")
WORK = os.path.join(ROOT, "build", "work")
GCS_PORT, DRONE_PORT, CONTROL_PORT = 24550, 24560, 24570


def mav_frames(sysid):
    """A tiny helper to build frames that claim to come from `sysid`."""
    os.environ["MAVLINK20"] = "1"
    from pymavlink.dialects.v20 import ardupilotmega as mavlink

    class Frames:
        def heartbeat(self):
            m = mavlink.MAVLink(None, srcSystem=sysid, srcComponent=1)
            return m.heartbeat_encode(2, 3, 0, 0, 3).pack(m)

    return Frames()


def script(name):
    return os.path.join(ROOT, "sim", name)


class Flight:
    """One gateway + one drone simulator + (on demand) one ground station."""

    def __init__(self, name, gateway_args=(), drone_args=()):
        os.makedirs(WORK, exist_ok=True)
        self.path = lambda suffix: os.path.join(WORK, f"{name}.{suffix}")
        self.qlog = self.path("quarantine.csv")
        self.capture = self.path("capture.txt")
        self.gateway_args = list(gateway_args)
        self.drone_args = list(drone_args)
        self.procs, self.files = [], []

    def _start(self, suffix, cmd):
        out = open(self.path(suffix), "w")
        self.files.append(out)
        proc = subprocess.Popen(cmd, stdout=out, stderr=subprocess.STDOUT)
        self.procs.append(proc)
        return proc

    def __enter__(self):
        self.gateway = self._start("gateway.txt", [
            BINARY, "-g", str(GCS_PORT), "-d", str(DRONE_PORT), "-q", self.qlog,
            *self.gateway_args])
        time.sleep(0.2)
        self.drone = self._start("drone.txt", [
            sys.executable, "-u", script("drone_sim.py"),
            "--url", f"udpout:127.0.0.1:{DRONE_PORT}",
            "--control-port", str(CONTROL_PORT), *self.drone_args])
        time.sleep(1.0)
        return self

    def __exit__(self, *exc):
        # ground station and drone first, gateway last
        for proc in reversed(self.procs):
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=10)
        for f in self.files:
            f.close()

    def start_gcs(self, alt=20.0, mission_time=20.0):
        self.gcs = self._start("gcs.txt", [
            sys.executable, "-u", script("gcs_sim.py"),
            "--url", f"udpout:127.0.0.1:{GCS_PORT}", "--alt", str(alt),
            "--mission-time", str(mission_time), "--capture", self.capture])

    def read(self, suffix):
        with open(self.path(suffix)) as f:
            return f.read()

    def wait_drone(self, text, timeout=60):
        """Wait until the drone simulator prints `text`."""
        end = time.monotonic() + timeout
        while text not in self.read("drone.txt"):
            if time.monotonic() > end or self.gcs.poll() not in (None, 0):
                raise RuntimeError(f"drone never printed {text!r}\n{self.read('gcs.txt')}")
            time.sleep(0.1)

    def finish_gcs(self, timeout=90):
        """True when the whole normal flight worked."""
        return self.gcs.wait(timeout=timeout) == 0
