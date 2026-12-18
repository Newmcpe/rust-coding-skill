#!/usr/bin/env python3
"""Check the memory exercise. Optional measurements use separate release binaries."""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import io
import itertools
import json
import os
from pathlib import Path
import platform
import re
import shutil
import statistics
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "evals" / "memory"
SIZES = {
    "steady": [64] * 32,
    "spike": [64] * 16 + [65536] + [64] * 15,
    "above": [2048] * 32,
}
POLICIES = ("fresh", "keep", "capped")
LIMIT = 4096
ROUNDS = 12
COUNT_COLUMNS = "case,policy,bytes,max_capacity,retained,alloc,realloc,free,requested,released"
TIME_COLUMNS = "case,policy,round,position,repeats,bytes_per_batch,elapsed_ns"
RELEASE = ["-Copt-level=3", "-Ccodegen-units=1", "-Coverflow-checks=yes"]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sizes(case):
    return [4 + 2 * words for words in SIZES[case]]


def visitor_source():
    text = (ROOT / "references" / "text-and-io.md").read_text(encoding="utf-8")
    blocks = [b for b in re.findall(r"^```rust\n(.*?)^```$", text, re.M | re.S)
              if "pub fn visit_lines(" in b]
    require(len(blocks) == 1, "expected exactly one line visitor")
    checks = (EXAMPLE / "line_checks.rs").read_text(encoding="utf-8")
    require(checks.count("#[test]") == 4, "expected four line visitor tests")
    return blocks[0] + "\n" + checks


def check_structure():
    src = (EXAMPLE / "work.rs").read_text(encoding="utf-8")
    tests = re.findall(r"#\[test\]\s*fn\s+(\w+)\(", src)
    require(len(tests) == len(set(tests)) == 12, "expected 12 distinct encoder tests")
    for marker in ["KEEP_BYTES: usize = 4096;", "MAX_BYTES: usize = 131_076;",
                   "FRAMES: usize = 32;", "i == 16 => 65_536", "Self::Above => 2048"]:
        require(marker in src, f"update workload specification for {marker}")
    counts = (EXAMPLE / "counts.rs").read_text(encoding="utf-8")
    timing = (EXAMPLE / "time.rs").read_text(encoding="utf-8")
    manifest = (EXAMPLE / "Cargo.toml").read_text(encoding="utf-8")
    require("CountingSystem" in counts and "CountingSystem" not in timing + src
            and "static ALLOCATOR: System = System;" in timing,
            "counter instrumentation must stay separate")
    require(COUNT_COLUMNS in counts and TIME_COLUMNS in timing, "CSV schema changed")
    for name in ("work.rs", "time.rs", "counts.rs"):
        require(f'path = "{name}"' in manifest, f"missing manifest path {name}")
    visitor_source()
    print("12 encoder and 4 line visitor tests defined. Logical sizes from the specification:")
    for case in SIZES:
        frames = sizes(case)
        print(f"  {case:6}  {len(frames)} frames, {sum(frames)} bytes, largest frame {max(frames)}")
    print("These sizes are arithmetic, not allocation counts or timings.", flush=True)


def parse(text, columns):
    reader = csv.reader(io.StringIO(text))
    header = columns.split(",")
    require(next(reader, []) == header, "unexpected measurement header")
    rows = []
    for line, values in enumerate(reader, 2):
        require(len(values) == len(header), f"wrong column count on line {line}")
        require(values[0] in SIZES and values[1] in POLICIES, f"unknown workload on line {line}")
        require(all(re.fullmatch(r"[0-9]+", x) for x in values[2:]), f"bad number on line {line}")
        row = dict(zip(header, values[:2] + [int(x) for x in values[2:]]))
        unit = "bytes_per_batch" if columns == TIME_COLUMNS else "bytes"
        require(row[unit] == sum(sizes(row["case"])), f"workload mismatch on line {line}")
        rows.append(row)
    return rows


def analyze(counts_text, timing_text):
    counts = parse(counts_text, COUNT_COLUMNS)
    times = parse(timing_text, TIME_COLUMNS)
    keys = list(itertools.product(SIZES, POLICIES))
    by_key = {(r["case"], r["policy"]): r for r in counts}
    require(len(counts) == len(keys) and set(by_key) == set(keys),
            "missing or duplicate capacity observation")
    notes = []
    for (case, policy), row in by_key.items():
        peak, kept = row["max_capacity"], row["retained"]
        require(peak >= max(sizes(case)) and kept <= peak, "impossible observed capacity")
        if policy == "fresh" or (policy == "capped" and sizes(case)[-1] > LIMIT):
            require(kept == 0, "expected empty owner after reset")
        if policy == "keep":
            require(kept == peak, "unbounded reuse lost capacity")
        if policy == "capped":
            require(kept <= LIMIT, "retention cap exceeded")
        if row["requested"] != row["released"] or row["alloc"] != row["free"]:
            notes.append(f"{case}/{policy}: window totals differ. Check other traffic and lifetimes.")
        if row["alloc"] + row["realloc"] == 0:
            notes.append(f"{case}/{policy}: no allocation observed. Check optimization and attribution.")

    require(len(times) == len(keys) * ROUNDS, "incomplete timing series")
    duration, order = {}, {}
    for row in times:
        case, policy = row["case"], row["policy"]
        group, pos = row["round"], row["position"]
        key = (case, policy, group)
        require(0 <= group < ROUNDS and pos < 3, "bad round or position")
        require(key not in duration and (case, group, pos) not in order, "duplicate timing row")
        require(row["elapsed_ns"] > 0, "zero elapsed time, repeat more work per sample")
        require(row["repeats"] == (1024 if case == "steady" else 32), "unexpected repeats")
        duration[key] = row["elapsed_ns"] / row["repeats"]
        order[case, group, pos] = policy

    for case in SIZES:
        orders = [tuple(order[case, i, j] for j in range(3)) for i in range(ROUNDS)]
        require(all(orders.count(p) == 2 for p in itertools.permutations(POLICIES)),
                "unbalanced execution order")

    summary = []
    for case, policy in keys:
        samples = [duration[case, policy, i] for i in range(ROUNDS)]
        paired = [100.0 * (x / duration[case, "fresh", i] - 1.0) for i, x in enumerate(samples)]
        q1, _, q3 = statistics.quantiles(samples, n=4, method="inclusive")
        summary.append({
            "case": case, "policy": policy, "samples": ROUNDS,
            "ns_per_batch_median": statistics.median(samples),
            "ns_per_batch_q1": q1, "ns_per_batch_q3": q3,
            "paired_time_delta_pct_median": statistics.median(paired),
        })
    return {"counter_observations": counts, "timings": times, "summary": summary, "notes": notes}


def run(args, cwd, capture=False):
    return subprocess.run([str(x) for x in args], cwd=cwd, timeout=180, check=True,
                          text=True, stdout=subprocess.PIPE if capture else None).stdout


def execute(measure):
    rustc = shutil.which(os.environ.get("RUSTC", "rustc"))
    if not rustc:
        raise FileNotFoundError("rustc 1.85+ is required. No Rust tests or measurements ran.")
    rustc = str(Path(rustc).absolute())
    with tempfile.TemporaryDirectory(prefix="rust-skill-memory-") as directory:
        tmp = Path(directory)
        version = run([rustc, "--version", "--verbose"], tmp, True)
        print(version, end="", flush=True)
        base = [rustc, "--edition=2024", "-Dwarnings"]
        visitor = tmp / "visitor.rs"
        visitor.write_text(visitor_source(), encoding="utf-8")
        for mode, flags in [("debug", ["-Copt-level=0", "-Coverflow-checks=yes"]), ("opt", RELEASE)]:
            for source in [EXAMPLE / "work.rs", visitor]:
                out = tmp / f"tests-{source.stem}-{mode}.exe"
                run([*base, *flags, "--test", source, "-o", out], tmp)
                run([out], tmp)
        library = tmp / "libmemory_work.rlib"
        run([*base, *RELEASE, "--crate-name=memory_work", "--crate-type=rlib",
             EXAMPLE / "work.rs", "-o", library], tmp)
        for name in ("counts", "time"):
            run([*base, *RELEASE, "--extern", f"memory_work={library}",
                 EXAMPLE / f"{name}.rs", "-o", tmp / f"{name}.exe"], tmp)
        if not measure:
            print("Tests passed and both binaries compiled. No performance measurements requested.")
            return None
        stats = run([tmp / "counts.exe"], tmp, True)
        timings = run([tmp / "time.exe"], tmp, True)
        result = analyze(stats, timings)
        result["environment"] = {
            "rustc": version, "flags": [*base[1:], *RELEASE], "platform": platform.platform(),
            "architecture": platform.machine(), "logical_cpus": os.cpu_count(),
            "finished_utc": datetime.now(timezone.utc).isoformat(),
            "allocator": "System forwarding adapter for counts, direct System for time",
            "timing_unit": "nanoseconds per batch of 32 frames",
        }
        return result


def display(result):
    print("One count window per pair. All sizes in bytes. Maximum refers to one Vec capacity.")
    print("case/policy       alloc realloc free requested released max_capacity retained")
    for row in result["counter_observations"]:
        label = f"{row['case']}/{row['policy']}"
        print(f"{label:16} {row['alloc']:6} {row['realloc']:7} {row['free']:4}"
              f" {row['requested']:9} {row['released']:8} {row['max_capacity']:12} {row['retained']:8}")
    print("Timing per 32-frame batch. Negative paired time change means less time than fresh.")
    for row in result["summary"]:
        label = f"{row['case']}/{row['policy']}"
        print(f"{label:16} median {row['ns_per_batch_median']:10.1f} ns, "
              f"Q1..Q3 {row['ns_per_batch_q1']:.1f}..{row['ns_per_batch_q3']:.1f} ns, "
              f"paired {row['paired_time_delta_pct_median']:+.1f}%")
    for note in result["notes"]:
        print(f"Note: {note}")
    print("Descriptive samples only. No timing threshold or significance test was applied.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check-structure", action="store_true", help="Python checks only, no Rust")
    mode.add_argument("--measure", action="store_true", help="also run both observation programs")
    parser.add_argument("--save", type=Path, help="new JSON report including raw rows, requires --measure")
    args = parser.parse_args()
    if args.save and not args.measure:
        parser.error("--save requires --measure")
    if args.save and args.save.exists():
        parser.error("report already exists, choose another filename")
    check_structure()
    if args.check_structure:
        print("Structure only. No Rust code compiled or executed.")
        return
    result = execute(args.measure)
    if result is not None:
        display(result)
        if args.save:
            with args.save.open("x", encoding="utf-8") as file:
                json.dump(result, file, indent=2, allow_nan=False)
                file.write("\n")
            print(f"Saved {args.save}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"Verification incomplete: {error}", file=sys.stderr)
        sys.exit(2 if isinstance(error, FileNotFoundError) else 1)
