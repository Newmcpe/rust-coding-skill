# Reference index

<!-- Generated from SKILL.md by scripts/gen_adapters.py — do not edit by hand. -->

Open a file when the task touches its area — not upfront. Line counts are here so you can budget context before reading.

| Reference | Lines | Covers |
| --- | ---: | --- |
| `api-design-naming.md` | 292 | Write Rust public APIs that callers immediately recognize: standard casing, conventional constructors, the most general argument types, and… |
| `api-guidelines-checklist.md` | 263 | The rules a reviewer applies to a public Rust crate, distilled from the official Rust API Guidelines. Item codes (`C-…`) are kept so you can look… |
| `arena-graphs.md` | 54 | When the data's shape is a graph, tree with parent links, scene hierarchy, syntax graph, or dependency network, store nodes in one owner and… |
| `async.md` | 255 | Async Rust is concurrency for I/O-bound work: many tasks waiting on sockets, timers, and processes, multiplexed onto a few threads.… |
| `atomic-protocols.md` | 59 | Write down the shared invariant, legal transitions, and the observation that makes each subsequent access valid. Include a failing execution when… |
| `backend-services.md` | 75 | Build services as executable systems: correctness includes startup, configuration, external dependencies, telemetry, retries, deployment, and… |
| `collections-iterators.md` | 343 | Write idiomatic Rust over `Vec`, `HashMap`, `String`, and iterators: prefer iterator chains and the entry API over manual index bookkeeping. |
| `concurrency.md` | 349 | Decide who owns each write, when results become visible and how workers finish. Follow [Shared state](shared-state.md) before choosing a lock or… |
| `data-modeling.md` | 409 | Shape data so the compiler rejects invalid states: structs, enums, pattern matching, newtypes, builders, and `Default`. |
| `error-handling.md` | 349 | Idiomatic Rust error handling: model fallibility in the type system and reserve panics for bugs. |
| `ffi-contracts.md` | 114 | Check the exact native declaration, who owns each resource and when the last foreign access can finish. Record the target and library version. |
| `idioms-antipatterns.md` | 399 | Catch-all do-this-not-that rules for clean, idiomatic Rust that the compiler and other readers will thank you for. |
| `lifetime-design.md` | 123 | Derive lifetimes from the storage behind the result. Test signatures with inputs that end at different times. |
| `locks-and-lifetimes.md` | 45 | Review who may access the data, who can wake a blocked task, and who eventually destroys the value. Treat these as separate obligations. |
| `macros.md` | 77 | Use macros when syntax generation, a variable number of tokens, or derive-time inspection cannot be expressed clearly with functions, traits, or… |
| `memory-allocation.md` | 75 | Trace the owner, the size in bytes and the last use of each buffer. Separate allocation frequency from the amount of memory kept live. |
| `numeric-boundaries.md` | 51 | Trace a value from representation through arithmetic to its final use. Test the first rejected input at each step. |
| `ownership-borrowing.md` | 103 | Trace a Rust move or borrow from its source to the conflicting use. Choose a fix that preserves the caller's ownership and observable behavior. |
| `performance.md` | 104 | Define the behavior that must stay the same, then compare the same work under matched conditions. Report the cost that moved and the tradeoff. |
| `project-structure.md` | 408 | Organize Rust code into modules, crates, and workspaces with a deliberately small, well-versioned public API. |
| `security-tooling.md` | 152 | Idiomatic Rust for building network and security tooling — scanners, probes, automation, monitors, and CLI utilities. Engineering craft only:… |
| `shared-state.md` | 116 | First ask who needs to write the same data and when another worker must see the result. Remove unnecessary shared writes before choosing a lock. |
| `smart-pointers.md` | 272 | Choosing Box, Rc/Arc, RefCell/Cell, Weak, Deref, and Drop to model ownership, sharing, and mutability correctly. |
| `testing.md` | 370 | Write tests that compile out of release builds, diagnose their own failures, and run fast by default. |
| `text-and-io.md` | 209 | Rust's string types are precise about encoding and ownership, and its I/O traits are generic on purpose. Both reward picking the right type at the… |
| `traits-generics-lifetimes.md` | 341 | How to express abstraction, dispatch, and borrow relationships idiomatically in Rust. |
| `unsafe-ffi.md` | 95 | State the invariant, identify who maintains it and justify each operation. For a foreign boundary also read [FFI contracts](ffi-contracts.md). |

Total: 5502 lines across 27 files.
