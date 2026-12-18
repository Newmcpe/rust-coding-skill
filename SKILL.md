---
name: rust-coding-skill
description: Use when writing, explaining, reviewing, debugging or refactoring Rust code, including snippets, .rs files and Cargo projects. Covers ownership, borrowing, lifetimes, unsafe Rust, raw pointers, memory initialization, FFI and C or C++ bindings, callbacks, Arc and shared application state, avoiding unnecessary locks and contention, synchronization, memory allocation and retention, buffer reuse, layout, performance profiling, benchmarking, numeric conversions, API design, diagnostics, Clippy and tests. Follow the project edition and minimum Rust version, model invariants with types, and verify changes with the available Rust and native tools.
---

# Idiomatic Rust

## When to use

Use for any task that produces or changes Rust: new code, refactors, reviews, bug fixes, or generating snippets. If a `.rs` file, `Cargo.toml`, or Rust idiom is in scope, this skill governs how you work. Default to it; do not wait to be asked.

## Task triage

Most Rust requests are not greenfield. Find the row that matches before starting — it decides how much of the loop below applies and which reference to open first.

| The request | Do this first | Watch for |
| --- | --- | --- |
| Write new code / add a feature | The full loop below, starting at types | Skipping straight to logic and retrofitting types later |
| Decode lengths, narrow integers, handle floats or slice text | Read `references/numeric-boundaries.md` and trace units, range and overflow policy | A wrapped endpoint that looks in bounds |
| Review atomic ordering, CAS, fences or lock-free publication | Read `references/atomic-protocols.md` and trace every success and failure path | Visibility without a lifetime guarantee |
| Decide whether Rust needs a lock, choose Arc boundaries or review shared application state | Read `references/shared-state.md` and identify writers, independent owners and when results must become visible | Cloning every field per request or protecting independent work with one global lock |
| Debug a stalled queue, design a lock or check shutdown | Read `references/locks-and-lifetimes.md` and list waiters, owners and close paths | A sleeping worker left behind at shutdown |
| Fix a move or borrow-checker error | Read `references/ownership-borrowing.md` and trace the place, conflicting access and last use, including Drop | A moved mutable reference, a live guard or a partial move |
| Design lifetimes for views, methods, iterators, closures or trait objects | Read `references/lifetime-design.md` and identify which owner backs each result | Tying the receiver or a short helper argument to the entire input lifetime |
| Model a graph, tree with cross-links, scene, or dependency network | Read `references/arena-graphs.md`; choose stable node identity and deletion semantics | Encoding topology as nested `Rc<RefCell<Node>>` cycles |
| Clean up clippy warnings | Read each lint's rationale, then fix the code | Blanket `#[allow]`, or "fixes" that change behaviour |
| Review code / "is this idiomatic?" | Report findings against the non-negotiables; rewrite only what was asked | Silent rewrites, and style opinions dressed as rules |
| Design or publish an API | `references/api-guidelines-checklist.md`, then `references/project-structure.md` | Breaking changes that look additive (new field, new variant, lost auto-trait) |
| Reduce Rust memory use, allocation rate or retained capacity | Read `references/memory-allocation.md` and trace owners, byte limits, simultaneous buffers and release points | Counting capacity as live data or missing a large buffer held by a tiny view |
| Improve Rust runtime, build time, latency, throughput or binary size | Read `references/performance.md` and define equivalent work, a representative baseline and a repeatable comparison | Optimizing a different workload or mistaking noise for a gain |
| Write or review unsafe Rust, raw pointers, manual storage or unsafe traits | Read `references/unsafe-ffi.md` and establish the invariant across construction, use, unwind and destruction | A safe operation that can break the invariant |
| Import or export a C ABI, wrap a native handle or register a callback in Rust | Read `references/ffi-contracts.md` and verify the declaration, ownership, last access and error paths against the target library | Assuming a return from cancellation means every caller has finished |
| Build or review a network service | Read `references/backend-services.md`; identify domain, transport, storage, and operational boundaries | Coupling business rules to a web framework or database client |
| Explain / teach Rust | Answer the question; show idiomatic code as the example | Turning an explanation into an unrequested refactor |

## Edition and toolchain baseline

Read `edition` and `rust-version` from `Cargo.toml` (and any `rust-toolchain.toml`) before writing code. They decide which idioms are in bounds; guessing produces either code that does not compile or code that reads like 2018.

- **Default to edition 2024** (Rust 1.85+) for new crates, and use modern spellings allowed by the MSRV: `let … else` (1.65) for early exits, `matches!` for pattern predicates, let-chains (`if let Some(x) = a && x > 3`, 1.88 + edition 2024), `OnceLock` (1.70) / `LazyLock` (1.80) instead of external lazy initialization when their APIs suffice, `async fn` in traits (1.75), precise `impl Trait` capture lists, and `async ||` closures (1.85).
- **Honour a declared MSRV.** If `rust-version` pins an older compiler, stay inside it and say which idiom you had to avoid. If no MSRV is declared, note that and suggest adding one.
- Edition 2024 also changes behaviour — `unsafe_op_in_unsafe_fn`, `unsafe` attributes, `static mut` references denied by default, `impl Trait` lifetime capture, `if let` temporary scope. See `references/project-structure.md`.

## Core operating procedure

Follow this loop in order every time you write Rust. Each step prevents a class of defect the next step cannot fix.

1. **Model the data with the type system first.** Before writing logic, design the types. Use enums for "one of" and structs for "all of". Make invalid states unrepresentable — if a value can never legally be two things at once, do not store two fields; use an enum. Wrap primitives in newtypes (`struct UserId(u64)`) when they carry meaning, so the compiler rejects mixing them. Derive `Debug`, and `Clone`/`PartialEq`/`Eq`/`Hash`/`Default` where they make sense. See `references/data-modeling.md`.
2. **Trace the owner, the borrowed place and the caller’s next use.** Borrow for temporary access, take ownership for transfer, and return a view when the caller provides its storage. Preserve aliasing, mutation and cleanup behavior. Distinguish sharing a handle from taking an independent snapshot. See `references/ownership-borrowing.md`.
3. **Handle errors with `Result` and `?`, not panics.** Library code returns `Result<T, E>` / `Option<T>` for caller-reachable failures. Choose a concrete error when callers need recovery or stable variants, and an error report at application boundaries where contextual diagnosis is the goal. Let `?` propagate with intentional conversions. Reserve panics for bugs, and prefer `expect("invariant: ...")` over `unwrap()` when you must. See `references/error-handling.md`.
4. **Prefer iterators and combinators over manual loops and indexing.** Express transformations as lazy adapter chains (`iter().filter().map().collect()`); use `collect::<Result<_, _>>()` to short-circuit fallible work; use the `entry` API for map updates. Index into slices only when the algorithm truly needs positions. See `references/collections-iterators.md`.
5. **Use traits, generics, and lifetimes deliberately.** Bound generics with the traits they need. Choose static or dynamic dispatch from API flexibility, runtime variation, performance, compile-time, and code-size needs; neither is an automatic default. Implement `From`/`TryFrom` for conversions; lean on elision and add explicit lifetimes only when required. See `references/traits-generics-lifetimes.md`.
6. **Run `cargo fmt`, then `cargo clippy -- -D warnings`, and fix every finding.** Suppress a lint only with `#[expect(lint, reason = "...")]` on the narrowest item, never a bare `#[allow]`. Clippy's suggestions are idiom guidance — apply them, do not silence them.
7. **Write tests.** Add `#[cfg(test)]` unit tests for logic and edge cases, integration tests for public behavior, and doc tests for examples. Cover the error paths, not just the happy path. See `references/testing.md`.

For borrow failures, identify the operation that creates or moves the reference, the conflicting access and any later use. Test the caller's next operation. For lifetime changes, check whether a result can outlive an unrelated input and whether it is still bounded by its real owner. Use `references/lifetime-design.md` for signatures.

For shared state, start with who writes each value and when another task needs the result. Try borrowing, moving ownership, disjoint slices or worker-local results before adding a shared write. Count Arc clones at actual job boundaries. Keep a coherent update when fields must agree. See `references/shared-state.md`.

For concurrency reviews, report the invariant, a concrete interleaving or synchronization argument, and a test that would expose a regression. Separate memory safety, logical correctness and progress. For conversion reviews, show the first invalid input and its outcome.

For unsafe Rust, identify the caller's obligations, the evidence at each use and what remains live on every exit. For FFI, separate ABI compatibility from input validity, resource transfer and callback shutdown. Preserve unresolved assumptions explicitly. Test the pure Rust logic and the native interface separately.

For memory questions, separate logical length, reserved capacity, allocator activity and resident memory. State what survives a burst or failure. For performance changes, verify equivalent output and error behavior, compare matched workloads and report sample spread. When measurement is unavailable give a testable hypothesis and the missing check.

## Non-negotiables

- Use moves, borrows, shared handles and independent copies according to the required lifetime and semantics. Account for retained backing storage as well as clone cost.
- Preserve visibility, ordering and failure semantics when removing synchronization. Justify any shared write in a hot loop.
- Support performance claims with the workload, baseline, units and measured results. Label estimates and untested hypotheses.
- No `unwrap()` / `expect()` / `panic!` in library code on caller-reachable conditions; propagate with `?`. Panics are for bugs only.
- Propagate or handle each error, using `.ok()` only when every failure intentionally means absence and the resulting Option is used.
- Document caller and implementer obligations under `# Safety` and give local `// SAFETY:` evidence for unsafe operations, implementations, declarations and attributes. A safe API must discharge every memory-safety precondition.
- Make invalid states unrepresentable; do not validate at runtime what the type system can forbid at compile time.
- Code must pass `cargo clippy -- -D warnings` with no lint suppression except `#[expect(lint, reason = "...")]`.
- Tie returned views to their backing data and allow independent lifetime parameters when callers need them.
- Follow standard naming: `snake_case` items, `CamelCase` types, `SCREAMING_SNAKE_CASE` consts, `new`/`with_*`/`try_*` constructors.

## When the rules relax

The non-negotiables describe production library and application code. They are not a licence to argue with the person you are helping, and a few contexts legitimately loosen them:

- **Tests, benchmarks, examples, and `main`** may `unwrap`/`expect` freely — the buck stops there, and a panic is a legible test failure. `expect("…")` is still better than `unwrap()`.
- **Build scripts and proc macros** should keep fallible work in helpers that return `Result`. At their required entrypoints, turn failures into clear Cargo diagnostics or `compile_error!` output; a descriptive panic is a last resort for an internal invariant.
- **Prototypes and throwaway scripts**, when the person says so, may skip custom error types and tests. Say once what you skipped; do not lecture.
- **Measured hot paths** may use explicit loops, indexing, copying or specialized layouts when the behavior is preserved. Keep reproducible evidence in a benchmark or change record. See `references/performance.md`.
- **Embedded and foreign boundaries** may require fixed buffers, raw pointers or platform-specific panic policies. Use `references/unsafe-ffi.md` for memory and runtime requirements and `references/ffi-contracts.md` for calling conventions and ownership.
- **Snippets in chat** with no crate around them cannot run the full gate; compile-check them instead (see Verification) and say which checks you could not run.

Always justify unsafe operations, handle errors, verify APIs and report which checks ran.

## Reference map

Open the relevant file on demand — read it when the task touches its area, not upfront. `references/README.md` carries the same list with line counts, if you need to budget context first.

| Task / trigger | Reference |
| --- | --- |
| Integer widths, arithmetic, byte ranges, scalar validity, floating point | `references/numeric-boundaries.md` |
| Publication, memory order, CAS failure, generation reuse and fences | `references/atomic-protocols.md` |
| Arc versus borrowed state, structs of Arcs, removing hot-path locks, partitioning work, reductions and snapshot visibility | `references/shared-state.md` |
| Wakeups, guard scope, channel close, weak references, reclamation and fairness | `references/locks-and-lifetimes.md` |
| Moves, partial moves, reborrowing, borrow checker diagnostics, guards, Drop, clone avoidance | `references/ownership-borrowing.md` |
| Lifetime elision, receiver lifetimes, variance, HRTBs, lending iterators, static bounds, capture and pinning | `references/lifetime-design.md` |
| `Result`/`Option`, `?`, custom errors, `thiserror`/`anyhow`, panics, CLI exit codes | `references/error-handling.md` |
| Enums/structs, newtypes, typestate, making invalid states unrepresentable, builders, derives, `Default` | `references/data-modeling.md` |
| Generics, trait bounds, associated types, static vs `dyn` dispatch, `impl Trait`, conversions | `references/traits-generics-lifetimes.md` |
| Iteration, `collect`, `entry` API, `Vec` capacity, UTF-8-safe `String` handling | `references/collections-iterators.md` |
| Cargo, `[lints]` and MSRV, modules, visibility, re-exports, semver, features, workspaces, CI | `references/project-structure.md` |
| `Box`/`Rc`/`Arc`/`Weak`, `RefCell`/`Cell`, `OnceLock`/`LazyLock`, `Deref`, `Drop`/RAII | `references/smart-pointers.md` |
| Graphs, trees with cross-links, arenas, stable IDs, generational keys, node deletion | `references/arena-graphs.md` |
| Threads, channels, `Arc<Mutex<_>>`, `Condvar`, atomics/ordering, thread pools, `Send`/`Sync` | `references/concurrency.md` |
| Async: cancellation safety, blocking the executor, `JoinSet`/shutdown, locks across `.await`, `Send` bounds, streams, `Pin` | `references/async.md` |
| Declarative and procedural macros, hygiene, parsing, diagnostics, expansion tests | `references/macros.md` |
| HTTP/services: application boundaries, domain validation, configuration, observability, integration tests, idempotency | `references/backend-services.md` |
| Public-API review: conversion prefixes, `iter`/getter naming, common trait impls, doc sections, feature additivity, failing destructors | `references/api-guidelines-checklist.md` |
| Memory budgets, growth, fallible reservation, heap traffic, retained capacity, buffers, arenas and pooling | `references/memory-allocation.md` |
| Runtime and build performance, benchmark design, profiling, data layout, caching, I/O, dispatch and scaling | `references/performance.md` |
| Strings and Unicode, paths, parsing text, buffered `Read`/`Write`, binary framing | `references/text-and-io.md` |
| Test placement, assertions, panic/`Result` tests, integration/doc tests, TDD, fuzzing | `references/testing.md` |
| Naming/casing, constructors, receiver choice, borrowed args, type aliases, operator overloading | `references/api-design-naming.md` |
| Unsafe Rust, raw pointers, `UnsafeCell`, `MaybeUninit`, unsafe traits, moves, leaks, provenance, `no_std` | `references/unsafe-ffi.md` |
| C and C++ FFI, native layout, ABI, bindings, output buffers, strings, callbacks, handles, unwinding | `references/ffi-contracts.md` |
| Bindings/mutability, expression style, control flow, closures, imports, conversions, macros, ranges | `references/idioms-antipatterns.md` |
| Network/security tooling: async scanners, bounded concurrency, timeouts/rate limits, untrusted-input parsing, secrets handling, TLS, static binaries, CLIs | `references/security-tooling.md` |

## Verification

Never report success on code you have not run through the compiler. Work in three tiers.

**While editing — fast loop.** Use `cargo check` for quick type feedback. Run Clippy early, but inspect each suggestion before applying it; `cargo clippy --fix` can change code and is appropriate only when the working tree and requested behavior are understood.

**Before claiming completion — the gate.** All three must pass cleanly:

```sh
cargo fmt --all -- --check
cargo clippy --all-targets --all-features -- -D warnings
cargo test --all-features
```

Also run default-feature tests when defaults differ. For incompatible features, run the supported combinations from project CI separately and list them. Use workspace scope when reviewing all members.

Or run the bundled script, which stops at the first failure: `scripts/check.sh` (Bash) / `scripts/check.ps1` (Windows). Add `--fast` for the edit loop or `--extended` for the tier below.

**Extended checks for published libraries.** Test supported feature combinations, run `RUSTDOCFLAGS="-D warnings" cargo doc --no-deps` and use `cargo semver-checks` before a release. See `references/project-structure.md`.

**Allocation and performance.** Separate correctness checks, diagnostic instrumentation and timing. Report the workload, target and compiler settings. Use `evals/memory-cases.md` for the standalone example and scoring criteria.

**Unsafe Rust and native code.** Run Miri on supported Rust paths and a native integration test against the matching header and library. Record target, feature set, panic strategy and skipped checks. A stand-in tests wrapper behavior only. See `evals/unsafe-cases.md` for the separate example suites.

**No crate to run it in?** A snippet in a chat answer still gets compiled. Scaffold a scratch crate (`cargo new --lib /tmp/scratch && cd /tmp/scratch`), paste the snippet in, and run the gate there; for a self-contained library item, `rustc --edition 2024 --crate-type lib snippet.rs` is enough. If the code depends on crates or context you do not have, say plainly which checks you could not run rather than implying it is verified.

If formatting differs, run `cargo fmt` and re-check. If clippy reports lints, fix the code — do not blanket-`allow`. If tests fail, fix the implementation or the test, then re-run the whole gate. Iterate until it is green.
