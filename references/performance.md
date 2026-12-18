# Performance measurement and optimization

Define the behavior that must stay the same, then compare the same work under matched conditions. Report the cost that moved and the tradeoff.

## Decide what success means

1. **Name the bottleneck and unit of work.** Examples include milliseconds per request, records per second at fixed concurrency, bytes requested per frame, peak live bytes, cold startup, clean build time and shipped binary size. Ask which matters if candidates conflict. State a reasonable measurement assumption when it is safe to proceed.
2. **Preserve semantics.** Compare actual results before timing. Include ordering, duplicates, Unicode and delimiters, overflow policy, errors, partial output, cancellation, ownership, durability and required synchronization. Use a simple reference implementation and realistic boundary tests.
3. **Choose representative inputs.** Include typical sizes, tails, empty inputs, skew, bursts and a workload where the proposed change could lose. Fix seeds or save fixtures. Keep important production features, concurrency and backpressure. Distinguish cold launch, warm steady state and memory after draining.
4. **Capture a baseline.** Record revision, command, toolchain and target, build profile, CPU, OS, allocator, features, input distribution, worker count and measurement scope. Record what you could not reproduce. If no runnable baseline exists, present a hypothesis and a reproducible experiment. Never attach a speedup to an unmeasured change.
5. **Profile and change one variable.** Identify the expensive path and its share of total work. Prefer a simpler algorithm, fewer passes or a smaller working set before complex local optimizations. Keep the original implementation available for comparison.
6. **Repeat and decide.** Compare equivalent builds with balanced execution order, record spread, check regressions outside the chosen metric, then confirm the result in the complete workload. Retain the benchmark and a short decision record. If the evidence is inconclusive, say so.

A path taking 20% of serial runtime that becomes twice as fast reduces total time by 10% under an unchanged workload. Total speedup is about 1.11×. If observed changes disagree, revisit the original profile and look for shifted costs or overlapping work.

## Choose a measurement that answers the question

| Question | Useful first measurement | Common trap |
| --- | --- | --- |
| Where does wall time go? | End-to-end spans and a sampling CPU profile, plus wait, queue or I/O time when threads sleep | CPU samples alone miss time spent waiting. |
| Where do allocations come from? | Heap profiler such as DHAT or heaptrack, with request counts, sizes and lifetimes by call site | Counting reallocations as confirmed copies or treating bytes requested as peak memory. |
| Is the service overloaded? | Completed operations per second, latency distribution at fixed offered load, queue depth, errors, timeouts and dropped work | Reporting only fast successful requests after discarding slow or rejected ones. |
| Is locality limiting throughput? | Time per item across working-set sizes, cache and branch counters where available, memory bandwidth and access order | Attributing a slowdown to cache misses solely from the source layout. |
| Is synchronization limiting scaling? | Throughput versus workers, time in wait and hold intervals, work per critical section and per-core access patterns | Assuming stronger or weaker memory ordering fixes contention. |
| Are builds or artifacts too large? | Clean and incremental build timings, link time, duplicate dependencies and final file sections | Treating debug information, code size and runtime as the same metric. |

Run profiling separately from timing. Sampling, tracing and allocation hooks can change costs and scheduling. Use symbolized builds close to the deployed configuration. Compare the final uninstrumented binary again. For an allocation question read [Memory allocation](memory-allocation.md).

## Benchmark design

**Choose a boundary.** If the question is pure parsing, preload the bytes. If it is request latency, include the reads, queueing, conversion and writes users wait for. State whether construction, destruction, input cloning, queueing, allocation and flushing count. Batched setup can remove unwanted overhead but can also create a larger working set.

**Make equivalent work observable.** Feed runtime inputs into `std::hint::black_box` where constant folding would defeat the experiment. Consume the meaningful output. A pointer address alone may leave writes irrelevant. The barrier is best effort. Check a suspiciously small time against expected work and, when needed, generated code. Do not scatter barriers throughout the inner algorithm or rely on them for correctness.

**Run samples.** Use the project's benchmark framework or an optimized standalone harness. Stable Cargo can run a custom benchmark target with `harness = false` and a supplied entry point. Frameworks such as Criterion or Divan can manage sampling. A separate binary using `Instant` works for controlled experiments. Use enough operations per sample to dominate timer overhead and keep unrelated logging out of the region.

**Control bias.** Warm up for steady-state studies. For startup measure independent fresh processes. Alternate or balance candidate order, keep input and useful work identical and repeat across independent runs when decisions matter. Track background load, thermal drift, CPU limits, cache state and thread placement when relevant. Inspect raw outliers before excluding them and report exclusions.

**Interpret results.**

- Normalize each sample by its actual number of complete operations. Compute throughput as completed units divided by elapsed time. Describe batch averages as batch averages. An average across 1,000 requests cannot reveal individual request p99.
- For matched trials, pair each candidate with the baseline from that round. Time change is `100 × (candidate / baseline − 1)` percent. A negative change indicates less elapsed time. Speedup is `baseline / candidate`. Match denominators and distinguish a time reduction from a throughput increase.
- Report sample count, median and spread such as the interquartile range. For tail latency use enough individual observations, include wait time and account for requests that could not complete. A load generator that waits for every reply before sending again can hide queue growth during slow periods.
- A small difference relative to noise warrants additional independent runs or an inconclusive result. A median or interquartile range alone supplies no significance test. Functional tests should avoid hard wall-clock limits on shared machines. Use a documented regression policy on controlled runners.

The [memory exercise](../evals/memory-cases.md) verifies identical output bytes, then uses separate count and time executables. It reports per-batch samples, per-round comparisons and retained capacity. It makes no prediction about which policy wins.

## Investigate likely costs in order

### Algorithms and representation

- Count passes, asymptotic work, repeated searches, data copies and bytes touched. A linear scan can be competitive for small contiguous inputs. Measure the crossover for the actual key distribution. Consider a dense vector index for validated compact keys, a hash table for general lookups, or a tree for ordered ranges.
- Keep the standard map policy unless the input constraints and measured workload justify a change. Try `entry` for an owned lookup-and-update. For a borrowed string hit, an initial borrowed lookup may avoid allocating an owned key at the cost of another lookup on misses. Measure both hit rates.
- Preserve sorting requirements. `sort_unstable` allows equal keys to change order. `sort_by_key` may compute a key repeatedly. `sort_by_cached_key` evaluates it at most once per element with extra storage. Account for key allocation and the fraction of duplicates.
- Measure `size_of` and `align_of` on the target. For a scan of one field in a large struct, compare splitting hot columns from rarely touched data. Dense arrays can improve locality. Reordering may affect serialization or a public ABI. Keep `repr(C)` layout commitments and avoid packed references.
- Use borrowed views, ownership transfer, scoped reuse and bounded streaming when they reduce measured cost. Include nested allocations, retained input and worker multiplicity. For stable identity or deletion see [Arena graphs](arena-graphs.md).

### Loops and dispatch

- Choose an iterator or an index loop that makes the bound obvious. Optimizers can remove checks in either form. Check the optimized output when this matters. Use safe slicing, `get`, checked endpoints or a single validated range before considering unchecked operations.
- `zip` stops at the shorter input. Check equal lengths first when mismatches are errors. `chunks_exact` leaves a remainder. Explicitly reject, process or document that remainder. Keep integer overflow and floating-point reduction order consistent with the required result.
- Generics can expose optimization opportunities and increase generated code. Dynamic dispatch can reduce duplication while adding indirection. A borrowed `&dyn Trait` needs no heap owner by itself. Move shared type-independent work to a non-generic helper when build data supports it.
- Treat `#[inline]` and `#[cold]` as hints. Check runtime, instruction footprint, compile time and binary size before keeping them. Preserve a safe baseline and compare it with specialized implementations across supported architectures.

### Ownership and shared writes

Inspect sharing at worker, request and item boundaries. A local count merged once per worker can remove a shared update per item when only the final result matters. A borrowed view can remove handle clones when the caller continues to own the value. Verify the visibility contract and check for retained resources. See [Shared state](shared-state.md) and the [paired comparisons](../evals/sharing-cases.md).

### I/O and parallel execution

- Profile actual reads, writes and flushes. Buffer repeated small operations where the protocol allows it. Lock stdout once per burst when appropriate. Explicitly flush to surface failures. A flush and durable storage are different contracts. For lines, output delimiters and ownership see [Text and I/O](text-and-io.md).
- For CPU work, measure serial execution first, then worker counts up to the available resources. Include scheduling, collection, merging and memory bandwidth. For async workloads separate time waiting on I/O from CPU work that occupies a runtime thread. Bound tasks, queued bytes and parallel scratch buffers.
- Distinguish true sharing of one counter from unrelated writes to neighboring fields. Compare local accumulation and merging, batching, sharding, or measured padding. Padding increases the working set. Batching may change result visibility. A merge can change order, rounding and failure behavior.
- Preserve the synchronization proof independently of speed. See [Atomic protocols](atomic-protocols.md) and [Locks and lifetimes](locks-and-lifetimes.md). Check shutdown, fairness and latency under skew as well as aggregate throughput.

## Build configuration and tooling

Start from the production profile and capture the exact command. A workspace can define an additional profiling build that preserves symbols.

```toml
[profile.profiling]
inherits = "release"
debug = "line-tables-only"
strip = "none"
```

```sh
rustc -Vv
cargo build --profile profiling
cargo build --release --timings
cargo tree --duplicates
```

- Compare `opt-level` settings, thin or fat LTO and codegen units independently. Include build time and final artifact size. An aggressive setting can regress a workload. Debug assertions, overflow checks and panic strategy can change program behavior. Do not change them silently in a performance comparison.
- Keep the CPU feature set compatible with deployment. A machine-local build can use instructions missing on other targets. If exploring profile-guided optimization, train on representative workloads and evaluate on a held-out set.
- For build latency, separate cold builds, warm incremental edits, dependency builds, macro expansion, code generation and linking. Inspect Cargo timings, dependency duplication and target-specific linker support. For code size, compare the same stripping and debug settings and inspect the largest symbols. Tools such as `cargo-bloat` or `cargo-llvm-lines` can help localize growth.
- Benchmark an alternative allocator only when profiling implicates it. Compare latency, throughput, memory under and after pressure, startup and portability. Account for native ownership boundaries and the cost of instrumentation.

For hot byte searches or numeric formatting, compare the standard implementation with a maintained specialized library only after the operation appears prominently in a profile. Include correctness on boundary values, supported targets, dependency cost and minimum Rust version.

## Report a decision

Give the measured question and preserved behavior, workload and environment, baseline and candidate values with units, sample count and variability, any regression or missing check, and the decision. Include the command or benchmark path. Keep historical measurements in benchmark notes or change descriptions and use code comments for the invariant a maintainer needs to preserve.
