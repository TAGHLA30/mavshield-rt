#!/usr/bin/env python3
"""Summarise repeated benchmark runs.

Reads results/runs/<setup>_<number>/benchmark.csv and writes
results/COMPARISON.md with the median of the runs, and the range of p99.
"""
import csv
import glob
import os
import statistics

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SETUPS = [("qnx_prio", "QNX, priorities on (QEMU VM, not hardware)"),
          ("qnx_noprio", "QNX, -P 0: all threads equal (QEMU VM, not hardware)"),
          ("qnxload_prio", "QNX + 4 busy loops in the VM, priorities on"),
          ("qnxload_noprio", "QNX + 4 busy loops in the VM, -P 0"),
          ("qnxmsg", "QNX, -m: detectors in a separate process (QEMU VM)"),
          ("linux", "Linux (same PC, no VM)")]
TESTS = ("normal", "high_traffic", "attack_only", "attack_normal")


def load(setup):
    runs = {}
    for path in sorted(glob.glob(os.path.join(ROOT, "results", "runs", f"{setup}_*",
                                              "benchmark.csv"))):
        with open(path) as f:
            for row in csv.DictReader(f):
                runs.setdefault(row["test"], []).append(row)
    return runs


def main():
    lines = ["# Benchmark comparison", "",
             "Median of repeated 20 s runs of `sim/benchmark.py` (end-to-end latency of "
             "HEARTBEAT and GLOBAL_POSITION_INT). The QNX numbers include QEMU and its "
             "user-mode network, so they must **not** be used to say which system is faster.",
             "", "\"4 busy loops\" are four shell loops at the default priority inside the "
             "2-CPU VM: artificial load, to see what the thread priorities do. The other "
             "QNX rows were measured with the logger thread at priority 8, the loaded "
             "rows after it was raised to 10.",
             "", "| Test | Setup | Runs | avg µs | p95 µs | p99 µs (lowest–highest) | max µs "
             "(worst run) | Lost | Blocked |", "|---|---|---|---|---|---|---|---|---|"]
    data = {key: load(key) for key, _ in SETUPS}
    for test in TESTS:
        for key, title in SETUPS:
            rows = data[key].get(test)
            if not rows:
                continue
            blocked = int(statistics.median(int(r["blocked"]) for r in rows))
            lost = sum(int(r["critical_sent"]) - int(r["critical_received"]) for r in rows)
            if rows[0]["avg_us"]:
                value = lambda name: [float(r[name]) for r in rows]  # noqa: E731
                p99 = value("p99_us")
                cells = [f"{statistics.median(value('avg_us')):.0f}",
                         f"{statistics.median(value('p95_us')):.0f}",
                         f"{statistics.median(p99):.0f} ({min(p99):.0f}–{max(p99):.0f})",
                         f"{max(value('max_us')):.0f}", str(lost)]
            else:
                cells = ["–"] * 5
            lines.append(f"| {test} | {title} | {len(rows)} | " + " | ".join(cells) +
                         f" | {blocked} |")
    with open(os.path.join(ROOT, "results", "COMPARISON.md"), "w") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
