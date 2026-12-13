#!/usr/bin/env python3
"""Measure latency twice: a normal flight, and a flight under flood attack.

Writes results/latency_normal.csv, results/latency_flood.csv and prints a
summary line for each.
"""
import json
import os
import time

from harness import CONTROL_PORT, GCS_PORT, ROOT, Flight
from attacker import Attacker

RESULTS = os.path.join(ROOT, "results")
BASELINE = os.path.join(ROOT, "logs", "normal_flight.csv")


def run(name, flood):
    csv_path = os.path.join(RESULTS, f"latency_{name}.csv")
    with Flight(f"lat_{name}", gateway_args=["-b", BASELINE, "-l", csv_path]) as flight:
        flight.start_gcs(20, 20)
        flight.wait_drone("mode -> AUTO")
        sent = 0
        if flood:
            attacker = Attacker(port=GCS_PORT, control=("127.0.0.1", CONTROL_PORT))
            for _ in range(5):
                attacker.flood(count=20000, seconds=2.0)
                sent += 20000
                time.sleep(0.5)
        operator_ok = flight.finish_gcs()
    line = next(l for l in flight.read("gateway.txt").splitlines()
                if l.startswith("[latency]"))
    stats = {k: float(v) for k, v in (p.split("=") for p in line.split()[1:])}
    stats.update(flood_sent=sent, operator_flight_ok=operator_ok)
    print(f"{name:6}: {line[10:]}  operator flight ok={operator_ok}")
    return stats


def main():
    os.makedirs(RESULTS, exist_ok=True)
    stats = {"normal": run("normal", False), "flood": run("flood", True)}
    with open(os.path.join(RESULTS, "latency.json"), "w") as f:
        json.dump(stats, f, indent=2)


if __name__ == "__main__":
    main()
