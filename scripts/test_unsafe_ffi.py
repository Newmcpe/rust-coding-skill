#!/usr/bin/env python3
"""Exercise the sample ABI. Default: Rust-only tests, C checks, then linked tests."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

FIXTURE = Path(__file__).resolve().parents[1] / "evals" / "unsafe-ffi"
WARN = ["-Wall", "-Wextra", "-Werror", "-pedantic"]


def tool(name: str) -> str:
    location = shutil.which(name)
    if not location:
        raise FileNotFoundError(f"{name} is required for this mode")
    return str(Path(location).absolute())


def run(*args, cwd: Path):
    subprocess.run([str(x) for x in args], cwd=cwd, timeout=120, check=True)


def native_objects(tmp: Path, cc: str, cxx: str | None):
    print("C11 library and C caller", flush=True)
    run(cc, "--version", cwd=tmp)
    run(cc, "-dumpmachine", cwd=tmp)
    lib, reverse = tmp / "frame.o", tmp / "caller.o"
    cflags = [cc, "-std=c11", *WARN, "-O2"]
    run(*cflags, "-c", FIXTURE / "frame.c", "-o", lib, cwd=tmp)
    run(*cflags, "-DRCS_WITH_RUST", "-c", FIXTURE / "caller.c", "-o", reverse, cwd=tmp)
    run(*cflags, FIXTURE / "caller.c", lib, "-o", tmp / "c-check.exe", cwd=tmp)
    run(tmp / "c-check.exe", cwd=tmp)
    if cxx:
        print("C++17 caller against the same C object", flush=True)
        run(cxx, "--version", cwd=tmp)
        run(cxx, "-dumpmachine", cwd=tmp)
        run(cxx, "-x", "c++", "-std=c++17", *WARN, "-O2", "-c", FIXTURE / "caller.c",
            "-o", tmp / "cpp.o", cwd=tmp)
        run(cxx, tmp / "cpp.o", lib, "-o", tmp / "cpp-check.exe", cwd=tmp)
        run(tmp / "cpp-check.exe", cwd=tmp)
    return lib, reverse


def rust_tests(tmp: Path, rustc: str, filename: str, objects=()):
    output = tmp / (Path(filename).stem + "-check.exe")
    flags = [f"-Clink-arg={obj}" for obj in objects]
    run(rustc, "--edition=2024", "-Dwarnings", "--test", FIXTURE / filename,
        *flags, "-o", output, cwd=tmp)
    run(output, cwd=tmp)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--c-only", action="store_true", help="native calls only, without Rust")
    modes.add_argument("--rust-only", action="store_true", help="Rust tests with no native calls")
    parser.add_argument("--cpp", action="store_true", help="also link a C++ caller to the C library")
    args = parser.parse_args()
    if args.rust_only and args.cpp:
        parser.error("--cpp requires a native build")
    cc = None if args.rust_only else tool(os.getenv("CC", "cc"))
    cxx = tool(os.getenv("CXX", "c++")) if args.cpp else None
    rustc = None if args.c_only else tool(os.getenv("RUSTC", "rustc"))
    with tempfile.TemporaryDirectory(prefix="rust-skill-abi-") as directory:
        tmp = Path(directory)
        if rustc:
            print("Isolated Rust tests", flush=True)
            run(rustc, "--version", "--verbose", cwd=tmp)
            rust_tests(tmp, rustc, "lib.rs")
        if cc:
            objects = native_objects(tmp, cc, cxx)
            if rustc:
                print("Linked Rust and C tests in both directions", flush=True)
                rust_tests(tmp, rustc, "native.rs", objects)
    if args.c_only:
        print("C-only mode. No Rust code or Rust/C link was tested.")
    elif args.rust_only:
        print("Rust-only mode. No C call or native ABI was tested.")
    else:
        print("Rust and C checks passed for this host. Miri is a separate check.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, subprocess.SubprocessError) as error:
        print(f"Verification incomplete: {error}", file=sys.stderr)
        sys.exit(2 if isinstance(error, FileNotFoundError) else 1)
