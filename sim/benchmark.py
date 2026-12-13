#!/usr/bin/env python3
"""Latency of legitimate critical messages through the gateway, in 4 tests.

This script is both the drone and the ground station. It notes the time when it
sends a HEARTBEAT or GLOBAL_POSITION_INT, and the time when the same bytes come
out on the other side. Attack traffic comes from a separate process.

  normal         critical messages only
  high_traffic   plus heavy, legitimate traffic on both links
  attack_only    a flood from a stranger, no legitimate traffic
  attack_normal  the flood and the critical messages together

Writes results/benchmark.csv, benchmark_samples.csv and BENCHMARK.md.
For a gateway on another machine (QNX in QEMU) give --host, and --remote with the
command that reaches it, for example "ssh -i key root@IP". The script then
starts and stops the gateway there for each test (see scripts/qnx_vm.sh).
Without --remote you start the gateway yourself, and packet counts stay empty.
"""
import argparse
import csv
import math
import multiprocessing
import os
import re
import select
import shlex
import signal
import socket
import subprocess
import time

os.environ["MAVLINK20"] = "1"
from pymavlink.dialects.v20 import ardupilotmega as mav  # noqa: E402

from attacker import Attacker  # noqa: E402
from harness import BINARY, ROOT, WORK  # noqa: E402

RESULTS = os.path.join(ROOT, "results")
BASELINE = os.path.join(ROOT, "logs", "normal_flight.csv")
TESTS = ("normal", "high_traffic", "attack_only", "attack_normal")
ATTACK_RATE = 10000       # messages per second
HIGH_DRONE_RATE = 2000    # ATTITUDE per second, drone to ground
HIGH_GCS_RATE = 50        # TIMESYNC per second, ground to drone
CRITICAL = ("HEARTBEAT drone->GCS", "GLOBAL_POSITION_INT drone->GCS",
            "HEARTBEAT GCS->drone")


def attack(host, port, seconds, sent):
    attacker = Attacker(host, port)
    count = int(ATTACK_RATE * seconds)
    attacker.flood(count=count, seconds=seconds)
    sent.value = count


class Endpoints:
    """The drone socket and the ground station socket, in one event loop."""

    def __init__(self, host, gcs_port, drone_port):
        self.drone = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.gcs = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        for s in (self.drone, self.gcs):
            s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 22)
            s.setblocking(False)
        self.to = {self.drone: (host, drone_port), self.gcs: (host, gcs_port)}
        self.drone_mav = mav.MAVLink(None, srcSystem=1, srcComponent=1)
        self.gcs_mav = mav.MAVLink(None, srcSystem=255, srcComponent=190)
        self.waiting = {}   # frame bytes -> (kind, send time)
        self.samples = []   # (kind, latency in us)
        self.sent = self.critical_sent = self.counter = 0

    def send(self, sock, encoder, msg, kind=None):
        frame = msg.pack(encoder)
        encoder.seq = (encoder.seq + 1) % 256
        if kind:
            self.waiting[frame] = (kind, time.perf_counter_ns())
            self.critical_sent += 1
        sock.sendto(frame, self.to[sock])
        self.sent += 1

    def heartbeat(self, side, record):
        self.counter += 1  # makes every frame different from all others
        if side == "drone":
            m = self.drone_mav.heartbeat_encode(2, 3, 0, self.counter, 3)
            self.send(self.drone, self.drone_mav, m, CRITICAL[0] if record else None)
        else:
            m = self.gcs_mav.heartbeat_encode(6, 8, 0, self.counter, 0)
            self.send(self.gcs, self.gcs_mav, m, CRITICAL[2] if record else None)

    def position(self):
        self.counter += 1
        m = self.drone_mav.global_position_int_encode(
            self.counter, 367538000, 30588000, 0, 0, 0, 0, 0, 0)
        self.send(self.drone, self.drone_mav, m, CRITICAL[1])

    def attitude(self):
        m = self.drone_mav.attitude_encode(self.counter, 0, 0, 0, 0, 0, 0)
        self.send(self.drone, self.drone_mav, m)

    def timesync(self):
        self.send(self.gcs, self.gcs_mav, self.gcs_mav.timesync_encode(0, self.counter))

    def receive(self, timeout):
        for sock in select.select([self.drone, self.gcs], [], [], timeout)[0]:
            while True:
                try:
                    data = sock.recv(2048)
                except BlockingIOError:
                    break
                now = time.perf_counter_ns()
                entry = self.waiting.pop(data, None)
                if entry:
                    self.samples.append((entry[0], (now - entry[1]) / 1000.0))

    def run(self, seconds, schedule):
        """schedule: list of (messages per second, function)."""
        start = time.perf_counter()
        jobs = [[start, 1.0 / rate, send] for rate, send in schedule]
        while (now := time.perf_counter()) < start + seconds:
            for job in jobs:
                while job[0] <= now:
                    job[2]()
                    job[0] += job[1]
            due = min((j[0] for j in jobs), default=start + seconds)
            self.receive(max(0.0, min(due - time.perf_counter(), 0.05)))
        end = time.perf_counter() + 1.0  # collect what is still on the way
        while time.perf_counter() < end:
            self.receive(0.05)


def gateway_counts(output):
    counts = dict(re.findall(r"\[proxy\] (GCS|DRONE): forwarded=(\d+)", output))
    blocked = re.search(r"\[quarantine\] blocked=(\d+)", output)
    bad = sum(int(x) for x in re.findall(r"bad=(\d+) dropped=", output))
    dropped = sum(int(x) for x in re.findall(r"bad=\d+ dropped=(\d+)", output))
    return {"forwarded": int(counts["GCS"]) + int(counts["DRONE"]),
            "blocked": int(blocked.group(1)), "bad_or_dropped": bad + dropped}


def start_remote(name, args, out):
    """Run the gateway on the target; a line on stdin stops it with SIGINT."""
    script = (f"cd {shlex.quote(args.remote_dir)} && {{ ./mavshield -g {args.gcs_port} "
              f"-d {args.drone_port} -b normal_flight.csv -q bench_{name}.csv "
              f"-s bench_events.log {args.gateway_args} & p=$!; read x; kill -INT $p; wait $p; }}")
    gateway = subprocess.Popen([*shlex.split(args.remote), script],
                               stdin=subprocess.PIPE, stdout=out, stderr=subprocess.STDOUT)
    end = time.monotonic() + 15
    while "listening" not in open(out.name).read():
        if gateway.poll() is not None or time.monotonic() > end:
            gateway.kill()
            raise SystemExit(f"remote gateway did not start, see {out.name}")
        time.sleep(0.1)
    return gateway


def run_test(name, args):
    gateway, log = None, os.path.join(WORK, f"bench_{name}.txt")
    if args.remote:
        out = open(log, "w")
        gateway = start_remote(name, args, out)
    elif not args.host:
        out = open(log, "w")
        gateway = subprocess.Popen(
            [BINARY, "-g", str(args.gcs_port), "-d", str(args.drone_port),
             "-b", BASELINE, "-q", os.path.join(WORK, f"bench_{name}.csv"),
             "-s", os.path.join(WORK, "bench_events.log"), *shlex.split(args.gateway_args)],
            stdout=out, stderr=subprocess.STDOUT)
        time.sleep(0.3)
    host = args.host or "127.0.0.1"
    ends = Endpoints(host, args.gcs_port, args.drone_port)

    # Handshake: the gateway learns who the real drone and ground station are.
    for _ in range(3):
        ends.heartbeat("drone", False)
        ends.heartbeat("gcs", False)
        ends.receive(0.1)

    legit = [(10, lambda: ends.heartbeat("drone", True)),
             (10, lambda: ends.heartbeat("gcs", True)),
             (50, ends.position)]
    if name == "high_traffic":
        legit += [(HIGH_DRONE_RATE, ends.attitude), (HIGH_GCS_RATE, ends.timesync)]
    if name == "attack_only":
        legit = []

    attack_sent = multiprocessing.Value("i", 0)
    flood = None
    if name.startswith("attack"):
        flood = multiprocessing.Process(
            target=attack, args=(host, args.gcs_port, args.seconds, attack_sent))
        flood.start()
    ends.run(args.seconds, legit)
    if flood:
        flood.join()

    row = {"test": name, "sent": ends.sent + attack_sent.value,
           "attack_sent": attack_sent.value, "critical_sent": ends.critical_sent,
           "critical_received": len(ends.samples),
           "forwarded": "", "blocked": "", "bad_or_dropped": "", "not_read": ""}
    if gateway:
        if args.remote:
            gateway.stdin.write(b"\n")
            gateway.stdin.close()
        else:
            gateway.send_signal(signal.SIGINT)
        gateway.wait(timeout=20)
        out.close()
        with open(log) as f:
            row.update(gateway_counts(f.read()))
        # sent to the gateway, but lost before it could read them
        row["not_read"] = (row["sent"] - row["forwarded"] - row["blocked"]
                           - row["bad_or_dropped"])
    return row, ends.samples


def percentile(ordered, p):
    """Nearest-rank percentile of a sorted list."""
    return ordered[max(0, math.ceil(p / 100 * len(ordered)) - 1)]


def statistics(values):
    if not values:
        return dict.fromkeys(("min_us", "avg_us", "p95_us", "p99_us", "max_us"), "")
    v = sorted(values)
    result = {"min_us": v[0], "avg_us": sum(v) / len(v), "p95_us": percentile(v, 95),
              "p99_us": percentile(v, 99), "max_us": v[-1]}
    return {k: round(x, 1) for k, x in result.items()}


def markdown(rows, details, seconds, where):
    head = "| Test | Critical sent | Lost | min µs | avg µs | p95 µs | p99 µs | max µs | Forwarded | Blocked | Not read |"
    lines = ["# Latency benchmark", "",
             f"Made by `sim/benchmark.py`; gateway on **{where}**; {seconds} s per test.",
             "Latency is end to end (send to receive) for HEARTBEAT and "
             "GLOBAL_POSITION_INT, so it includes the network stack and the "
             "Python measuring program, not only the gateway.", "",
             head, "|" + "---|" * 11]
    for r in rows:
        stat = [r[k] if r[k] != "" else "–" for k in
                ("min_us", "avg_us", "p95_us", "p99_us", "max_us")]
        lost = r["critical_sent"] - r["critical_received"] if r["critical_sent"] else "–"
        lines.append("| " + " | ".join(str(x) for x in [
            r["test"], r["critical_sent"], lost, *stat,
            r["forwarded"], r["blocked"], r["not_read"]]) + " |")
    lines += ["", f"Attack rate: {ATTACK_RATE} messages/s. High traffic: "
              f"{HIGH_DRONE_RATE} telemetry messages/s from the drone and "
              f"{HIGH_GCS_RATE}/s from the ground station. \"Not read\" = packets "
              "lost in the operating system before the gateway read them.",
              "`attack_only` has no legitimate traffic, so it has no latency.",
              "A quiet system can show higher latency than a busy one, probably "
              "because a sleeping CPU must wake up first (not verified).", "",
              "## Per message type", "",
              "| Test | Message | Count | min µs | avg µs | p95 µs | p99 µs | max µs |",
              "|---|---|---|---|---|---|---|---|"]
    for name, kind, count, s in details:
        lines.append(f"| {name} | {kind} | {count} | {s['min_us']} | {s['avg_us']} | "
                     f"{s['p95_us']} | {s['p99_us']} | {s['max_us']} |")
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seconds", type=int, default=20, help="length of each test")
    ap.add_argument("--host", help="gateway running elsewhere (for example the QNX VM)")
    ap.add_argument("--remote", help='command that reaches the target, e.g. "ssh root@IP"')
    ap.add_argument("--remote-dir", default="/tmp/mavshield",
                    help="folder on the target with mavshield and normal_flight.csv")
    ap.add_argument("--gateway-args", default="", help='extra gateway options, e.g. "-P 0"')
    ap.add_argument("--label", help="name of the gateway machine in the report")
    ap.add_argument("--gcs-port", type=int, help="default 24550, or 14550 with --host")
    ap.add_argument("--drone-port", type=int, help="default 24560, or 14560 with --host")
    ap.add_argument("--only", choices=TESTS, help="run one test")
    ap.add_argument("--out", default=RESULTS, help="folder for the result files")
    args = ap.parse_args()
    if args.remote and not args.host:
        ap.error("--remote needs --host (the target's address)")
    if (args.host or args.remote) and args.out == RESULTS:
        args.out = os.path.join(RESULTS, "remote")  # keep the Linux results
    args.gcs_port = args.gcs_port or (14550 if args.host else 24550)
    args.drone_port = args.drone_port or (14560 if args.host else 24560)
    os.makedirs(WORK, exist_ok=True)
    os.makedirs(args.out, exist_ok=True)

    rows, details, all_samples = [], [], []
    for name in [args.only] if args.only else TESTS:
        row, samples = run_test(name, args)
        row.update(statistics([us for _, us in samples]))
        rows.append(row)
        for kind in CRITICAL:
            values = [us for k, us in samples if k == kind]
            if values:
                details.append((name, kind, len(values), statistics(values)))
        all_samples += [(name, kind, round(us, 1)) for kind, us in samples]
        print(row, flush=True)

    with open(os.path.join(args.out, "benchmark.csv"), "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    with open(os.path.join(args.out, "benchmark_samples.csv"), "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["test", "message", "latency_us"])
        writer.writerows(all_samples)
    with open(os.path.join(args.out, "BENCHMARK.md"), "w") as f:
        f.write(markdown(rows, details, args.seconds,
                         args.label or args.host or "Linux (same computer)"))


if __name__ == "__main__":
    main()
