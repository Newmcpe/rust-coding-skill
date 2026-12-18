#!/usr/bin/env python3
"""Check exact borrow diagnostics and run the repaired examples, using only Python and rustc."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "evals" / "borrow-cases.md"
GUIDES = ("ownership-borrowing.md", "lifetime-design.md")
FENCE = re.compile(r"^```rust([^\n]*)\n(.*?)^```[ \t]*$", re.M | re.S)
CODES = (
    "E0382", "E0382", "E0499", "E0499", "E0502", "E0505", "E0506", "E0507",
    "E0509", "E0515", "E0597", "E0597", "E0716", "E0106", "E0521", "E0597",
    "E0499", "E0597",
)

GUIDE_TESTS = """
#[test]
fn process_slice_then_reuse() {
    let mut parts = [String::from("B"), String::from("a")];
    normalize(&mut parts);
    assert_eq!(parts[0], "a");
    assert_eq!(parts[1], "b");
}

#[test]
fn disjoint_indices() {
    for i in 0..=4 {
        for j in 0..=4 {
            let mut values = [0; 3];
            let mut expected = [0; 3];
            if i == j || i >= 3 || j >= 3 {
                assert!(two_mut(&mut values, i, j).is_none());
            } else {
                let (first, second) = two_mut(&mut values, i, j).unwrap();
                *first = 1;
                *second = 2;
                expected[i] = 1;
                expected[j] = 2;
            }
            assert_eq!(values, expected);
        }
    }
    assert!(two_mut::<i32>(&mut [], 0, 1).is_none());
}

#[test]
fn views_survive_cursor() {
    let text = String::from("é,,tail,");
    let (a, b);
    {
        let mut fields = Fields::new(&text);
        a = fields.next();
        b = fields.next();
        assert_eq!(fields.next(), Some("tail"));
        assert_eq!(fields.next(), Some(""));
        assert_eq!(fields.next(), None);
        assert_eq!(fields.next(), None);
    }
    assert_eq!((a, b), (Some("é"), Some("")));
    assert_eq!(Fields::new("").next(), Some(""));
}

#[test]
fn short_slot_long_data() {
    let first = String::from("a");
    let second = String::from("b");
    let mut slot = first.as_str();
    let old = retarget(&mut slot, &second);
    assert_eq!(slot, "b");
    slot = "third";
    assert_eq!((old, slot), ("a", "third"));
}

#[test]
fn callback_for_local_owner() {
    assert_eq!(measure(str::trim), 6);
}

#[test]
fn opaque_result_releases_input() {
    let mut bytes = vec![1, 2, 3];
    let indices = positions(&bytes);
    bytes.clear();
    assert_eq!(indices.collect::<Vec<_>>(), vec![0, 1, 2]);
}

struct Scratch(String);
impl Lending for Scratch {
    type Item<'a> = &'a str where Self: 'a;
    fn next_item(&mut self) -> Option<Self::Item<'_>> {
        self.0.push('!');
        Some(self.0.as_str())
    }
}

#[test]
fn lending_scopes_each_view() {
    let mut buffer = Scratch(String::from("a"));
    assert_eq!(buffer.next_item(), Some("a!"));
    assert_eq!(buffer.next_item(), Some("a!!"));
}
"""


def read_suite():
    doc = CASES.read_text(encoding="utf-8")
    headings = list(re.finditer(r"^## (L\d+) ", doc, re.M))
    if len(headings) != len(CODES) or doc.count("```") != 4 * len(CODES):
        raise ValueError("unexpected number of borrow cases or fences")
    failures, fixed = [], []
    for i, heading in enumerate(headings):
        name = f"L{i + 1:02d}"
        end = headings[i + 1].start() if i + 1 < len(headings) else len(doc)
        blocks = FENCE.findall(doc[heading.end():end])
        if heading[1] != name or [tag for tag, _ in blocks] != [",compile_fail," + CODES[i], ""]:
            raise ValueError(f"{name}: expected {CODES[i]} followed by the repaired program")
        bad, good = (code for _, code in blocks)
        if any(code.count("fn main()") != 1 for code in (bad, good)) or "assert" not in good:
            raise ValueError(f"{name}: need two programs and a runtime assertion")
        failures.append((name, CODES[i], bad))
        fixed.append(f"mod {name.lower()} {{\n{good}\n#[test] fn repaired() {{ main(); }}\n}}")
    guide_code = []
    for guide in GUIDES:
        content = (ROOT / "references" / guide).read_text(encoding="utf-8")
        blocks = FENCE.findall(content)
        if not blocks or any(tag for tag, _ in blocks) or content.count("```") != 2 * len(blocks):
            raise ValueError(f"unrecognized Rust examples in {guide}")
        guide_code.extend(code for _, code in blocks)
    for symbol in ("normalize", "two_mut", "Fields", "Lending", "retarget", "measure", "positions"):
        if not any(f"pub fn {symbol}" in code or f"pub struct {symbol}" in code
                   or f"pub trait {symbol}" in code for code in guide_code):
            raise ValueError(f"missing guide example: {symbol}")
    return failures, "\n".join(fixed + guide_code + [GUIDE_TESTS])


def matches_error(proc, code):
    """Reject silent failures, crashes, other error codes and unrelated compile errors."""
    if proc.returncode != 1:
        return False
    seen = set()
    for line in proc.stderr.splitlines():
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            return False
        if not isinstance(msg, dict) or msg.get("level") in {"failure", "ice", "error: internal compiler error"}:
            return False
        if msg.get("level") != "error":
            continue
        ident = (msg.get("code") or {}).get("code")
        if ident:
            seen.add(ident)
        elif not msg.get("message", "").startswith("aborting due to"):
            return False
    return seen == {code}


def run_suite(compiler, edition, failures, tests, path):
    args = [compiler, "--edition", edition]
    src = path / "repairs.rs"
    src.write_text(tests, encoding="utf-8")
    exe = path / "repairs.exe"
    subprocess.run(args + ["--test", str(src), "-o", str(exe)], check=True, timeout=90)
    subprocess.run([str(exe)], check=True, timeout=30)
    unexpected = []
    for name, code, program in failures:
        source = path / f"case_{name.lower()}.rs"
        source.write_text(program, encoding="utf-8")
        proc = subprocess.run(
            args + ["--error-format=json", "--emit=metadata", "--out-dir", str(path), str(source)],
            text=True, capture_output=True, timeout=30,
        )
        if not matches_error(proc, code):
            unexpected.append(name)
            print(f"{name}: expected {code}, exit {proc.returncode}\n{proc.stderr}", file=sys.stderr)
    if unexpected:
        raise ValueError("unexpected compiler outcomes: " + ", ".join(unexpected))
    print(f"Edition {edition}: all {len(failures)} expected diagnostics matched.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--edition", choices=["2021", "2024"], help="run a single edition")
    parser.add_argument("--check-structure", action="store_true", help="validate only the Markdown inputs")
    args = parser.parse_args()
    failures, tests = read_suite()
    print(f"{len(failures)} pairs, {len(set(CODES))} error codes, "
          f"{GUIDE_TESTS.count('#[test]')} additional guide tests.", flush=True)
    if args.check_structure:
        print("Structure only. No Rust code compiled or executed.")
        return 0
    compiler = shutil.which("rustc")
    if compiler is None:
        print("rustc 1.85+ is required. No Rust checks ran.", file=sys.stderr)
        return 2
    subprocess.run([compiler, "--version"], check=True, timeout=15)
    for edition in ([args.edition] if args.edition else ["2021", "2024"]):
        print(f"Testing Rust edition {edition}", flush=True)
        with tempfile.TemporaryDirectory() as tmp:
            run_suite(compiler, edition, failures, tests, Path(tmp))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        print(error, file=sys.stderr)
        sys.exit(1)
