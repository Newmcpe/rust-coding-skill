# Shared ownership and lock avoidance

Start with [Shared state](../references/shared-state.md). The [Rust example](sharing.rs) separates updates to a shared counter from the cost of obtaining ownership. The [runner](../scripts/test_sharing.py) also models two cases where separate atomic accesses fail to preserve an invariant.

## Run the checks

Use Python 3.10+ from the extracted skill root. The Rust examples need a native rustc 1.85+ with pointer-width atomics and thread support. There are no external crates.

```sh
# Enumerate the tiny models using Python alone
python3 scripts/test_sharing.py --model-only

# Also run the Rust correctness tests and compile the optimized comparison
python3 scripts/test_sharing.py

# Also collect raw observations in a new CSV
python3 scripts/test_sharing.py --measure --workers 1 2 4 --save sharing.csv
```

`--measure` defaults to one and four workers. Choose distinct counts between 1 and 32 that fit the host. `--save` is optional and requires a new file. Record the printed compiler version, CPU availability, target, workload, system load and repeated runs alongside the raw observations. The Rust runner compiles with warnings denied and overflow checks enabled. It tests optimization levels 0 and 3. The measurement program uses level 3.

### What the Python models establish

For each example there are two actors with two ordered operations each. The model enumerates all six interleavings consistent with program order under sequential consistency.

- Two independent load-then-store increments lose an update in four schedules. A single atomic read-modify-write per actor preserves the counter in the model.
- Updating count and total separately permits a mixed pair in two schedules. Making both writer and reader operate on the complete record preserves the pair.

These are possible schedules. They provide no runtime probabilities, timings or proof about a specific target's generated code. They also show that stronger ordering alone cannot combine two separate operations.

### What the Rust checks cover

Seven tests in the standalone file cover empty input, excess workers, unequal partitions, distinguishing the two predicates, exclusive writes to disjoint regions, strong counts for outer versus field clones, and an independently retained field. The runner adds an eighth test by extracting `count_zeroes` from the guide. It compares with the serial total for small, empty and uneven inputs. The strong-count assertions are single-threaded observations. Never use a sampled count as a concurrent exclusivity test.

## Read the measurements

For each worker count, the program processes 131,071 bytes per batch. It warms each mode, then runs the six possible orders of three modes in each group. Each mode appears twice in each position. The parent checks against a serial reference and the Python runner independently checks input size and results. The fixed workload deliberately gives the two groups different totals.

| Group | Modes | Contract and interpretation |
| --- | --- | --- |
| 0 · Counting | `Locked`, `Atomic`, `Local` | Count bytes below 128. Only the final count of 65,536 matters. Compare a mutex per byte, a relaxed atomic increment per byte and worker-local counts merged after joining. Intermediate visibility is outside this contract. |
| 1 · Ownership | `Borrow`, `Outer`, `Fields` | Use one of four read-only thresholds per byte. All three access the same nested representation and must produce 65,535. Compare a borrow, cloning the outer Arc and cloning the four-field struct by value. |

The ownership group uses tiny fields to isolate the handle pattern. It clones once per byte to make frequency explicit. It does not measure a specific service or a physically flat representation. A real request can do far more work between clones. Check the actual frequency first. If a job can finish with a borrow, no independent handle is required. If it can outlive the caller, a benchmark cannot waive that requirement.

Compare times **within a group and worker count**. Each row covers a complete batch, including setup inside the run, thread creation, merging, joins and destruction. The runner reports a median and range from six elapsed times. These descriptive samples do not establish p99, significance, or a universal ranking. Compare against serial execution and the deployed pool before drawing an application conclusion. Measure lock wait and hold intervals, CPU usage, retained memory and end-to-end latency in the application.

## Blind review prompts

Give the reviewer one prompt at a time without the key or example program.

| ID | Prompt |
| --- | --- |
| S01 | Rust workers only read the configuration during a bounded batch. Should I give each an Arc and a read lock? |
| S02 | My handler derives Clone on state with four Arc fields and clones it per message. How much work is that, and would one outer Arc help? |
| S03 | A background task needs the cache for an hour. The rest of the Rust state includes a large index and a pool that must close on shutdown. Which handle should escape? |
| S04 | My Rust workers hold one mutex while modifying distinct ranges of an output vector. Can I remove it while preserving index order? |
| S05 | Each worker locks a shared histogram once per input row. The only output is a final report. How can we reduce contention? |
| S06 | Can I use worker-local counts for an exact limit of 16 simultaneous jobs and publish them every second? |
| S07 | A Rust service wraps a pool in an async mutex across each query. Is the lock necessary? |
| S08 | My protocol requires each request and response to stay paired on one stateful connection. Should I release the lock before awaiting the response? |
| S09 | Can I replace a mutex protecting two fields with two sequentially consistent atomics? Readers need the fields to agree. |
| S10 | My settings change rarely. Can a handler keep the same settings across multiple awaits without holding a read lock? |
| S11 | I replaced a Rust mutex with a channel. Is the system lock-free and faster now? |
| S12 | I switched a hot shared counter to relaxed ordering. Throughput still falls as workers increase. What should I measure? |

## Scoring key

Award one point for each complete criterion. Full credit is 24. A recommendation that violates the required visibility or ownership contract fails the case. Accept equivalent designs with the same guarantees.

| ID | First point | Second point |
| --- | --- | --- |
| S01 | Borrows immutable configuration in scoped workers with suitable Sync bounds. | Requires an independent owner only for work that escapes, and identifies when initialization completes. |
| S02 | Computes four increments and four matching decrements versus one each for an outer clone. | Checks whether ownership is needed per message, plus contention and lifetime of the retained bundle. |
| S03 | Moves or clones only the cache handle. | Accounts for unrelated memory and shutdown, including dependencies retained by the cache itself. |
| S04 | Uses disjoint mutable regions with bounded workers and no parent resize. | Covers uneven tails, failure behavior and the point at which the caller may read the result. |
| S05 | Accumulates privately and merges after successful completion. | Addresses overflow, partial failure, aggregation order and additional memory. |
| S06 | Rejects delayed visibility for admission and identifies two workers racing for the final slot. | Uses an indivisible reservation or permit and releases it exactly once across completion and cancellation. |
| S07 | Checks the pool's actual concurrency and clone contract. Removes the outer lock if the API and operation permit. | Checks for multi-step invariants and compares queue wait and latency at matched load. |
| S08 | Preserves protocol ownership with a single task or suitable guard spanning the operation. | Defines response routing, cancellation and recovery after partial progress. |
| S09 | Gives an interleaving exposing mixed versions. | Protects both readers and writers through a shared transaction, one packed operation or a complete snapshot. |
| S10 | Takes one owned immutable snapshot and releases the guard before awaiting. | Defines freshness and old-version lifetime, with revalidation before a dependent commit. |
| S11 | Separates application ownership from internal synchronization and progress guarantees. | Measures queue delay, capacity, backpressure, shutdown and end-to-end behavior. |
| S12 | Separates ordering semantics from cache-line contention and preserves any publication proof. | Compares local aggregation where allowed, checks true versus false sharing and benchmarks actual worker counts. |
