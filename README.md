# rust-coding-skill

A portable, idiomatic-Rust ruleset for agentic coding agents — it makes them write Rust the way an experienced Rust developer would, instead of Rust that merely compiles. Ships as a [Claude Code](https://docs.claude.com/en/docs/claude-code) skill **and** as drop-in rule files for Cursor, GitHub Copilot, Cline, Windsurf, and anything that reads [`AGENTS.md`](https://agents.md) (Codex, Zed, Aider, Jules, …).

Agents reach for whatever they saw most in training: `&String` parameters, `.unwrap()` everywhere, manual index loops, `clone()` to dodge the borrow checker. This ruleset replaces those defaults with the actual idioms, and ends every task on a `cargo fmt` + `cargo clippy -D warnings` + `cargo test` gate, so the output is clippy-clean rather than clippy-bait.

## Shared ownership and lock avoidance

Start with [Shared state](references/shared-state.md) to decide whether workers need shared writes, which components should travel together and when a lock protects a real invariant. The [12 review cases and comparisons](evals/sharing-cases.md) cover borrowing versus Arc cloning, local accumulation, disjoint slices, snapshots and serialized resources.

```sh
# From the package root. The first command uses Python only.
python3 scripts/test_sharing.py --model-only
python3 scripts/test_sharing.py --measure --workers 1 2 4
```

The second command requires Rust 1.85+. It tests correctness before comparing final totals and handle cloning in separate groups. Add `--save sharing.csv` to keep raw rows in a new file.

## Memory allocation and performance

Use [Memory allocation](references/memory-allocation.md) to trace ownership, count bytes, plan fallible growth and limit retained buffers. Use [Performance](references/performance.md) to compare equivalent workloads, investigate a bottleneck or evaluate build settings.

The [worked exercise and 20 review prompts](evals/memory-cases.md) compare fresh, reusable and size-limited buffers on three workloads. The allocation counter and timing program run separately. The runner checks exact output, prior contents on error, cleanup and reusable text input before collecting measurements.

```sh
# From the extracted package root, with Python 3.10+ and Rust 1.85+
python3 scripts/test_memory.py --measure --save memory-run.json
```

Omit `--measure --save memory-run.json` to run the Rust tests and compile the two binaries without collecting performance data. For Python-only checks run `python3 scripts/test_memory.py --check-structure` and `python3 scripts/test_memory_report.py`. Those check the workload specification and reporting arithmetic with no Rust execution.

## Unsafe Rust and FFI

Start with [Unsafe Rust](references/unsafe-ffi.md) for initialization, raw pointers, unsafe traits and cleanup. Use [FFI contracts](references/ffi-contracts.md) for Rust and C or C++ interfaces, including ownership, callback lifetime and panic behavior.

The [18 review exercises](evals/unsafe-cases.md) have a separate scoring key. The examples include an inline collection, a model of queued callbacks, a C decoder and Rust exports for counting bytes and releasing opaque handles.

```sh
# Full host suite with Rust 1.85+, Python 3.10+ and GCC- or Clang-compatible C and C++ compilers
python3 scripts/test_unsafe_ffi.py --cpp
```

Use `--rust-only` for isolated Rust tests or `--c-only --cpp` for the C and C++ clients against the C implementation. The full run links Rust and C in both directions. The [exercise instructions](evals/unsafe-cases.md) include a separate Miri run and describe what each command checks.

## Ownership and lifetime revision

Start with [Ownership and borrowing](references/ownership-borrowing.md) for a compiler diagnostic or [Lifetime design](references/lifetime-design.md) for an API. The [18 example pairs](evals/borrow-cases.md) exercise 12 error codes and the caller behavior each repair preserves.

Run `python3 scripts/test_borrows.py` at the package root with Python 3 and Rust 1.85+ to check both the 2021 and 2024 editions. The suite also runs seven tests against examples extracted from the two guides. Use `--check-structure` for a Python-only integrity check. This mode does not compile Rust.

Use the extracted copy below to retain these changes. [Book coverage](BOOKS.md) maps the supplied editions to guidance, test cases and limitations. The [reference index](references/README.md) lists all topics.

## How it works

Progressive disclosure. A lean core — task triage, an edition baseline, an operating procedure, the non-negotiables, where they relax, and a routing table — lives in the entrypoint your agent reads. The detail lives in `references/`, and the agent opens only the file the current task needs. Same rules, many front doors:

| Agent | Reads |
|---|---|
| Claude Code / Agent Skills | `SKILL.md` |
| Codex, Zed, Aider, Jules, … | `AGENTS.md` |
| Cursor | `.cursor/rules/idiomatic-rust.mdc` |
| GitHub Copilot | `.github/copilot-instructions.md` |
| Cline | `.clinerules` |
| Windsurf | `.windsurfrules` |

`SKILL.md` is the single source of truth. Every other front door — plus `references/README.md` —
is generated from it:

```sh
python3 scripts/gen_adapters.py           # regenerate after editing SKILL.md
python3 scripts/gen_adapters.py --check   # CI: fail if a front door is stale
```

Editing an adapter by hand is a no-op: the next generator run overwrites it. Edit `SKILL.md` and
regenerate, so a rule can never be updated in one place and go stale in five others.

Every front door routes into the same reference set:

| Reference | Covers |
|---|---|
| `numeric-boundaries` | integer and float conversions, range checks, UTF-8 boundaries |
| `atomic-protocols` | publication, CAS outcomes, release sequences, bounded tickets |
| `shared-state` | Arc ownership boundaries, avoiding shared writes, partitioning, reductions, snapshot freshness and lock decisions |
| `locks-and-lifetimes` | queue closure, ownership, reclamation, OS waits and fairness |
| `arena-graphs` | node identity, deletion and stale handles |
| `macros` | hygiene, expansion and diagnostics |
| `backend-services` | domain validation, retries and observability |
| `ownership-borrowing` | borrow diagnostics, reborrowing, partial moves, guard lifetimes and drop order |
| `lifetime-design` | lifetime relationships, variance, higher-ranked bounds, lending iterators, opaque returns and pinning |
| `error-handling` | `Result`/`Option`, `?`, custom errors, `thiserror`/`anyhow`, when to panic |
| `data-modeling` | structs, enums, newtypes, making invalid states unrepresentable, const generics |
| `traits-generics-lifetimes` | bounds, associated types, static vs `dyn`, AFIT, conversions |
| `collections-iterators` | iterator chains over loops, `collect`, the `entry` API |
| `project-structure` | Cargo, modules, editions, features, semver, workspaces, CI |
| `smart-pointers` | `Box`/`Rc`/`Arc`/`RefCell`, interior mutability, `OnceLock`/`LazyLock`, `Drop`/RAII |
| `concurrency` | threads, scoped threads, channels, `Arc<Mutex>`, `Condvar`, atomics & ordering |
| `async` | cancellation safety, blocking the executor, structured concurrency, streams, `Pin` |
| `testing` | unit/integration/doc tests, organization, fuzzing |
| `api-design-naming` | naming, constructors, receiver choice, public-API ergonomics |
| `api-guidelines-checklist` | the public-API review pass: conversions, common traits, docs, feature additivity |
| `memory-allocation` | byte budgets, capacity, fallible growth, lifetimes, reuse, pooling, retained memory and allocation measurement |
| `performance` | matched benchmarks, spread, profiling, latency, throughput, data layout, scaling, build time and binary size |
| `text-and-io` | Unicode-correct text, paths, parsing, buffered `Read`/`Write` |
| `unsafe-ffi` | pointer validity, aliasing, manual initialization, unsafe traits, panic cleanup and `no_std` |
| `ffi-contracts` | native declarations, layout, allocation, C strings, callbacks, shutdown and unwinding |
| `idioms-antipatterns` | the do-this-not-that catch-all |
| `security-tooling` | idiomatic Rust for network/security tooling (engineering, not weaponization) |

Each guide focuses on the decisions for one topic. Keep `evals/` and `scripts/` with the package to retain its worked examples and verification commands.

## Install / use

**Claude Code** — drop the skill folder into your skills directory; it triggers automatically on Rust work, no flag needed:

```sh
# From the directory containing the extracted rust-coding-skill folder
mkdir -p ~/.claude/skills
# Back up any existing installation before copying
cp -R rust-coding-skill ~/.claude/skills/
```

**Any other agent** — the adapter files (`AGENTS.md`, `.cursor/rules/…`, `.github/copilot-instructions.md`, `.clinerules`, `.windsurfrules`) already ship in this repo and point at `references/`. Point the agent at the extracted package or copy the adapter and the references into your project. Include the examples and scripts when using the review exercises.

## Verification gate

The ruleset requires the agent to actually run the checks, not just claim success. A bundled gate it can invoke, in three tiers:

```sh
scripts/check.sh --fast        # edit loop: cargo check
scripts/check.sh               # the gate: fmt --check, clippy -D warnings, test
scripts/check.sh --extended    # + feature powerset, doc links, miri, semver-checks
```

`scripts/check.ps1` is the Windows equivalent with the same flags. Both stop at the first failure,
skip extended tools that aren't installed (with a note saying how to install them), and — when run
somewhere without a `Cargo.toml` — print the scratch-crate recipe for compile-checking a bare
snippet instead of silently doing nothing.

## Evals

`evals/evals.json` measures triggering. `evals/fixtures/` measures behaviour: small crates that
compile and pass their own tests while carrying seeded defects, each with an `EXPECTED.md` that
splits those defects into what clippy finds on its own and what only the ruleset catches. See
`evals/README.md` for how to run and score one.

## Where the rules come from

The references were distilled from the Rust literature — *The Rust Programming Language* (2024 edition, including its async chapter), *Programming Rust*, *Effective Rust*, *The Rustonomicon*, *Rust for Rustaceans*, *Black Hat Rust*, *Rust in Action*, and *Rust Atomics and Locks*, plus the official *Rust API Guidelines*, *Rust Design Patterns*, and *The Rust Performance Book* — then deduplicated and merged by topic. Run the snippet checker locally with Clippy installed.

```sh
python3 scripts/check_snippets.py            # report
python3 scripts/check_snippets.py --strict    # exit non-zero on a real failure
```

The checker tries several wrappers using edition 2024. Missing context, incomplete syntax and intentional counterexamples may be skipped. Inspect skips separately. A lint baseline never excuses compilation errors. Run `python3 scripts/test_book_examples.py` for the record decoder and ticket allocator. The separate borrow suite checks expected compiler errors. The FFI suite compiles standalone source files and needs its own runner. No book text is bundled.

A note on `security-tooling.md`: it covers the defensible engineering craft for network and security tools (async clients, bounded concurrency, parsing untrusted input, secret handling, static binaries). It deliberately stops short of offensive tradecraft. Use it within authorized engagements.

## License

[WTFPL](LICENSE) — do what the fuck you want to.
