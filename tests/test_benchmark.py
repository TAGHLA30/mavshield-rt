"""The benchmark tool itself: counts and statistics must be right."""
import csv
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from test_proxy import BINARY, ROOT, free_port

sys.path.insert(0, os.path.join(ROOT, "sim"))
import benchmark  # noqa: E402


class BenchmarkTest(unittest.TestCase):
    def test_statistics(self):
        s = benchmark.statistics([float(i) for i in range(1, 101)])
        self.assertEqual((s["min_us"], s["avg_us"], s["p95_us"], s["p99_us"], s["max_us"]),
                         (1.0, 50.5, 95.0, 99.0, 100.0))

    def test_short_run_counts_every_packet(self):
        with tempfile.TemporaryDirectory(dir=os.path.join(ROOT, "build", "tmp")) as out:
            subprocess.run(
                [sys.executable, os.path.join(ROOT, "sim", "benchmark.py"),
                 "--only", "normal", "--seconds", "2", "--out", out,
                 "--gcs-port", str(free_port()), "--drone-port", str(free_port())],
                check=True, stdout=subprocess.DEVNULL, timeout=60)
            with open(os.path.join(out, "benchmark.csv")) as f:
                row = next(csv.DictReader(f))
        self.assertEqual(row["critical_sent"], row["critical_received"])
        self.assertEqual(row["blocked"], "0")
        self.assertGreater(int(row["critical_sent"]), 100)

    def test_remote_gateway_is_started_and_stopped(self):
        # "sh -c" stands in for "ssh target": same command, same stdin and stdout
        with tempfile.TemporaryDirectory(dir=os.path.join(ROOT, "build", "tmp")) as out:
            shutil.copy(BINARY, out)
            shutil.copy(os.path.join(ROOT, "logs", "normal_flight.csv"), out)
            subprocess.run(
                [sys.executable, os.path.join(ROOT, "sim", "benchmark.py"),
                 "--only", "normal", "--seconds", "2", "--out", out,
                 "--host", "127.0.0.1", "--remote", "sh -c", "--remote-dir", out,
                 "--gcs-port", str(free_port()), "--drone-port", str(free_port())],
                check=True, stdout=subprocess.DEVNULL, timeout=60)
            with open(os.path.join(out, "benchmark.csv")) as f:
                row = next(csv.DictReader(f))
        self.assertEqual(row["critical_sent"], row["critical_received"])
        self.assertEqual(row["blocked"], "0")


if __name__ == "__main__":
    unittest.main()
