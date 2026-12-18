#!/usr/bin/env pwsh
# Idiomatic-Rust verification gate. Run from a crate or workspace root.
#
#   scripts/check.ps1              # the gate: fmt, clippy -D warnings, test
#   scripts/check.ps1 --fast       # edit loop: cargo check only
#   scripts/check.ps1 --extended   # gate + feature powerset, docs, miri, semver
#
# Stops at the first failing stage so the agent must fix, not skip.
param([string]$Mode = 'full')

$ErrorActionPreference = 'Stop'

function Stage($msg) { Write-Host "`n==> $msg" }
function Fail($msg) { Write-Error $msg; exit 1 }
function Run($cmd, $argline) {
    Invoke-Expression "$cmd $argline"
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
function HasCargoCmd($name) {
    cargo $name --help *> $null
    return $LASTEXITCODE -eq 0
}

if (-not (Get-Command cargo -ErrorAction SilentlyContinue)) {
    Fail 'cargo not found. Install Rust from https://rustup.rs before claiming any code is verified.'
}

if (-not (Test-Path 'Cargo.toml')) {
    Fail @'
No Cargo.toml here, so the gate cannot run.
Snippets still get compiled - scaffold a scratch crate and check them there:

    cargo new --lib $env:TEMP\scratch; cd $env:TEMP\scratch
    # paste the snippet into src/lib.rs, add any deps with 'cargo add'
    cargo clippy --all-targets -- -D warnings; cargo test

For a single file with no dependencies:  rustc --edition 2024 --crate-type lib snippet.rs
Report which checks you could not run rather than implying the code is verified.
'@
}

$normalized = $Mode.TrimStart('-')

if ($normalized -eq 'fast') {
    Stage 'cargo check --all-targets'
    Run 'cargo' 'check --all-targets'
    Write-Host "`nFast check passed. Run scripts/check.ps1 before claiming completion."
    exit 0
}

if ($normalized -notin @('full', 'extended')) { Fail 'usage: check.ps1 [--fast|--extended]' }

Stage 'cargo fmt --all -- --check'
Run 'cargo' 'fmt --all -- --check'

Stage 'cargo clippy --all-targets --all-features -- -D warnings'
Run 'cargo' 'clippy --all-targets --all-features -- -D warnings'

Stage 'cargo test --all-features'
Run 'cargo' 'test --all-features'

if ($normalized -eq 'extended') {
    if (HasCargoCmd 'hack') {
        Stage 'cargo hack --feature-powerset check'
        Run 'cargo' 'hack --feature-powerset check'
    } else {
        Write-Host "`n(skipped: cargo-hack not installed - cargo install cargo-hack)"
    }

    Stage 'cargo doc --no-deps (broken intra-doc links are errors)'
    $previousFlags = $env:RUSTDOCFLAGS
    try {
        $env:RUSTDOCFLAGS = '-D warnings'
        Run 'cargo' 'doc --no-deps --all-features'
    } finally { $env:RUSTDOCFLAGS = $previousFlags }

    if (Test-Path 'src') {
        $unsafeHits = Get-ChildItem -Path src -Recurse -Filter '*.rs' | Select-String -Pattern 'unsafe' -Quiet -ErrorAction SilentlyContinue
        if ($unsafeHits) {
            if (HasCargoCmd 'miri') {
                Stage 'cargo miri test (crate contains unsafe)'
                Run 'cargo' 'miri test'
            } else {
                Write-Host "`n(skipped: crate contains unsafe but miri is not installed - rustup +nightly component add miri)"
            }
        }
    }

    if (HasCargoCmd 'semver-checks') {
        Stage 'cargo semver-checks'
        Run 'cargo' 'semver-checks'
    } else {
        Write-Host "`n(skipped: cargo-semver-checks not installed - cargo install cargo-semver-checks)"
    }
}

Write-Host "`nAll executed checks passed. Review any skipped stages above."
