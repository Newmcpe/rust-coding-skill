#!/usr/bin/env python3
"""Model two small schedules. With Rust, run the sharing tests and optional comparisons."""

from __future__ import annotations

import argparse
from collections import Counter
import csv
import io
import itertools
import os
import re
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile

SOURCE = Path(__file__).resolve().parents[1] / "evals" / "sharing.rs"
GROUPS = (("Locked", "Atomic", "Local"), ("Borrow", "Outer", "Fields"))
COLUMNS = "group,workers,round,position,mode,items,total,elapsed_ns"
ITEMS = 131_071


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def combined_source():
    """Include the exact two-way example from the shared-state guide."""
    guide = SOURCE.parents[1] / "references" / "shared-state.md"
    blocks = re.findall(r"^```rust\n(.*?)^```$", guide.read_text(encoding="utf-8"), re.M | re.S)
    require(len(blocks) == 1 and "pub fn count_zeroes(" in blocks[0], "guide snippet changed")
    tests = """
#[test]
fn uneven_inputs_and_zeroes() {
    for input in [&[][..], &[0][..], &[0, 4, 0, 5, 0][..], &[1, 2, 3][..]] {
        let serial = input.iter().filter(|&&byte| byte == 0).count();
        assert_eq!(count_zeroes(input).unwrap(), serial);
    }
}
"""
    return SOURCE.read_text(encoding="utf-8") + "\n#[cfg(test)]\nmod guide {\n" + blocks[0] + tests + "}\n"


def schedules():
    """Enumerate all orders preserving both actors' two-step program order."""
    for first in itertools.combinations(range(4), 2):
        yield tuple(0 if step in first else 1 for step in range(4))


def check_models():
    # Assume separate sequentially consistent operations. There are no
    # non-atomic races in these abstract executions. No probabilities implied.
    totals = Counter()
    pairs = Counter()
    for order in schedules():
        counter = 0
        observed = [None, None]
        record = [0, 0]
        read = []
        writes = 0
        for actor in order:
            # Each actor first reads a counter and later stores old + 1.
            if observed[actor] is None:
                observed[actor] = counter
            else:
                counter = observed[actor] + 1

            # Separately, a writer updates count then total. A reader
            # observes count then total using two separate accesses.
            if actor == 0:
                record[writes] = (1, 7)[writes]
                writes += 1
            else:
                read.append(record[len(read)])
        totals[counter] += 1
        pairs[tuple(read)] += 1

    require(totals == Counter({1: 4, 2: 2}), "counter schedule mismatch")
    require(pairs == Counter({(0, 0): 2, (1, 7): 2, (0, 7): 1, (1, 0): 1}),
            "record schedule mismatch")
    # With one indivisible operation per actor there are only two orders.
    for order in itertools.permutations((0, 1)):
        counter = 0
        record = (0, 0)
        seen = None
        for actor in order:
            counter += 1
            if actor == 0:
                record = (1, 7)
            else:
                seen = record
        require(counter == 2 and seen in {(0, 0), (1, 7)}, "transaction mismatch")
    print("Sequentially consistent models, six two-step schedules each:")
    print("  Separate counter loads/stores lose an increment in four schedules.")
    print("  Separate field accesses return a mixed record in two schedules.")
    print("  Both whole-operation orders preserve their invariants.")
    print("These are enumerated possibilities, not probabilities or Rust timings.", flush=True)


def expected_counts():
    data = bytearray((i * 73 + 19) % 256 for i in range(ITEMS))
    data[0] = 32
    limits = (32, 96, 160, 224)
    return sum(x < 128 for x in data), sum(x < limits[x % 4] for x in data)


def analyze(text, count):
    rows = csv.reader(io.StringIO(text))
    require(next(rows, []) == COLUMNS.split(","), "wrong CSV header")
    orders, times = {}, {}
    expected = expected_counts()
    for row in rows:
        require(len(row) == 8, "wrong CSV width")
        group, workers, turn, pos = map(int, row[:4])
        mode = row[4]
        items, total, ns = map(int, row[5:])
        require(group in (0, 1) and mode in GROUPS[group], "invalid comparison group")
        require(workers == count and items == ITEMS, "wrong workload")
        require(total == expected[group], "output differs from the independent reference")
        require(turn in range(6) and pos in range(3) and ns > 0, "invalid sample")
        require((group, turn, pos) not in orders and (group, turn, mode) not in times,
                "duplicate observation")
        orders[group, turn, pos] = mode
        times[group, turn, mode] = ns
    require(len(times) == 36, "incomplete run")
    summary = []
    for group, variants in enumerate(GROUPS):
        sequence = {tuple(orders[group, turn, i] for i in range(3)) for turn in range(6)}
        require(sequence == set(itertools.permutations(variants)), "unbalanced order")
        for mode in variants:
            samples = [times[group, turn, mode] / 1e6 for turn in range(6)]
            summary.append((group, mode, statistics.median(samples), min(samples), max(samples)))
    return summary


def worker_count(value):
    count = int(value)
    if not 1 <= count <= 32:
        raise argparse.ArgumentTypeError("choose 1 to 32 workers")
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--model-only", action="store_true", help="Python models only, no Rust")
    modes.add_argument("--measure", action="store_true", help="run optimized batch comparisons")
    parser.add_argument("--workers", type=worker_count, nargs="+", help="default: 1 4")
    parser.add_argument("--save", type=Path, help="save raw rows to a new CSV file")
    args = parser.parse_args()
    if (args.workers or args.save) and not args.measure:
        parser.error("--workers and --save require --measure")
    if args.save and args.save.exists():
        parser.error("output exists, choose another CSV path")
    workers = args.workers or [1, 4]
    if len(set(workers)) != len(workers):
        parser.error("worker counts must be distinct")
    check_models()
    if args.model_only:
        print("Model only. No Rust execution or performance measurements.")
        return

    compiler = shutil.which(os.environ.get("RUSTC", "rustc"))
    if compiler is None:
        raise FileNotFoundError("rustc 1.85+ is required. No Rust tests or measurements ran.")
    with tempfile.TemporaryDirectory(prefix="rust-sharing-") as directory:
        tmp = Path(directory)
        common = [str(Path(compiler).absolute()), "--edition=2024", "-Dwarnings",
                  "-Coverflow-checks=yes"]

        def run(*cmd, capture=False):
            return subprocess.run([str(x) for x in cmd], cwd=tmp, check=True, text=True,
                                  stdout=subprocess.PIPE if capture else None, timeout=180).stdout

        run(common[0], "-Vv")
        tests = tmp / "tests.exe"
        checked = tmp / "combined.rs"
        checked.write_text(combined_source(), encoding="utf-8")
        for level in ("0", "3"):
            run(*common, f"-Copt-level={level}", "--test", checked, "-o", tests)
            run(tests)
        bench = tmp / "sharing.exe"
        run(*common, "-Copt-level=3", SOURCE, "-o", bench)
        if not args.measure:
            print("Rust tests passed and the comparison program compiled. No timing run requested.")
            return
        collected = [COLUMNS]
        for count in workers:
            raw = run(bench, count, capture=True)
            result = analyze(raw, count)
            collected.extend(raw.splitlines()[1:])
            print(f"{count} workers, {ITEMS} items per batch, 6 observations per mode")
            for group, mode, median, low, high in result:
                label = ("counting", "ownership")[group]
                print(f"  {label:9} {mode:7} median {median:.3f} ms, range {low:.3f}..{high:.3f} ms")
        print("Compare modes within each group. Times include worker startup and joins.")
        if args.save:
            with args.save.open("x", encoding="utf-8", newline="") as out:
                out.write("\n".join(collected) + "\n")
            print(f"Saved {args.save}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"Verification incomplete: {error}", file=sys.stderr)
        sys.exit(2 if isinstance(error, FileNotFoundError) else 1)
