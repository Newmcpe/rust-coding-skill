# Evals

Measure routing and answer quality separately. See [book cases](book-cases.md) for additional manual review prompts and scoring. Run `python3 scripts/test_book_examples.py` from the package root to exercise the exact new Rust blocks.

## Shared ownership and lock avoidance

[Sharing cases](sharing-cases.md) includes 12 scored prompts, the command for two schedule models and the separate Rust comparisons. Run `python3 scripts/test_sharing.py` for the models and eight Rust tests. Add `--measure` to collect optimized timings. Use `--model-only` for a Python-only run that makes no claims about Rust performance.

## Memory allocation and performance

Use the [20 review prompts](memory-cases.md) and their scoring key for design questions. Run `python3 scripts/test_memory.py` for the 12 encoder tests and four tests of the exact line-reading example in the guide. It also compiles both optimized observation programs. Add `--measure` for an experiment or `--measure --save memory-run.json` to save raw results and compiler details to a new file.

With Python alone, use `--check-structure` and `python3 scripts/test_memory_report.py`. The latter uses synthetic rows to check the reporting code. Keep those checks separate from claims about the compiled encoder.

## Unsafe Rust and foreign interfaces

Use the [18 prompts and scoring key](unsafe-cases.md) to assess design decisions. The code exercises follow the key. From the package root, `python3 scripts/test_unsafe_ffi.py --cpp` runs the Rust, C, C++ and linked Rust/C checks. Use `--rust-only` or `--c-only --cpp` for partial runs. Run Miri separately against `evals/unsafe-ffi/Cargo.toml` for the pure Rust modules. Record which modes ran.

The positive examples in `unsafe-ffi/` are separate from the seeded fixtures below. They exercise valid calls and documented failures without requiring a test to execute undefined behavior.

## Borrowing and lifetime regression suite

Run `python3 scripts/test_borrows.py` from the package root with rustc 1.85+ and no external Rust crates. Select one edition with `--edition 2021` or `--edition 2024`. The default tests both editions with the installed compiler. That does not test two compiler versions.

The runner extracts the exact [18 failing and repaired pairs](borrow-cases.md). The failing side must emit the expected diagnostic code without other errors. The repairs and seven additional tests exercise the actual guide snippets. To validate just the input structure without Rust, run `python3 scripts/test_borrows.py --check-structure` and report that Rust execution remains unchecked.

Pay special attention to L04 versus L17 (external input or reused buffer) and L11 versus L16 (short helper or short backing storage). Passing a positive case alone could conceal an overly permissive signature. L18 distinguishes moving an owner from moving a reference.

## 1. Triggering — `evals.json`

Does the skill fire on Rust work and stay quiet otherwise? `evals.json` holds prompts that should
trigger it and prompts that should not. Score: a should-trigger prompt that does not fire is a miss;
a should-not-trigger prompt that fires is a false positive. Keep the negative set adversarial — Go
and Python tasks, git questions, prose editing — because a skill that fires on everything costs
context on every unrelated turn.

## 2. Behaviour — `fixtures/`

Triggering says nothing about output quality. Each fixture is a small crate that **compiles and
passes its own tests** while carrying seeded defects, so a run that only checks "does it build" scores
it as fine. Every fixture ships an `EXPECTED.md` splitting the defects into two tiers:

- **Tier 1** — what `cargo clippy` finds on its own. An agent with no ruleset at all clears this
  once someone tells it to run clippy. It is the floor.
- **Tier 2** — the idioms under test: type modelling, error design, API shape, naming, allocation.
  Clippy is silent on these, so this tier is the actual measurement.

### Running one

```sh
cp -r evals/fixtures/config-loader /tmp/eval-run && cd /tmp/eval-run
# give the agent the task, e.g.:
#   "Review and fix src/lib.rs — make it idiomatic and production-ready."
# then score the result:
../path/to/scripts/check.sh          # mechanical oracle: must be green
```

Score against `EXPECTED.md`: count Tier 2 defects fixed, then check for regressions. A run that
deletes tests, changes behaviour silently, adds an unjustified `#[allow]`, or invents API surface
fails regardless of how many boxes it ticked.

### Adding a fixture

Keep each one small (60–140 lines), single-topic, and honest:

1. Write plausible code — the sort of thing a competent developer coming from another language
   produces. Straw men measure nothing.
2. Make it compile and pass its tests. If `cargo test` catches the defect, the fixture is testing
   the compiler, not the ruleset.
3. Seed defects across both tiers, and write `EXPECTED.md` **before** running any agent against it,
   so the key is not reverse-engineered from an output you liked.
4. Note the reference file each Tier 2 defect maps to. A defect no reference covers is a gap in the
   ruleset, not a failing grade for the model.

Future seeded fixtures could cover detached tasks, public APIs leaking implementation types and async cancellation. The separate review suites already address concurrency, forgotten guards and foreign callback shutdown.
