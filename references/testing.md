# Testing in Rust

Write tests that compile out of release builds, diagnose their own failures, and run fast by default.

## Test placement and gating

Unit tests live in a `#[cfg(test)] mod tests` block in the **same file** as the code under test, and every test is annotated `#[test]`. `#[cfg(test)]` compiles the test code only during `cargo test`, so release binaries stay free of test code and normal `cargo build` stays fast. `#[test]` tells the runner which functions to invoke.

Because `tests` is a child module, bring the parent's items into scope with `use super::*;` — this also gives unit tests access to **private** items, which is their main advantage over integration tests.

```rust
// Idiomatic
#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn internal() {
        assert_eq!(4, internal_adder(2, 2)); // private fn, reachable here
    }
}

// Avoid
#[test] // no #[cfg(test)] — compiles into release builds, pollutes namespace
fn internal() { assert_eq!(4, internal_adder(2, 2)); }
```

Gate test-only accessors with `#[cfg(test)]` instead of permanently raising visibility. Making a field `pub(crate)` just to inspect it in a test leaks the internal to every module in the crate and invites accidental coupling; a `#[cfg(test)]` method exists only in the test build, so the production API stays clean.

```rust
// Idiomatic
impl RawTable {
    #[cfg(test)]
    pub(crate) fn buckets(&self) -> &[Bucket] { &self.buckets }
}

// Avoid
impl RawTable {
    pub(crate) fn buckets(&self) -> &[Bucket] { &self.buckets } // visible to all crate code, forever
}
```

## Assertions

Prefer `assert_eq!` / `assert_ne!` over `assert!(a == b)`. On failure they print **both operands**, so the test diagnoses itself; `assert!(a == b)` only reports "assertion failed" with no values.

Custom types compared this way must derive `PartialEq` (for `==`/`!=`) and `Debug` (to print on failure), or the test will not compile.

```rust
// Idiomatic
#[derive(PartialEq, Debug)]
struct Point { x: i32, y: i32 }

assert_eq!(Point { x: 1, y: 2 }, result);

// Avoid
assert!(result == Point { x: 1, y: 2 }); // no values on failure, and Point won't even compile here without the derives
```

For plain `assert!`, add a format-string message that prints the offending value — the default output gives only a line number, which is rarely enough to find the cause.

```rust
// Idiomatic
assert!(
    result.contains("Carol"),
    "Greeting did not contain name, value was `{result}`"
);

// Avoid
assert!(result.contains("Carol")); // failure shows nothing about `result`
```

Use `debug_assert!` / `debug_assert_eq!` for invariant checks that are expensive or only meaningful during development — they compile away entirely in `--release`, so they cost nothing in production while still catching logic errors in tests and debug builds.

```rust
// Idiomatic
debug_assert_eq!(data.len(), declared_len as usize); // free in release

// Avoid
assert_eq!(data.len(), declared_len as usize); // runs on every release call too
```

## Panics and error returns

Use `#[should_panic(expected = "...")]` with a substring of the panic message. Bare `#[should_panic]` passes for *any* panic, including one from an unrelated bug; the `expected` substring pins the failure to the intended code path.

```rust
// Idiomatic
#[test]
#[should_panic(expected = "less than or equal to 100")]
fn greater_than_100() { Guess::new(200); }

// Avoid
#[test]
#[should_panic] // passes even if Guess::new panics for the wrong reason
fn greater_than_100() { Guess::new(200); }
```

Tests may return `Result<(), E>`, letting you use `?` to propagate errors instead of unwrapping. Note `#[should_panic]` cannot be combined with a `Result`-returning test — assert `value.is_err()` instead.

```rust
#[test]
fn it_works() -> Result<(), String> {
    if 2 + 2 == 4 { Ok(()) } else { Err(String::from("two plus two does not equal four")) }
}
```

## What only tests can catch

The compiler eliminates whole classes of bugs (use-after-free, data races in safe code, null derefs), but **no compiler catches logic errors** — wrong branch conditions, off-by-one math, a missing authorization check. In Rust these become your dominant bug class precisely because the memory bugs are gone, so spend test effort on business-rule correctness.

```rust
#[test]
fn withdraw_cannot_go_negative() {
    assert!(withdraw(balance, amount_exceeding_balance).is_err());
}
```

Write tests from the **external specification**, not from your own implementation. Deriving expected values by running your code and pasting the output back only re-encodes whatever bug it already has. For a binary format read the magic bytes from the file-format spec; for a protocol read the RFC.

```rust
// Idiomatic — bytes come from the .DS_Store format spec, not from the parser
let valid = [0x00,0x00,0x00,0x01,0x42,0x75,0x64,0x31,0x00,0x00,0x30,0x00];
assert!(module.is_ds_store_file(&valid));
assert!(!module.is_ds_store_file(b"testtesttest"));
```

## Async tests

Use `#[tokio::test]` to `await` directly inside a test function. It spins up a runtime for the test, so you avoid hand-rolling `Runtime::new().block_on(...)` in every case.

```rust
// Idiomatic
#[tokio::test]
async fn lists_directory() {
    let m = DirectoryListingDisclosure::new();
    assert!(m.is_directory_listing("<title>Index of foo</title>".into()).await.unwrap());
}

// Avoid
#[test]
fn lists_directory() {
    let rt = tokio::runtime::Runtime::new().unwrap();
    rt.block_on(async { /* boilerplate in every test */ });
}
```

## Concurrency testing

Drive **stress tests** that throw many threads at the same shared state for several seconds. Random scheduling explores interleavings that deterministic sequential tests never reach, shaking out races that only surface under contention.

```rust
// Idiomatic — contend on a tiny key set so threads actually collide
thread::scope(|s| {
    for _ in 0..N_WRITERS { s.spawn(|| map.insert(key(), val())); }
    for _ in 0..M_READERS { s.spawn(|| { let _ = map.get(&key()); }); }
});

// Avoid
map.insert(1, "a");
assert_eq!(map.get(&1), Some(&"a")); // never exercises concurrent access
```

Assert the invariant after joining workers and at critical transitions. Include shutdown and panic paths. Debug assertions can aid diagnosis. Keep checks required for memory safety active in every profile.

```rust
fn assert_unique(mut tickets: Vec<usize>, limit: usize) {
    tickets.sort_unstable();
    assert!(tickets.iter().all(|&id| id < limit));
    assert!(tickets.windows(2).all(|pair| pair[0] != pair[1]));
}
```

Use Loom for small instrumented models. Record bounds and operations invisible to the model. ThreadSanitizer can detect data races in executions on supported targets. Neither proves all schedules safe. See `references/atomic-protocols.md`.

```rust
#[test]
fn loom_counter() {
    loom::model(|| {
        let n = loom::sync::Arc::new(loom::sync::atomic::AtomicUsize::new(0));
        // ... spawn loom threads, assert invariants ...
    });
}
```

Use **Miri** on supported Rust paths to check executed operations such as raw reads, initialized ranges, alignment and aliasing. Include empty input, partial progress, teardown and panic paths where unwinding is enabled. A clean run cannot establish the safety of every possible caller, input or schedule.

Isolate native code behind a Rust stand-in with the same documented memory contract for interpreter tests. Separately compile and link the actual C implementation and caller on each supported target. Check layouts, symbols, callback behavior and error paths there. See the [unsafe and FFI exercises](../evals/unsafe-cases.md).

```sh
# From the skill package root with the nightly Miri component available
cargo +nightly miri test --manifest-path evals/unsafe-ffi/Cargo.toml
python3 scripts/test_unsafe_ffi.py --cpp
```

## Integration tests

Files directly under `tests/` are each compiled as a separate crate exercising only the **public API**. Shared helpers must live in a subdirectory module (`tests/common/mod.rs`), not `tests/common.rs` — the latter is treated as its own test target and produces an empty test section in the output.

```rust
// tests/common/mod.rs
pub fn setup() { /* ... */ }

// tests/integration_test.rs
mod common;

#[test]
fn it_adds_two() {
    common::setup();
    assert_eq!(4, adder::add_two(2));
}
```

## Running tests well

`cargo test` runs tests **in parallel** by default. Tests that share files, environment variables, or global state will race and fail non-deterministically. Make each test self-contained — e.g. give every temp file a unique name.

```rust
// Idiomatic
let path = format!("/tmp/test-{}", std::process::id());

// Avoid
let path = "test-output.txt"; // every test writes here — they race
```

Mark slow tests `#[ignore]` so the default run stays fast enough to invoke often; opt into them with `cargo test -- --ignored`.

```rust
#[test]
#[ignore]
fn expensive_test() { /* takes minutes */ }
```

## Tooling worth adopting

The default runner is fine; these earn their keep once a suite grows.

- `cargo nextest run` — one process per test, so a segfault or an `abort` names the culprit instead
  of killing the run; faster on large suites and it flags flaky retries.
- `cargo llvm-cov` — real coverage, including doc tests; use it to find untested error paths rather
  than to chase a percentage.
- `rstest` — parameterized cases and fixtures without a hand-rolled macro (`#[case(…)]`).
- `insta` — snapshot assertions for anything long (rendered output, parsed ASTs, error reports);
  `cargo insta review` turns "the diff is huge" into a two-key decision.
- `assert_cmd` + `predicates` — end-to-end CLI tests over the real binary: exit code, stdout, stderr.
- `trybuild` — compile-fail tests, the only way to test that a macro or a sealed trait rejects
  misuse with the message you intended.
- `cargo +nightly miri test` checks supported paths under the interpreter. Keep actual foreign calls in a separate native test job.
- `mockall` / `wiremock` — trait mocks and a real local HTTP server, preferable to threading a
  hand-written fake through every signature.

## Doc tests

Put runnable examples in `///` doc comments. `cargo test` compiles and runs them, so documentation cannot silently drift out of sync with the implementation. Prose-only examples are never checked.

```rust
/// Adds one to the number given.
///
/// ```
/// let answer = my_crate::add_one(5);
/// assert_eq!(6, answer);
/// ```
pub fn add_one(x: i32) -> i32 { x + 1 }
```

Use a `compile_fail` doctest to assert that a misuse is *rejected by the compiler*. Runtime tests cannot check type-system guarantees like `!Send`/`!Sync`; a `compile_fail` example documents the invariant in the public docs and fails CI if a future change accidentally makes the forbidden code compile.

```rust
/// ```compile_fail
/// fn is_send<T: Send>() {}
/// is_send::<MyNonSendType>(); // must NOT compile
/// ```
```

## Test layers

Use the layers as complementary — each catches a different class of regression:

- **Unit tests** (`src/` `#[cfg(test)] mod tests`) — internal logic, including private items.
- **Integration tests** (`tests/`) — the public API boundary.
- **Doc tests** (`///` examples) — keep documented samples accurate.
- **Examples** (`examples/`, run via `cargo test --examples`) — real-world usage.

In `examples/`, return `Result` from `main` and use `?` rather than `unwrap`. Users copy-paste examples, so they should model idiomatic error handling.

```rust
// Idiomatic
fn main() -> Result<(), Box<dyn std::error::Error>> {
    let data = read_file("input.txt")?;
    process(data)?;
    Ok(())
}

// Avoid
fn main() {
    let data = read_file("input.txt").unwrap(); // teaches panicking-by-default
    process(data).unwrap();
}
```

## TDD and lints

Write the failing test **before** the implementation (red-green-refactor). Defining the expected API and behavior up front yields high coverage by construction and surfaces design problems early.

Run Clippy in CI and keep it warning-free (`cargo clippy -- -D warnings`). It catches correctness bugs (failed swaps, a forgotten `&`, iterating only the first element) the compiler ignores. Silence individual opinionated lints with a targeted `#[allow(clippy::name)]` rather than disabling Clippy wholesale, which throws away all the high-value correctness signal.

```rust
// Idiomatic — suppress one noisy lint, keep the rest
#[allow(clippy::type_complexity)]
fn handlers() -> Rc<Vec<Box<(u32, u32, u32, u32)>>> { /* ... */ }

// Avoid: disabling Clippy in CI to silence one warning
```

Turn on `missing_docs` and `missing_debug_implementations` at **project inception**, not later. They are opt-in lints; enforcing them from line one makes each doc comment and `Debug` impl a cheap incremental habit, whereas retrofitting them across a large crate is a slog.

```rust
#![warn(missing_docs, missing_debug_implementations, rust_2018_idioms)]
```

## Fuzzing and property testing

When code processes untrusted, attacker-controlled input, add coverage-guided fuzzing (`cargo-fuzz` / libFuzzer) — even safe Rust can panic on unexpected input, enabling denial-of-service.

```rust
// fuzz/fuzz_targets/target1.rs
#![no_main]
use libfuzzer_sys::fuzz_target;

fuzz_target!(|data: &[u8]| {
    let _ = somecrate::parse(data);
});
```

For functions whose input is *structured*, derive `Arbitrary` so the fuzzer builds semantically valid instances (`Vec`s, `HashMap`s, multi-field structs) instead of feeding raw bytes that get rejected immediately. This reaches deep, type-specific code paths a `&[u8]` never would.

```rust
// Idiomatic
#[derive(Clone, Debug, arbitrary::Arbitrary)]
struct MyInput { data: Vec<u8>, n: usize }

fuzz_target!(|input: MyInput| { my_function(&input.data, input.n); });

// Avoid
fuzz_target!(|data: &[u8]| { my_function(data, data.len()); }); // misses field interactions
```

A crash-only fuzz target finds panics, aborts, and sanitizer-detected failures, but it cannot detect a
plausible wrong answer. Strengthen fuzz targets with assertions or differential checks when a useful
oracle exists. **Property testing** (`proptest`) is a convenient way to state those invariants and
shrink a failing structured input. Cross-check optimized code against a simple reference
implementation when possible; a non-crash property alone is too weak for functional correctness.

```rust
// Idiomatic — every disagreement is an actionable bug
proptest!(|(v: Vec<i32>)| {
    prop_assert_eq!(optimized_sort(v.clone()), naive_sort(v));
});

// Avoid: only asserting the function "doesn't panic"
```

## Benchmarking

First compare outputs, error behavior and resource lifetime against a reference implementation. Include construction, copying, destruction and I/O only when they belong to the question. Move fixture generation out of a pure computation benchmark. Keep genuine request setup in an end-to-end test.

Use `std::hint::black_box` on relevant inputs and results when needed. It is a best-effort compiler hint. Passing a raw pointer alone does not ensure the work that produced the pointed-to bytes survives optimization. Inspect surprising results and repeat under matched conditions. Keep allocator instrumentation out of the timing build.

Use the [memory exercise](../evals/memory-cases.md) for equivalent workloads and separate measurements. See [Performance](performance.md) for order balancing, normalized times, noise and interpretation.
