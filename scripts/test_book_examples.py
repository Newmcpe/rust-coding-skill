"""Compile and run the actual guide snippets with Rust 2024, without Cargo dependencies."""
from pathlib import Path
import subprocess
import tempfile
import shutil
import re

ROOT = Path(__file__).resolve().parents[1]
TESTS = """
#[test]
fn spans() {
    let buf = b"abcdefgh";
    assert_eq!(records(buf, 4, 1), Some(&buf[4..]));
    assert_eq!(records(buf, 8, 0), Some(&buf[8..]));
    assert_eq!(records(buf, 9, 0), None);
    assert_eq!(records(&buf[..7], 4, 1), None);
    assert_eq!(records(buf, usize::MAX, 1), None);
    assert_eq!(records(buf, 0, u64::MAX), None);
    assert_eq!(records(buf, 0, (usize::MAX / 4) as u64 + 1), None);
}
#[test]
fn limits() {
    let n = AtomicUsize::new(0);
    assert_eq!(ticket(&n, 0), None);
    let end = AtomicUsize::new(usize::MAX - 1);
    assert_eq!(ticket(&end, usize::MAX), Some(usize::MAX - 1));
    assert_eq!(ticket(&end, usize::MAX), None);
    assert_eq!(end.load(Ordering::Relaxed), usize::MAX);
}
#[test]
fn concurrent_tickets() {
    let next = AtomicUsize::new(0);
    let mut ids = std::thread::scope(|s| {
        let workers: Vec<_> = (0..4).map(|_| s.spawn(|| {
            (0..64).filter_map(|_| ticket(&next, 97)).collect::<Vec<_>>()
        })).collect();
        workers.into_iter().flat_map(|w| w.join().unwrap()).collect::<Vec<_>>()
    });
    ids.sort_unstable();
    assert_eq!(ids, (0..97).collect::<Vec<_>>());
}
"""

def source():
    blocks = []
    for name in ("numeric-boundaries", "atomic-protocols"):
        guide = (ROOT / "references" / (name + ".md")).read_text(encoding="utf-8")
        block, = re.findall(r"^```rust\n(.*?)^```$", guide, re.M | re.S)
        blocks.append(block)
    return "\n".join(blocks) + TESTS

if __name__ == "__main__":
    code = source()
    if not shutil.which("rustc"):
        raise SystemExit("rustc required (edition 2024). No Rust tests ran.")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "book_tests.rs"
        path.write_text(code, encoding="utf-8")
        for checks in ("yes", "no"):
            exe = path.with_suffix(".exe")
            subprocess.run(["rustc", "--edition=2024", "--test", str(path),
                            "-C", "overflow-checks=" + checks, "-o", str(exe)], check=True)
            subprocess.run([str(exe)], check=True, timeout=30)
