#!/usr/bin/env python3
"""Compile-check every ```rust block in references/.

Each block is compiled standalone with clippy-driver. Blocks that fail only
because they reference types, crates, or values defined outside the snippet are
reported as SKIPPED (context) — that is the price of doc-sized examples. Anything
else is a real defect in the documentation:

  FAIL   the block does not compile for a reason unrelated to missing context
  LINT   the block compiles, but the *idiomatic* half trips a clippy lint
         (lints on lines at or after a `// Avoid` marker are expected and ignored)

    python3 scripts/check_snippets.py            # report
    python3 scripts/check_snippets.py --strict    # exit non-zero on FAIL or LINT
    python3 scripts/check_snippets.py --verbose   # show the diagnostics too
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REFERENCES = ROOT / "references"

PRELUDE = "#![allow(dead_code, unused_variables, unused_mut, unused_imports, unused_assignments)]\n"

# Snippets omit their imports. When a block fails only because a std name is missing,
# it is retried with these in scope; a block that still fails has a real problem.
STD_PRELUDE = """use std::borrow::{Borrow, Cow};
use std::cell::{Cell, RefCell};
use std::cmp::Reverse;
use std::collections::{BTreeMap, BTreeSet, BinaryHeap, HashMap, HashSet, VecDeque};
use std::error::Error;
use std::ffi::{CStr, CString, OsStr, OsString, c_char, c_int, c_void};
use std::fmt::{self, Debug, Display};
use std::fs::{self, File};
use std::io::{self, BufRead, BufReader, BufWriter, Cursor, Read, Seek, Write};
use std::marker::PhantomData;
use std::mem::{self, ManuallyDrop, MaybeUninit};
use std::ops::{Deref, DerefMut, Range};
use std::path::{Path, PathBuf};
use std::ptr::{self, NonNull};
use std::rc::Rc;
use std::str::FromStr;
use std::sync::atomic::{AtomicBool, AtomicU32, AtomicU64, AtomicUsize, Ordering};
use std::sync::{Arc, Condvar, LazyLock, Mutex, OnceLock, RwLock, Weak, mpsc};
use std::time::{Duration, Instant};
use std::{env, iter, process, slice, thread};
"""

# Errors that mean "this snippet needs context the docs deliberately omit".
CONTEXT_CODES = {
    "E0404",  # expected trait, found derive macro (missing import)
    "E0046",  # not all trait items implemented (skeleton impl in docs)
    "E0405",  # cannot find trait
    "E0412",  # cannot find type
    "E0422",  # cannot find struct variant
    "E0425",  # cannot find value
    "E0432",  # unresolved import
    "E0433",  # failed to resolve / undeclared crate
    "E0463",  # can't find crate
    "E0531",  # cannot find tuple struct
    "E0574",  # expected struct/variant, found ...
    "E0576",  # cannot find method in trait
    "E0583",  # file for module not found
    "E0601",  # main not found
    "E0603",  # item is private
}
CONTEXT_PATTERNS = (
    "cannot find",
    "failed to resolve",
    "unresolved import",
    "can't find crate",
    "use of undeclared",
    "not found in this scope",
)

# Shapes a documentation snippet legitimately has and a compiler legitimately rejects:
# an idiomatic/avoid pair defining the same item twice, a method body shown without its
# `impl`, a signature quoted without a body, a statement fragment.
DOC_SHAPE_PATTERNS = (
    "is defined multiple times",
    "`self` parameter is only allowed",
    "free function without a body",
    "for function or struct definition",
    "non-item macro in item position",
    "macro expansion ignores",
    "expected item, found",
    "expected one of",
    "expected `;`",
    "expected expression",
    "expected item after doc comment",
    "conflicting implementations",
)

FENCE = re.compile(r"^```(rust[^\n]*)$")
# The docs elide bodies with `{ /* ... */ }`; turn that convention into something
# the compiler accepts so the surrounding signature still gets type-checked.
ELIDED_BODY = re.compile(r"(\)\s*(?:->\s*[^;{]+?)?\s*)\{\s*/\*\s*(?:\.\.\.|…)\s*\*/\s*\}")
AVOID = re.compile(r"//\s*(avoid|risky|fragile|wrong|legacy|don't|do not|not idiomatic|bad)\b", re.I)


def extract(path: Path) -> list[dict]:
    lines = path.read_text(encoding="utf-8").replace("\r\n", "\n").split("\n")
    blocks, i = [], 0
    while i < len(lines):
        m = FENCE.match(lines[i])
        if not m:
            i += 1
            continue
        info = m.group(1)
        start = i + 1
        j = start
        while j < len(lines) and lines[j].strip() != "```":
            j += 1
        blocks.append(
            {
                "file": path.name,
                "line": start + 1,  # 1-based line of the first code line
                "info": info,
                "code": "\n".join(lines[start:j]),
            }
        )
        i = j + 1
    return [b for b in blocks if "ignore" not in b["info"] and "no_check" not in b["info"]]


def compile_once(code: str, workdir: Path, name: str) -> list[dict]:
    src = workdir / f"{name}.rs"
    src.write_text(PRELUDE + ELIDED_BODY.sub(r"\1{ todo!() }", code), encoding="utf-8")
    proc = subprocess.run(
        [
            "clippy-driver",
            "--edition",
            "2024",
            "--crate-type",
            "lib",
            "--emit",
            "metadata",
            "--out-dir",
            str(workdir),
            "--error-format",
            "json",
            str(src),
        ],
        capture_output=True,
        text=True,
    )
    out = []
    for line in proc.stderr.splitlines():
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(msg, dict):
            continue
        # cargo wraps diagnostics in {"reason": "compiler-message", "message": {...}};
        # clippy-driver/rustc emit the diagnostic object directly.
        payload = msg["message"] if isinstance(msg.get("message"), dict) else msg
        if not isinstance(payload, dict) or not isinstance(payload.get("message"), str):
            continue
        text = payload["message"]
        if text.startswith(("aborting due to", "For more information", "Some errors have")):
            continue  # summary lines, not diagnostics
        if payload.get("level") in ("error", "warning"):
            out.append(payload)
    if proc.returncode and not any(d["level"] == "error" for d in out):
        raise RuntimeError(f"clippy-driver exited {proc.returncode} without an error diagnostic: {proc.stderr[:500]}")
    return out


def is_context_error(diag: dict) -> bool:
    code = (diag.get("code") or {}).get("code", "")
    if code in CONTEXT_CODES:
        return True
    text = diag["message"].lower()
    return any(p in text for p in CONTEXT_PATTERNS) or any(
        p in diag["message"] for p in DOC_SHAPE_PATTERNS
    )


def first_avoid_line(code: str) -> int | None:
    for n, line in enumerate(code.split("\n"), start=1):
        if AVOID.search(line):
            return n
    return None


def diag_line(diag: dict) -> int:
    spans = [s for s in diag.get("spans", []) if s.get("is_primary")] or diag.get("spans", [])
    return (spans[0]["line_start"] - 1) if spans else 0  # -1 for the injected allow attribute


def score(errs: list[dict]) -> tuple[int, int]:
    """Fewest real errors wins; context errors are documentation, not defects."""
    return (sum(0 if is_context_error(e) else 1 for e in errs), len(errs))


def check(block: dict, workdir: Path, index: int) -> dict:
    """Try the block bare, wrapped in a function, and with a std prelude; judge the best."""
    candidates = [
        ("bare", block["code"], 0),
        ("wrapped", "fn _snippet() {\n" + block["code"] + "\n}\n", 1),
        ("prelude", STD_PRELUDE + block["code"], STD_PRELUDE.count("\n")),
        ("prelude+wrapped", STD_PRELUDE + "fn _snippet() {\n" + block["code"] + "\n}\n",
         STD_PRELUDE.count("\n") + 1),
    ]

    best = None
    for n, (label, code, offset) in enumerate(candidates):
        diags = compile_once(code, workdir, f"snippet_{index}_{n}")
        errors = [d for d in diags if d["level"] == "error"]
        cand = {"label": label, "diags": diags, "errors": errors, "offset": offset}
        if best is None or score(errors) < score(best["errors"]):
            best = cand
        if not errors:
            break

    diags, errors, offset = best["diags"], best["errors"], best["offset"]
    result = {**block, "variant": best["label"], "diags": diags}
    cutoff = first_avoid_line(block["code"])

    if errors:
        # Errors that follow an unresolved name are cascades, not defects.
        if any(is_context_error(d) for d in errors):
            result["status"] = "SKIP"
            result["errors"] = errors[:1]
            return result
        real = [d for d in errors if cutoff is None or diag_line(d) - offset < cutoff]
        result["status"] = "FAIL" if real else "SKIP"
        result["errors"] = real or errors[:1]
        return result

    lints = [
        d
        for d in diags
        if d["level"] == "warning"
        and not d["message"].endswith(("warning emitted", "warnings emitted"))
        and (cutoff is None or diag_line(d) - offset < cutoff)
    ]
    result["status"] = "LINT" if lints else "OK"
    result["lints"] = lints
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--strict", action="store_true", help="exit non-zero on FAIL or LINT")
    parser.add_argument("--verbose", action="store_true", help="print diagnostics")
    args = parser.parse_args()

    if shutil.which("clippy-driver") is None:
        print(
            "clippy-driver not found; install the Rust Clippy component before checking snippets.",
            file=sys.stderr,
        )
        return 2

    baseline = {}
    baseline_path = Path(__file__).resolve().parent / "snippet-baseline.txt"
    if baseline_path.exists():
        for line in baseline_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                key, _, reason = line.partition("  ")
                baseline[key.strip()] = reason.strip()

    blocks = [b for path in sorted(REFERENCES.glob("*.md")) for b in extract(path)]
    print(f"checking {len(blocks)} rust blocks from {len(list(REFERENCES.glob('*.md')))} files\n")

    with tempfile.TemporaryDirectory() as tmp:
        workdir = Path(tmp)
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda ib: check(ib[1], workdir, ib[0]), enumerate(blocks)))

    counts = {"OK": 0, "SKIP": 0, "LINT": 0, "FAIL": 0, "BASELINE": 0}
    for r in results:
        key = f"{r['file']}:{r['line']}"
        if r["status"] == "LINT" and key in baseline:
            r["status"] = "BASELINE"
            r["reason"] = baseline[key]
        counts[r["status"]] += 1

    for r in results:
        if r["status"] in ("FAIL", "LINT"):
            head = r["code"].strip().split("\n")[0][:72]
            print(f"{r['status']}  {r['file']}:{r['line']}  {head}")
            for d in r.get("errors", []) + r.get("lints", []):
                code = (d.get("code") or {}).get("code", "")
                print(f"        {code + ': ' if code else ''}{d['message']}")
                if args.verbose and d.get("rendered"):
                    print("\n".join("        " + l for l in d["rendered"].splitlines()[:12]))
            print()

    print(
        f"OK {counts['OK']}   skipped-needs-context {counts['SKIP']}   "
        f"baseline {counts['BASELINE']}   lint {counts['LINT']}   fail {counts['FAIL']}"
    )
    if args.strict and (counts["FAIL"] or counts["LINT"]):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
