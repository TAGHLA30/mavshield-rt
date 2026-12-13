"""Start a gateway and a simulated flight from a script.

With MAVSHIELD_SSH set (scripts/qnx_vm.sh does it) the gateway runs on the
target instead: that variable holds the ssh command that reaches it.
"""
import os
import shlex
import subprocess
import sys
import time

from attacker import parse_reasons, read_reasons

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BINARY = os.path.join(ROOT, "build", "linux", "mavshield")
WORK = os.path.join(ROOT, "build", "work")
REMOTE = shlex.split(os.environ.get("MAVSHIELD_SSH", ""))
REMOTE_DIR = os.environ.get("MAVSHIELD_DIR", "/data/home/root/mavshield")
GCS_PORT, DRONE_PORT = (14550, 14560) if REMOTE else (24550, 24560)
CONTROL_PORT = 24570
EXTRA_ARGS = os.environ.get("MAVSHIELD_EXTRA", "")  # more gateway options on QNX
RESULTS = os.environ.get("MAVSHIELD_RESULTS") or (
    os.path.join(ROOT, "results", "qnx") if REMOTE else os.path.join(ROOT, "results"))
TARGET = "QNX 8.0 in QEMU/KVM, user networking" if REMOTE else "Linux"
if EXTRA_ARGS:
    TARGET += f", options {EXTRA_ARGS}"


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

    def __init__(self, name, gateway_args=(), drone_args=(), before_drone=None):
        self.before_drone = before_drone  # runs when only the gateway is up
        os.makedirs(WORK, exist_ok=True)
        self.path = lambda suffix: os.path.join(WORK, f"{name}.{suffix}")
        self.qlog = self.path("quarantine.csv")
        self.capture = self.path("capture.txt")
        self.gateway_args = list(gateway_args)
        self.drone_args = list(drone_args)
        self.procs, self.files = [], []
        self.fetch = {}  # remote file -> local path, copied when we stop

    def _start(self, suffix, cmd, stdin=None):
        out = open(self.path(suffix), "w")
        self.files.append(out)
        proc = subprocess.Popen(cmd, stdout=out, stderr=subprocess.STDOUT, stdin=stdin)
        self.procs.append(proc)
        return proc

    def _start_remote_gateway(self):
        """Over ssh; a line on stdin stops the gateway with SIGINT."""
        args = ["-g", str(GCS_PORT), "-d", str(DRONE_PORT), "-q", "q.csv"]
        given = iter(self.gateway_args)
        for option in given:
            value = next(given)
            if option == "-b":
                value = "normal_flight.csv"  # copied by "qnx_vm.sh deploy"
            elif option == "-l":
                self.fetch["latency.csv"], value = value, "latency.csv"
            args += [option, value]
        args += shlex.split(EXTRA_ARGS)
        script = (f"cd {shlex.quote(REMOTE_DIR)} && rm -f q.csv latency.csv && "
                  f"{{ ./mavshield {shlex.join(args)} & p=$!; read x; "
                  "kill -INT $p; wait $p; }")
        self.gateway = self._start("gateway.txt", [*REMOTE, script], subprocess.PIPE)
        end = time.monotonic() + 15
        while "listening" not in self.read("gateway.txt"):
            if self.gateway.poll() is not None or time.monotonic() > end:
                raise RuntimeError(f"remote gateway: {self.read('gateway.txt')}")
            time.sleep(0.1)

    def _remote_file(self, name):
        return subprocess.run([*REMOTE, f"cat {REMOTE_DIR}/{name}"], check=True,
                              capture_output=True, text=True, timeout=30).stdout

    def reasons(self):
        """Reasons the gateway has written to its quarantine log so far."""
        if not REMOTE:
            return read_reasons(self.qlog)
        return parse_reasons(self._remote_file("q.csv").splitlines())

    def __enter__(self):
        if REMOTE:
            self._start_remote_gateway()
        else:
            self.gateway = self._start("gateway.txt", [
                BINARY, "-g", str(GCS_PORT), "-d", str(DRONE_PORT), "-q", self.qlog,
                *self.gateway_args])
            time.sleep(0.2)
        if self.before_drone:
            self.before_drone()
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
                if REMOTE and proc is self.gateway:
                    proc.stdin.write(b"\n")
                    proc.stdin.close()
                else:
                    proc.terminate()
            proc.wait(timeout=20)
        for f in self.files:
            f.close()
        for name, local in self.fetch.items():
            with open(local, "w") as f:
                f.write(self._remote_file(name))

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
