#!/usr/bin/env bash
# Idiomatic-Rust verification gate. Run from a crate or workspace root.
#
#   scripts/check.sh              # the gate: fmt, clippy -D warnings, test
#   scripts/check.sh --fast       # edit loop: cargo check only
#   scripts/check.sh --extended   # gate + feature powerset, docs, miri, semver
#
# Exits non-zero at the first failing stage so the agent must fix, not skip.
set -euo pipefail

MODE="${1:-full}"

die() { printf '\n%s\n' "$*" >&2; exit 1; }
stage() { printf '\n==> %s\n' "$*"; }
have() { command -v "$1" >/dev/null 2>&1; }
has_cargo_cmd() { cargo "$1" --help >/dev/null 2>&1; }

have cargo || die "cargo not found. Install Rust from https://rustup.rs before claiming any code is verified."

if [ ! -f Cargo.toml ]; then
  die "No Cargo.toml here, so the gate cannot run.
Snippets still get compiled — scaffold a scratch crate and check them there:

    cargo new --lib /tmp/scratch && cd /tmp/scratch
    # paste the snippet into src/lib.rs, add any deps with 'cargo add'
    cargo clippy --all-targets -- -D warnings && cargo test

For a single file with no dependencies:  rustc --edition 2024 --crate-type lib snippet.rs
Report which checks you could not run rather than implying the code is verified."
fi

case "$MODE" in
  --fast|fast)
    stage "cargo check --all-targets"
    cargo check --all-targets
    printf '\nFast check passed. Run scripts/check.sh before claiming completion.\n'
    exit 0
    ;;
  --extended|extended|--full|full)
    ;;
  *)
    die "usage: check.sh [--fast|--extended]"
    ;;
esac

stage "cargo fmt --all -- --check"
cargo fmt --all -- --check

stage "cargo clippy --all-targets --all-features -- -D warnings"
cargo clippy --all-targets --all-features -- -D warnings

stage "cargo test --all-features"
cargo test --all-features

if [ "$MODE" = "--extended" ] || [ "$MODE" = "extended" ]; then
  if has_cargo_cmd hack; then
    stage "cargo hack --feature-powerset check"
    cargo hack --feature-powerset check
  else
    printf '\n(skipped: cargo-hack not installed — cargo install cargo-hack)\n'
  fi

  stage "cargo doc --no-deps (broken intra-doc links are errors)"
  RUSTDOCFLAGS="-D warnings" cargo doc --no-deps --all-features

  if grep -rqs --include='*.rs' 'unsafe' src 2>/dev/null; then
    if has_cargo_cmd miri; then
      stage "cargo miri test (crate contains unsafe)"
      cargo miri test
    else
      printf '\n(skipped: crate contains unsafe but miri is not installed — rustup +nightly component add miri)\n'
    fi
  fi

  if has_cargo_cmd semver-checks; then
    stage "cargo semver-checks"
    cargo semver-checks
  else
    printf '\n(skipped: cargo-semver-checks not installed — cargo install cargo-semver-checks)\n'
  fi
fi

printf '\nAll executed checks passed. Review any skipped stages above.\n'
