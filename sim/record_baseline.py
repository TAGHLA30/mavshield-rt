#!/usr/bin/env python3
"""Fly several normal flights and save the log that the baseline learns from."""
import os

from harness import ROOT, Flight

# (takeoff height, seconds in mission, square side) - different on purpose
FLIGHTS = [(20, 20, 30), (10, 12, 15), (15, 30, 40), (25, 16, 20), (12, 24, 25)]


def main():
    out_path = os.path.join(ROOT, "logs", "normal_flight.csv")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    rows = []
    for i, (alt, mission, side) in enumerate(FLIGHTS):
        log = os.path.join(ROOT, "build", "work", f"train{i}.csv")
        with Flight(f"train{i}",
                    drone_args=["--log", log, "--mission-side", str(side)]) as flight:
            flight.start_gcs(alt, mission)
            if not flight.finish_gcs():
                raise SystemExit(flight.read("gcs.txt"))
        with open(log) as f:
            header, *body = f.readlines()
        rows.extend(body)
        print(f"flight {i + 1}/{len(FLIGHTS)} recorded: {len(body)} messages")
    with open(out_path, "w") as f:
        f.write(header)
        f.writelines(rows)
    print(f"saved {out_path}")


if __name__ == "__main__":
    main()
