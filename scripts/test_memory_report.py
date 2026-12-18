#!/usr/bin/env python3
"""Exercise the report parser using synthetic data, without executing Rust."""

import itertools
from pathlib import Path
import runpy
import unittest

api = runpy.run_path(str(Path(__file__).with_name("test_memory.py")))
analyze = api["analyze"]
POLICIES = ("fresh", "keep", "capped")
# Logical output byte totals, single largest frame, final frame, repetitions.
EXPECTED = {
    "steady": (4224, 132, 132, 1024),
    "spike": (135168, 131076, 132, 32),
    "above": (131200, 4100, 4100, 32),
}


def sample():
    """Arbitrary durations for arithmetic tests only. No timing data is collected."""
    counters = [api["COUNT_COLUMNS"]]
    timing = [api["TIME_COLUMNS"]]
    for case, (total, largest, last, repeats) in EXPECTED.items():
        for policy, retained in zip(POLICIES, (0, largest, last if last <= 4096 else 0)):
            counters.append(f"{case},{policy},{total},{largest},{retained},2,0,2,{total},{total}")
        for group, order in enumerate(list(itertools.permutations(POLICIES)) * 2):
            for position, policy in enumerate(order):
                unit = {"fresh": 100, "keep": 50, "capped": 125}[policy]
                elapsed = repeats * (group + 1) * unit
                timing.append(f"{case},{policy},{group},{position},{repeats},{total},{elapsed}")
    return counters, timing


def read(counters, timing):
    return analyze("\n".join(counters), "\n".join(timing))


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.c, self.t = sample()

    def test_normalization_and_paired_changes(self):
        result = read(self.c, self.t)
        self.assertEqual(len(result["timings"]), 108)
        self.assertEqual(len(result["counter_observations"]), 9)
        self.assertEqual(len(result["summary"]), 9)
        self.assertEqual(result["notes"], [])
        for row in result["summary"]:
            policy = row["policy"]
            reference = {"fresh": 650.0, "keep": 325.0, "capped": 812.5}
            delta = {"fresh": 0.0, "keep": -50.0, "capped": 25.0}
            self.assertEqual(row["ns_per_batch_median"], reference[policy])
            self.assertEqual(row["paired_time_delta_pct_median"], delta[policy])
            self.assertLess(row["ns_per_batch_q1"], row["ns_per_batch_q3"])

    def test_paired_median_is_not_ratio_of_unpaired_medians(self):
        # Perturb the keep samples while leaving each fresh sample untouched.
        for i, line in enumerate(self.t):
            if line.startswith("steady,keep,"):
                fields = line.split(",")
                group = int(fields[2])
                fields[-1] = str((100 if group < 7 else 10_000) * 1024)
                self.t[i] = ",".join(fields)
        row = read(self.c, self.t)["summary"][1]
        self.assertEqual(row["ns_per_batch_median"], 100)
        self.assertAlmostEqual(row["paired_time_delta_pct_median"], -25)

    def test_incomplete_or_duplicate_data(self):
        for c, t in [(self.c[:-1], self.t), (self.c, self.t[:-1]),
                     (self.c[:-1] + [self.c[1]], self.t), (self.c, self.t[:-1] + [self.t[1]])]:
            with self.assertRaises(ValueError):
                read(c, t)

    def test_bad_timing_fields(self):
        for column, value in enumerate(["missing", "unknown", "12", "3", "0", "7", "0"]):
            fields = self.t[1].split(",")
            fields[column] = value
            with self.assertRaises(ValueError):
                read(self.c, [self.t[0], ",".join(fields), *self.t[2:]])
        for changed in [self.t[1] + ",1", "steady,fresh,0,0,1024,4224,-4", "bad"]:
            with self.assertRaises(ValueError):
                read(self.c, [self.t[0], changed, *self.t[2:]])

    def test_unbalanced_order(self):
        for i in [1, 2]:
            fields = self.t[i].split(",")
            fields[3] = str(2 - i)
            self.t[i] = ",".join(fields)
        with self.assertRaisesRegex(ValueError, "unbalanced"):
            read(self.c, self.t)

    def test_capacity_contradictions(self):
        for i, col, value in [(1, 3, 131), (1, 4, 1), (5, 4, 100), (6, 4, 5000), (9, 4, 20)]:
            fields = self.c[i].split(",")
            fields[col] = str(value)
            with self.assertRaises(ValueError):
                read([*self.c[:i], ",".join(fields), *self.c[i+1:]], self.t)

    def test_instrumentation_anomaly_is_flagged(self):
        self.c[1] = "steady,fresh,4224,132,0,0,0,0,0,0"
        self.c[2] = "steady,keep,4224,132,132,2,0,1,1000,500"
        result = read(self.c, self.t)
        self.assertEqual(len(result["notes"]), 2)


if __name__ == "__main__":
    unittest.main()
