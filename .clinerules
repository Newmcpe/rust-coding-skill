# Idiomatic Rust

<!-- Generated from SKILL.md by scripts/gen_adapters.py — do not edit by hand. -->

When writing, refactoring, reviewing, or debugging Rust, follow this ruleset.

## Baseline

Read `edition` and `rust-version` from `Cargo.toml` (and any `rust-toolchain.toml`) before writing code.

## Triage

- **Write new code / add a feature** → The full loop below, starting at types
- **Decode lengths, narrow integers, handle floats or slice text** → Read `references/numeric-boundaries.md` and trace units, range and overflow policy
- **Review atomic ordering, CAS, fences or lock-free publication** → Read `references/atomic-protocols.md` and trace every success and failure path
- **Decide whether Rust needs a lock, choose Arc boundaries or review shared application state** → Read `references/shared-state.md` and identify writers, independent owners and when results must become visible
- **Debug a stalled queue, design a lock or check shutdown** → Read `references/locks-and-lifetimes.md` and list waiters, owners and close paths
- **Fix a move or borrow-checker error** → Read `references/ownership-borrowing.md` and trace the place, conflicting access and last use, including Drop
- **Design lifetimes for views, methods, iterators, closures or trait objects** → Read `references/lifetime-design.md` and identify which owner backs each result
- **Model a graph, tree with cross-links, scene, or dependency network** → Read `references/arena-graphs.md`; choose stable node identity and deletion semantics
- **Clean up clippy warnings** → Read each lint's rationale, then fix the code
- **Review code / "is this idiomatic?"** → Report findings against the non-negotiables; rewrite only what was asked
- **Design or publish an API** → `references/api-guidelines-checklist.md`, then `references/project-structure.md`
- **Reduce Rust memory use, allocation rate or retained capacity** → Read `references/memory-allocation.md` and trace owners, byte limits, simultaneous buffers and release points
- **Improve Rust runtime, build time, latency, throughput or binary size** → Read `references/performance.md` and define equivalent work, a representative baseline and a repeatable comparison
- **Write or review unsafe Rust, raw pointers, manual storage or unsafe traits** → Read `references/unsafe-ffi.md` and establish the invariant across construction, use, unwind and destruction
- **Import or export a C ABI, wrap a native handle or register a callback in Rust** → Read `references/ffi-contracts.md` and verify the declaration, ownership, last access and error paths against the target library
- **Build or review a network service** → Read `references/backend-services.md`; identify domain, transport, storage, and operational boundaries
- **Explain / teach Rust** → Answer the question; show idiomatic code as the example

## Procedure

1. **Model the data with the type system first.** → `references/data-modeling.md`
2. **Trace the owner, the borrowed place and the caller’s next use.** → `references/ownership-borrowing.md`
3. **Handle errors with `Result` and `?`, not panics.** → `references/error-handling.md`
4. **Prefer iterators and combinators over manual loops and indexing.** → `references/collections-iterators.md`
5. **Use traits, generics, and lifetimes deliberately.** → `references/traits-generics-lifetimes.md`
6. **Run `cargo fmt`, then `cargo clippy -- -D warnings`, and fix every finding.**
7. **Write tests.** → `references/testing.md`

## Non-negotiables

- Use moves, borrows, shared handles and independent copies according to the required lifetime and semantics.
- Preserve visibility, ordering and failure semantics when removing synchronization.
- Support performance claims with the workload, baseline, units and measured results.
- No `unwrap()` / `expect()` / `panic!` in library code on caller-reachable conditions; propagate with `?`.
- Propagate or handle each error, using `.ok()` only when every failure intentionally means absence and the resulting Option is used.
- Document caller and implementer obligations under `# Safety` and give local `// SAFETY:` evidence for unsafe operations, implementations, declarations and attributes.
- Make invalid states unrepresentable; do not validate at runtime what the type system can forbid at compile time.
- Code must pass `cargo clippy -- -D warnings` with no lint suppression except `#[expect(lint, reason = "...")]`.
- Tie returned views to their backing data and allow independent lifetime parameters when callers need them.
- Follow standard naming: `snake_case` items, `CamelCase` types, `SCREAMING_SNAKE_CASE` consts, `new`/`with_*`/`try_*` constructors.

## Relaxations

Tests, benches, examples, `main`, build scripts, and proc macros may `expect`; prototypes may skip custom errors when asked. Never relaxed: a `// SAFETY:` comment on every `unsafe`, no swallowed errors, no unverified success claims.

## Verification

For compatible features run `cargo fmt --all -- --check`, `cargo clippy --all-targets --all-features -- -D warnings`, `cargo test --all-features`. Otherwise test supported combinations separately. (Bundled: `scripts/check.sh` / `scripts/check.ps1`). No crate to run it in? Compile the snippet in a scratch crate and say which checks you could not run.

Full ruleset in `AGENTS.md`; per-topic detail on demand in `references/`.
