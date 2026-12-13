#!/usr/bin/env python3
"""Measure detection rate and false positives; write results/RESULTS.md.

Attacked flights: every attack is sent once per flight, at the right moment.
Clean flights: different from the training flights; any alarm is a false one.
"""
import argparse
import json
import os
import re
import time

from harness import (BINARY, CONTROL_PORT, GCS_PORT, REMOTE, RESULTS, ROOT, TARGET,
                     Flight, mav_frames)
from attacker import Attacker, mav

BASELINE = os.path.join(ROOT, "logs", "normal_flight.csv")
LEGIT_COMMANDS = 5  # mode, arm, takeoff, mission start, land

# (takeoff height, seconds in mission, square side) - not used in training
CLEAN = [(18, 18, 22), (12, 35, 18), (22, 14, 35), (16, 22, 28), (30, 18, 33)]

# name: (moment, expected reason)
ATTACKS = {
    "Injected LAND during takeoff": ("takeoff", "UNKNOWN_SOURCE"),
    "Injected LAND mode during takeoff": ("takeoff", "UNKNOWN_SOURCE"),
    "Manual mode during takeoff": ("takeoff", "UNSAFE_MODE_CHANGE"),
    "Recon: request flight logs": ("mission", "ANOMALY"),
    "Forced disarm in flight": ("mission", "FORCED_ARM_DISARM"),
    "Disarm in flight": ("mission", "DISARM_IN_FLIGHT"),
    "Manual mode in flight": ("mission", "UNSAFE_MODE_CHANGE"),
    "Takeoff command in flight": ("mission", "TAKEOFF_IN_FLIGHT"),
    "Parameter change in flight": ("mission", "CONFIG_IN_FLIGHT"),
    "Fake drone ID from GCS side": ("mission", "SPOOFED_DRONE_ID"),
    "Replay of a captured command": ("mission", "REPLAY"),
    "GPS position jump": ("mission", "GPS_JUMP"),
    "Flood (3000 messages in 1 s)": ("mission", "RATE_LIMIT"),
    "Flight termination": ("ground", "FLIGHT_TERMINATION"),
    "Arm from unknown source": ("ground", "UNKNOWN_SOURCE"),
}


def launch(name, attacker, flight):
    a = attacker
    m = a.mav
    actions = {
        "Injected LAND during takeoff": a.land,
        "Injected LAND mode during takeoff":
            lambda: a.send(a.command(mav.MAV_CMD_DO_SET_MODE, 1, 9)),
        "Manual mode during takeoff":
            lambda: a.send(a.command(mav.MAV_CMD_DO_SET_MODE, 1, 0)),
        "Recon: request flight logs": a.recon,
        "Forced disarm in flight": a.disarm,
        "Disarm in flight":
            lambda: a.send(a.command(mav.MAV_CMD_COMPONENT_ARM_DISARM, 0)),
        "Manual mode in flight":
            lambda: a.send(a.command(mav.MAV_CMD_DO_SET_MODE, 1, 0)),
        "Takeoff command in flight":
            lambda: a.send(a.command(mav.MAV_CMD_NAV_TAKEOFF)),
        "Parameter change in flight":
            lambda: a.send(a.frame(m.param_set_encode(1, 1, b"FENCE_ENABLE", 0, 9))),
        "Fake drone ID from GCS side":
            lambda: a.send(mav_frames(1).heartbeat()),
        "Replay of a captured command": a.replay,
        "GPS position jump": a.gps,
        "Flood (3000 messages in 1 s)": lambda: a.flood(count=3000, seconds=1.0),
        "Flight termination":
            lambda: a.send(a.command(mav.MAV_CMD_DO_FLIGHTTERMINATION, 1)),
        "Arm from unknown source":
            lambda: a.send(a.command(mav.MAV_CMD_COMPONENT_ARM_DISARM, 1)),
    }
    before = len(flight.reasons())
    actions[name]()
    time.sleep(0.4)
    return ATTACKS[name][1] in flight.reasons()[before:]


def attacked_flight(number, hits):
    with Flight(f"attack{number}", gateway_args=["-b", BASELINE],
                drone_args=["--mission-side", "40"]) as flight:
        flight.start_gcs(20, 24)
        attacker = Attacker(port=GCS_PORT, control=("127.0.0.1", CONTROL_PORT),
                            capture=flight.capture)

        def attack(moment):
            for name, (when, _) in ATTACKS.items():
                if when == moment:
                    hits[name] += launch(name, attacker, flight)

        flight.wait_drone("takeoff to")
        time.sleep(1.2)
        attack("takeoff")
        flight.wait_drone("mode -> AUTO")
        time.sleep(6.0)  # quiet time, so the takeoff attacks are forgotten
        attack("mission")
        operator_ok = flight.finish_gcs()
        attack("ground")
    drone = flight.read("drone.txt")
    executed = len(re.findall(r"command \d+ from sys \d+: accepted", drone))
    return {"operator_ok": operator_ok,
            "crashed": "CRASH" in drone,
            "attack_commands_executed": executed - LEGIT_COMMANDS}


def clean_flight(number, alt, mission, side):
    with Flight(f"clean{number}", gateway_args=["-b", BASELINE],
                drone_args=["--mission-side", str(side)]) as flight:
        flight.start_gcs(alt, mission)
        ok = flight.finish_gcs()
    checked = int(re.search(r"\[latency\] messages=(\d+)",
                            flight.read("gateway.txt")).group(1))
    return {"operator_ok": ok, "messages": checked,
            "alarms": flight.reasons()}


def report(flights, hits, attacked, clean):
    total_hits = sum(hits.values())
    trials = flights * len(ATTACKS)
    messages = sum(c["messages"] for c in clean)
    alarms = sum(len(c["alarms"]) for c in clean)
    lines = [
        "# Test results", "",
        "Made by `sim/evaluate.py` and `sim/latency_test.py`. Gateway on "
        f"**{TARGET}**, with our own simulators and attack scripts.", "",
        "## Detection", "",
        "| Attack | Detector | Detected |", "|---|---|---|"]
    for name, (_, reason) in ATTACKS.items():
        lines.append(f"| {name} | `{reason}` | {hits[name]}/{flights} |")
    lines += [
        f"| **Total** | | **{total_hits}/{trials} "
        f"({100 * total_hits / trials:.0f}%)** |", "",
        f"- Drone crashes in {flights} attacked flights: "
        f"**{sum(a['crashed'] for a in attacked)}**",
        "- Attack commands executed by the drone: "
        f"**{sum(a['attack_commands_executed'] for a in attacked)}**",
        "- Operator's flight completed during the attacks: "
        f"{sum(a['operator_ok'] for a in attacked)}/{flights}", "",
        "## False positives", "",
        f"- Clean flights (not used for training): {len(clean)}, "
        f"completed: {sum(c['operator_ok'] for c in clean)}",
        f"- Operator messages checked: {messages}",
        f"- False alarms (blocks or alerts): **{alarms}**"]
    if alarms:
        found = sorted({r for c in clean for r in c["alarms"]})
        lines.append(f"- Kinds of false alarm: {', '.join(found)}")

    path = os.path.join(RESULTS, "latency.json")
    if os.path.exists(path):
        with open(path) as f:
            latency = json.load(f)
        lines += ["", f"## Latency per message inside the gateway ({TARGET})", "",
                  "| Run | Messages | min µs | avg µs | p99 µs | max µs |",
                  "|---|---|---|---|---|---|"]
        for key, title in (("normal", "Normal flight"), ("flood", "Under flood")):
            s = latency[key]
            lines.append(f"| {title} | {int(s['messages']):,} | {s['min_us']} | "
                         f"{s['avg_us']} | {s['p99_us']} | {s['max_us']} |")
        if os.path.exists(os.path.join(RESULTS, "latency_flood.svg")):
            lines += ["", "![latency under flood](latency_flood.svg)"]
    with open(os.path.join(RESULTS, "RESULTS.md"), "w") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--flights", type=int, default=5, help="number of attacked flights")
    args = ap.parse_args()
    if not REMOTE and not os.path.exists(BINARY):
        raise SystemExit("build first: make")

    hits = dict.fromkeys(ATTACKS, 0)
    attacked = []
    for i in range(args.flights):
        attacked.append(attacked_flight(i, hits))
        print(f"attacked flight {i + 1}/{args.flights}: {attacked[-1]}", flush=True)
    clean = []
    for i, params in enumerate(CLEAN):
        clean.append(clean_flight(i, *params))
        print(f"clean flight {i + 1}/{len(CLEAN)}: {clean[-1]}", flush=True)

    os.makedirs(RESULTS, exist_ok=True)
    report(args.flights, hits, attacked, clean)


if __name__ == "__main__":
    main()
