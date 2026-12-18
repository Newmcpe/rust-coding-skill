# Source coverage and review notes

This revision uses three distinct supplied books, including two early editions. Chapter numbers follow those files. The examples, decision tables and exercises are original. The guides combine book concepts with project conventions and modern Rust APIs. Follow the target crate's edition, minimum Rust version and platform requirements.

## Rust for Rustaceans, early access

Jon Gjengset, early access dated July 28, 2021, 214 PDF pages. Page references count from the PDF cover. In this copy Foundations is chapter 2. Chapter numbers in the published edition differ.

| Chapter and PDF pages | Application in this skill | Evidence to request |
| --- | --- | --- |
| 2 · Foundations, 5–21 | Trace owner, place, last use, drop order, multiple lifetimes and variance in [Ownership and borrowing](references/ownership-borrowing.md). | L01–L13 and the disjoint-index tests |
| 3 · Types and traits, 36–37 | Choose when a callback must accept a borrow of any lifetime. | L15 and the local callback test |
| 4 · Designing interfaces, 44–51 | Compare a borrowed view, transfer of ownership and deliberate snapshots. | L10–L11, L14, L16–L18 |
| 9 · Asynchronous programming, 127–136 | Separate movement of the handle from movement of a pinned pointee in [Async](references/async.md). | Explain what is live across a suspension and who owns it. |
| 10 · Unsafe code, 145–152 | Separate public promises, caller obligations, raw pointer operations and non-local invariants in [Unsafe Rust](references/unsafe-ffi.md). | U01, U03, U05–U06 |
| 10 · Unsafe code, 153–158 | Distinguish unsafe traits from ordinary trait contracts. Review `Send`, `Sync`, allocator hooks and manual destruction. | U02, U04, U13 |
| 10 · Unsafe code, 159–166 | Check validity, partial initialization, drop order, type representation and panic paths. | L07, L09, U03–U05, U07 and [inline storage](evals/unsafe-ffi/prefix.rs) |
| 10 · Unsafe code, 167–170 | Keep contracts local, document obligations and limit verification claims to evidence. | U01, U18 |
| 12 · Foreign function interfaces, 197–203 | Establish symbols, linking, declaration accuracy, calling convention and target in [FFI contracts](references/ffi-contracts.md). | U17 and the [host header](evals/unsafe-ffi/frame.h) |
| 12 · Foreign function interfaces, 204–207 | Distinguish native layout, restricted Rust values, string and allocator ownership. | U08–U12 and the [Rust adapter](evals/unsafe-ffi/bridge.rs) |
| 12 · Foreign function interfaces, 208–210 | Reason about callbacks, opaque handles, parent lifetime, thread access and teardown. | U13–U15, the [linked visitor](evals/unsafe-ffi/native.rs) and [queued delivery model](evals/unsafe-ffi/dispatch.rs) |
| 12 · Foreign function interfaces, 211–213 | Check generated bindings, build configuration and C++ boundaries. | U16–U18 and the [native caller](evals/unsafe-ffi/caller.c) |

[Lifetime design](references/lifetime-design.md) combines those concepts with later Rust features. [Borrow cases](evals/borrow-cases.md) contains original minimal examples, including paired controls where similar-looking APIs require different repairs.

The [unsafe and FFI exercises](evals/unsafe-cases.md) include a separate scoring key. The host protocol, error codes, event-loop model and field validation rules are original examples. The early-access source predates Rust 2024. The exercise syntax, exact standard library contracts and unwind behavior follow the additional references below.

### Language and compiler references

Use the project's edition and minimum supported Rust version. The early-access text predates several features used here. The following references cover the additional language rules.

- [Lifetime elision and object defaults](https://doc.rust-lang.org/reference/lifetime-elision.html), [variance](https://doc.rust-lang.org/reference/subtyping.html), [higher-ranked bounds](https://doc.rust-lang.org/reference/trait-bounds.html) and [associated types](https://doc.rust-lang.org/reference/items/associated-items.html)
- [Destructors and temporary scopes](https://doc.rust-lang.org/reference/destructors.html), [partial moves](https://doc.rust-lang.org/rust-by-example/scope/move/partial_move.html), [pinning](https://doc.rust-lang.org/std/pin/index.html) and [local pinning](https://doc.rust-lang.org/std/pin/macro.pin.html)
- [2024 capture rules](https://doc.rust-lang.org/edition-guide/rust-2024/rpit-lifetime-capture.html), [if let temporaries](https://doc.rust-lang.org/edition-guide/rust-2024/temporary-if-let-scope.html) and [tail expressions](https://doc.rust-lang.org/edition-guide/rust-2024/temporary-tail-expr-scope.html)
- [Compiler diagnostic index](https://doc.rust-lang.org/error_codes/error-index.html), [Option representation](https://doc.rust-lang.org/std/option/index.html), [raw pointer contracts](https://doc.rust-lang.org/std/ptr/index.html) and [CString ownership](https://doc.rust-lang.org/std/ffi/struct.CString.html)

### Unsafe Rust and foreign interface references

- [Undefined behavior](https://doc.rust-lang.org/reference/behavior-considered-undefined.html), [layout](https://doc.rust-lang.org/reference/type-layout.html), [external blocks](https://doc.rust-lang.org/reference/items/external-blocks.html) and [Cargo native linking](https://doc.rust-lang.org/cargo/reference/build-scripts.html)
- [Unsafe extern blocks](https://doc.rust-lang.org/edition-guide/rust-2024/unsafe-extern.html), [unsafe attributes](https://doc.rust-lang.org/edition-guide/rust-2024/unsafe-attributes.html) and [unsafe operations inside unsafe functions](https://doc.rust-lang.org/edition-guide/rust-2024/unsafe-op-in-unsafe-fn.html)
- [NonNull](https://doc.rust-lang.org/std/ptr/struct.NonNull.html), [shared raw slices](https://doc.rust-lang.org/std/slice/fn.from_raw_parts.html), [mutable raw slices](https://doc.rust-lang.org/std/slice/fn.from_raw_parts_mut.html) and [UnsafeCell](https://doc.rust-lang.org/std/cell/struct.UnsafeCell.html)
- [MaybeUninit](https://doc.rust-lang.org/std/mem/union.MaybeUninit.html), [zero initialization](https://doc.rust-lang.org/std/mem/fn.zeroed.html), [Vec](https://doc.rust-lang.org/std/vec/struct.Vec.html), [Box ownership transfer](https://doc.rust-lang.org/std/boxed/struct.Box.html), [forget](https://doc.rust-lang.org/std/mem/fn.forget.html) and [GlobalAlloc](https://doc.rust-lang.org/std/alloc/trait.GlobalAlloc.html)
- [Borrowed C strings](https://doc.rust-lang.org/std/ffi/struct.CStr.html), [callbacks and unwinding](https://doc.rust-lang.org/nomicon/ffi.html), [catch_unwind](https://doc.rust-lang.org/std/panic/fn.catch_unwind.html) and [Miri capabilities and limits](https://github.com/rust-lang/miri)

## Programming Rust, second edition, early release

Jim Blandy and Jason Orendorff, 79 PDF pages. This copy ends after chapter 2. The second upload is a byte-for-byte duplicate. No later ownership or references chapters were present in either copy.

| Chapter | Application | Exercises |
| --- | --- | --- |
| 1 · Why Rust? | Type safety, ownership and data races. Separate compiler guarantees from logical invariants and progress in the core review instructions. | B4, B7 |
| 2 · Basic Types | Machine widths, arithmetic, floats, bool and char validity, tuples, pointers, arrays, vectors, slices and strings. See [numeric boundaries](references/numeric-boundaries.md), [ownership](references/ownership-borrowing.md) and [text](references/text-and-io.md). | B1–B3, B11 |

## Rust Atomics and Locks

Mara Bos, 252 PDF pages. Use [concurrency](references/concurrency.md) for standard tools, [atomic protocols](references/atomic-protocols.md) for ordering and [locks and lifetimes](references/locks-and-lifetimes.md) for blocking and reclamation.

| Chapter | Review question | Exercises |
| --- | --- | --- |
| 1 · Basics of Rust Concurrency | Can the value cross threads, and what wakes a waiter? | B4, B8 |
| 2 · Atomics | Can a counter wrap, or a retry repeat an external effect? | B7, B11 |
| 3 · Memory Ordering | Which observation establishes visibility on each path? | B5–B7 |
| 4 · Spin locks | What protects guard access during unwinding or a leak? | B4, B12 as related safety checks |
| 5 · Channels | Who owns unread data after close? | B8 |
| 6 · Reference counting | What prevents resurrection and premature deallocation? | B9 |
| 7 · Processors | Does contention come from cache layout or shared updates? | B10 |
| 8 · Operating system primitives | Can a change slip between a predicate check and sleep? | B8 |
| 9 · Locks | Does every waiter have a path to progress? | B8, B10 |
| 10 · Further designs | What protects a snapshot or a retired node during a read? | B9, B12 |

Chapters 1 and 4–6 also inform the distinction between thread access, ownership of queued work and final release in U07 and U13–U15. The single-thread event-loop example models ownership only. It makes no claim about concurrent dispatch by a native library.

## Memory allocation and performance revision

Page numbers below count from the cover of each supplied PDF. The [allocation guide](references/memory-allocation.md), [performance guide](references/performance.md) and [20 review cases](evals/memory-cases.md) use the following material.

| Source and PDF pages | Application | Cases |
| --- | --- | --- |
| Programming Rust, ch. 2, 53–65 and 72–75 | Distinguish references, boxes, arrays, slices, vector capacity and UTF-8 byte buffers. | M02–M07, M10 |
| Rust for Rustaceans, ch. 2, 6–12 and ch. 3, 24–32 | Identify memory regions and owners, count padding and inline layout, and test dispatch and monomorphization costs. | M02, M05, M07, M19 |
| Rust for Rustaceans, ch. 4, 46–50 and ch. 6, 79–83 | Separate borrowing and ownership decisions from build profiles and target settings. | M06–M07, M13, M19 |
| Rust for Rustaceans, ch. 7, 101–104 | Handle variance, compiler optimization and unintended I/O inside a benchmark. | M12–M15 and the [time program](evals/memory/time.rs) |
| Rust for Rustaceans, ch. 9, 130 and 135–136 | Evaluate the size and movement of suspended futures before boxing. | Async and smart-pointer guidance |
| Rust for Rustaceans, ch. 10, 155–156 and 162, ch. 12, 206–208 | Keep allocator behavior, partial initialization, ownership and deallocation consistent across boundaries. | M03–M04, M11 and the [observer](evals/memory/counts.rs) |
| Rust for Rustaceans, ch. 11, 174–177 and 192–193 | Examine limited shared resources, false sharing and the cost of increasing concurrency. | M01, M09, M14, M18 |
| Rust Atomics and Locks, ch. 6, 125–145 | Distinguish value destruction, ownership of the allocation and shared reference-count activity. | M07–M08 |
| Rust Atomics and Locks, ch. 7, 162–169 and ch. 9, 210–212 | Compare cache contention and lock behavior using the intended workload. | M13–M14, M18 |

The [encoder](evals/memory/work.rs), reset policies, workload sizes, reference checks, scoring criteria and reporting code are original. The 4 KiB retention cutoff and 32-frame batches illustrate decisions to measure. No performance number or improvement is assumed. The book's pointer example is specific to its experiment. The guide uses the standard library's best-effort guarantee and observes complete output slices in this example.

### Additional public references for this revision

- [Vec guarantees and reservation](https://doc.rust-lang.org/std/vec/struct.Vec.html), [String capacity](https://doc.rust-lang.org/std/string/struct.String.html), [size and padding](https://doc.rust-lang.org/std/mem/fn.size_of.html), [Layout](https://doc.rust-lang.org/std/alloc/struct.Layout.html) and [Arc](https://doc.rust-lang.org/std/sync/struct.Arc.html) with [Weak](https://doc.rust-lang.org/std/sync/struct.Weak.html)
- [GlobalAlloc contracts and optimization](https://doc.rust-lang.org/std/alloc/trait.GlobalAlloc.html), [System allocator](https://doc.rust-lang.org/std/alloc/struct.System.html) and [black_box limitations](https://doc.rust-lang.org/std/hint/fn.black_box.html)
- [Buffered input](https://doc.rust-lang.org/std/io/trait.BufRead.html), [buffered output](https://doc.rust-lang.org/std/io/struct.BufWriter.html), [slice sorting](https://doc.rust-lang.org/std/primitive.slice.html) and [HashMap iteration](https://doc.rust-lang.org/std/collections/struct.HashMap.html)
- [Cargo profiles](https://doc.rust-lang.org/cargo/reference/profiles.html) and [benchmark harnesses](https://doc.rust-lang.org/cargo/commands/cargo-bench.html)
- The Rust Performance Book by Nicholas Nethercote, [benchmarking](https://nnethercote.github.io/perf-book/benchmarking.html), [profiling](https://nnethercote.github.io/perf-book/profiling.html) and [heap allocation](https://nnethercote.github.io/perf-book/heap-allocations.html)

## Shared ownership and lock avoidance

The [decision guide](references/shared-state.md) and [12 review exercises](evals/sharing-cases.md) connect the earlier ownership and measurement material. Page ranges count from the supplied PDF covers.

| Source and PDF pages | Application |
| --- | --- |
| Rust Atomics and Locks, ch. 1, 25–40 and ch. 2, 53–59 | Scope workers, select ownership boundaries, distinguish mutex invariants from independent counters. |
| Rust Atomics and Locks, ch. 4, 103 and ch. 6, 125–145 | Recognize spinning as locking and account for strong-count traffic, handle lifetime and final release. |
| Rust Atomics and Locks, ch. 7, 162–169 and ch. 9, 211–212 | Separate cache contention, false sharing and workload-specific lock measurements. |
| Rust Atomics and Locks, ch. 10, 234–237 | Distinguish an immutable snapshot from its publication and eventual reclamation. |
| Rust for Rustaceans, ch. 11, 173–181 and 192–193 | Examine worker ownership, serialization, message passing, scaling and progress. |

The programs and workloads are original. The [schedule models](scripts/test_sharing.py) enumerate logical executions under sequential consistency. The [Rust comparison](evals/sharing.rs) measures complete scoped batches only when explicitly run with a Rust compiler.

- [Scoped threads](https://doc.rust-lang.org/std/thread/fn.scope.html), [join synchronization](https://doc.rust-lang.org/std/thread/struct.JoinHandle.html), [mutable slice partitions](https://doc.rust-lang.org/std/primitive.slice.html) and [derived Clone](https://doc.rust-lang.org/std/clone/trait.Clone.html)
- [Atomic orderings](https://doc.rust-lang.org/std/sync/atomic/enum.Ordering.html), [Mutex](https://doc.rust-lang.org/std/sync/struct.Mutex.html), [RwLock](https://doc.rust-lang.org/std/sync/struct.RwLock.html), [bounded channels](https://doc.rust-lang.org/std/sync/mpsc/fn.sync_channel.html) and [Arc](https://doc.rust-lang.org/std/sync/struct.Arc.html)

## Scope of the package audit

The original package had 20 topic guides. Successive revisions added three numerical and concurrency guides, lifetime design, FFI contracts, memory allocation and shared state. All 27 guides appear in the generated index. This pass also reconciles related advice in smart pointers, async work, production services, performance and concurrency. The books do not establish current toolchain versions or validate the bundled code.

The generated adapters and reference index come from `scripts/gen_adapters.py`. The gates now propagate semver failures. The snippet checker rejects silent compiler failures and restricts baseline exclusions to lints. Its skipped fragments still require judgment. Extended smoke checks search the current crate's src directory for unsafe code. Check other workspace members and generated code separately.

## Reproduce the checks

Run from the extracted package root with Python 3.10+. Rust tests require rustc 1.85 or newer. The FFI runner also needs a compatible host C compiler and, for `--cpp`, a C++17 compiler. The final snippet check additionally needs Clippy.

```sh
python3 scripts/gen_adapters.py --check
python3 scripts/test_borrows.py
python3 scripts/test_book_examples.py
python3 scripts/test_unsafe_ffi.py --cpp
python3 scripts/test_memory_report.py
python3 scripts/test_memory.py
python3 scripts/test_sharing.py
python3 scripts/check_snippets.py --strict
```

The borrow suite checks each expected diagnostic and runs the repaired programs plus seven guide tests under each edition. The book example runner extracts guide code and runs three tests twice, with overflow checks enabled and disabled. Concurrent ticket issuance checks uniqueness and exhaustion for one execution. It does not model all interleavings. See [book exercises](evals/book-cases.md) for qualitative checks.

The [unsafe and FFI suite](evals/unsafe-cases.md) separates pure Rust, C and C++ clients, and mixed Rust/C calls. Its Cargo manifest includes only the pure Rust modules for the optional Miri run. The package root itself is not a Cargo project.

The [memory suite](evals/memory-cases.md) separates 16 Rust tests from the seven Python report tests. Use `python3 scripts/test_memory.py --measure` for measurements. Run the separate `--check-structure` mode to inspect definitions without compiling Rust. Its logical sizes are derived from the workload specification.
