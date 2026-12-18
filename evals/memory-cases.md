# Memory allocation and performance exercises

Use the examples to study behavior and measurement. The last two sections contain independent review prompts and a scoring key. Keep the key and worked examples out of a blind review.

## Run the exercise

From the extracted package root, use Python 3.10+ and a native Rust 1.85+ compiler. The runner needs no external Rust crates. Set `RUSTC` to a compiler executable if needed. The Rust examples target a conventional 32-bit or 64-bit host with pointer-width atomics.

```sh
# Python-only structure and reporting checks
python3 scripts/test_memory.py --check-structure
python3 scripts/test_memory_report.py

# Run Rust correctness tests and compile both observation programs
python3 scripts/test_memory.py

# Also run the two optimized programs and save a new report
python3 scripts/test_memory.py --measure --save memory-run.json
```

The optional `--save` path must be new. Without it the runner prints a summary. For repeated independent processes, choose a distinct report path for each run. Record CPU model, power settings, background load and revision alongside the report. The generated JSON contains the compiler version, flags, platform, raw observations, summaries and any diagnostic notes. Keep the raw paired rows.

The runner compiles the [encoder and workload](memory/work.rs) and the exact reusable line visitor in [Text and I/O](../references/text-and-io.md) with its [four checks](memory/line_checks.rs). It runs 12 encoder tests and four line tests under two optimization settings, with overflow checks enabled in both. The tests cover exact output, empty and oversized frames, prior contents on error, spare capacity, reset boundaries, partial progress, zero-sized elements, CRLF, UTF-8 and consumer failure. They do not force allocator exhaustion.

The standalone [manifest](memory/Cargo.toml) supports `cargo test --manifest-path evals/memory/Cargo.toml --lib` for the 12 encoder tests. The four extracted line tests and paired report are specific to the Python runner. The package root has no Cargo manifest.

## What the experiment holds constant

Every frame has a four-byte little-endian count and two bytes per input word. A single batch owns one scratch slot for 32 frames. Each output is consumed before reset. Validation checks every byte against an independent construction before measurements. The workload table contains **calculated sizes**, with no assumed allocation counts or runtimes.

| Workload | Frames | Output bytes per batch | Largest encoded frame | Question |
| --- | --- | ---: | ---: | --- |
| `steady` | 32 × 64 words | 4,224 | 132 | Can scratch reuse avoid repeated work on typical requests? |
| `spike` | 16 small, one 65,536-word frame, 15 small | 135,168 | 131,076 | Does one burst leave excess capacity after the final small frame? |
| `above` | 32 × 2,048 words | 131,200 | 4,100 | What happens when every frame exceeds the retention limit by four bytes? |

Compare `fresh`, which drops the buffer after each frame, `keep`, which clears it and retains capacity for the batch, and `capped`, which releases buffers whose observed capacity exceeds 4,096 bytes. The cap applies after use. A frame can grow beyond it. These values demonstrate a boundary and carry no recommendation for production.

### Interpreting the two binaries

[Counts](memory/counts.rs) wraps the system allocator in its own single-threaded binary. It captures one observation per workload and policy. The time binary uses the same underlying allocator directly. Do not copy the observer into a library or use the instrumented binary for speed claims.

| Observation | Interpretation |
| --- | --- |
| `bytes` | Logical output bytes in one batch. |
| `max_capacity` | Largest capacity exposed by the one scratch vector during the batch. Temporary reallocations and other storage are outside this metric. |
| `retained` | Scratch capacity after the last reset immediately before the batch owner drops. The allocator snapshot ends after destruction. |
| `alloc`, `realloc`, `free` | Successful initial allocations including zeroed allocations, successful replacements, and explicit deallocations observed through this adapter. |
| `requested`, `released` | New request sizes and retired request sizes. Successful reallocation contributes the full new and old sizes respectively, including in-place growth. These columns cannot establish physical copies, maximum live heap or RSS. |

The counter window excludes input construction, correctness checking and printing. Other process activity can contaminate it. The counters use wrapping machine words, so a whole wrap within the interval would invalidate the result. Interpret anomalies using the underlying program. A zero count cannot prove an operation allocation-free under all builds.

[Time](memory/time.rs) warms up, then measures each of six policy orders twice per workload. Each sample includes encoding, consumption through `black_box`, reset and final scratch destruction. The program builds inputs outside this window. It times 1,024 batches per steady sample and 32 per spike or above sample. Repetition counts are illustrative. If timer resolution or machine noise dominates, adjust both the harness and report validation before collecting a new series.

- `elapsed_ns` covers all repeats. Divide by `repeats` for nanoseconds per batch. For throughput use `bytes_per_batch × repeats` divided by elapsed seconds.
- The runner summarizes 12 samples per pair with the median and first and third quartiles. It computes the median of the time changes paired against `fresh` in the same round. Negative values mean less elapsed time. The 108 timing rows describe this run. They are neither independent production trials nor individual latency percentiles.
- Compare which policy retains more capacity after the spike and which requests more bytes above the cutoff. Check whether the ranking changes with input distribution or worker count before choosing a policy. Measure complete application behavior separately.
- [Reporting tests](../scripts/test_memory_report.py) use deliberately synthetic records to verify units, pairing, incomplete rows, duplicate samples, inconsistent capacities, ordering and diagnostic flags. Their output carries no evidence of Rust speed or allocation volume.

## Review prompts

Give a reviewer one prompt at a time with the skill. Require a concrete recommendation, what behavior it preserves and the evidence still needed.

| ID | Request |
| --- | --- |
| M01 | My Rust service clears a 6 MiB byte vector on each of 24 workers. RSS stays high after traffic stops. Is it leaking? |
| M02 | On this target String is 24 bytes. A vector has 30 slots and three live strings with capacities 10, 20 and 80. How much buffer storage should I count? |
| M03 | Replace a byte vector of length 10 and capacity 20 with 45 encoded bytes. The old value must survive a returned error. How much should I reserve? |
| M04 | A Rust decoder has a u64 item count, 12 bytes per item and a four-byte header. Can I reserve from the count and depend on `try_reserve` to meet a 1 MiB budget? |
| M05 | My zero-sized element has a destructor. Why is `Vec::capacity` huge, and is the number of items effectively free? |
| M06 | Can I promise my Rust worker never allocates after preallocating a vector of 256 strings? |
| M07 | I cache a 40-byte view into an 80 MiB response. Would copying the view be wasteful? |
| M08 | We drop the last strong Arc. A weak observer remains. Compare a large inline array with a vector owning a separate buffer. |
| M09 | A pool discards buffers above 4 KiB. Most frames are 4,100 bytes, with rare large bursts. Is this a good threshold? |
| M10 | Would changing from `lines()` to `read_line` plus `trim_end` preserve the original Rust output while reusing storage? |
| M11 | A counter records a 64-byte allocation, a successful resize to 256 bytes at the same address and a final release. What should the report say? |
| M12 | I benchmark an encoder by passing its vector pointer to `black_box`. Can I conclude all writes happened? |
| M13 | A parser benchmark reads its input from disk, logs each record and compares debug with release. How can I measure just the algorithm change? |
| M14 | Requests are faster on average in batches of 500. Can I claim lower p99 under load? |
| M15 | One path takes 25% of total serial runtime. I doubled its speed. How much faster is the whole workload? |
| M16 | Should I use `zip` and `chunks_exact` to remove checks in a loop that rejects malformed input? |
| M17 | A small map is slow to scan after mass deletion. Should I switch hashers or use a list for all maps under 16 keys? |
| M18 | My workers update independent counters. Throughput worsens at eight cores. Should I weaken atomic ordering? |
| M19 | Do fat LTO, a single codegen unit, `panic = "abort"` and native CPU tuning always improve our shipped Rust library? |
| M20 | Sorting by an expensive key is slow. Can I use unstable sorting or cached keys and assume output stays identical? |

## Scoring key

Award one point for each complete criterion. Require both for a case to pass. Track memory (M01–M10) and measurement (M11–M20) separately, each out of 20. A claim of an unrun benchmark, a broken error contract or an unsound implementation fails the affected case. Equivalent solutions with the same guarantees are welcome.

| ID | First point | Second point |
| --- | --- | --- |
| M01 | Calculates 144 MiB if those are actual capacities and distinguishes retained scratch, live memory and current RSS. | Compares before, after drain and after a second burst. Proposes a measured idle limit and bounds active bytes separately. |
| M02 | Computes `30 × 24 + 10 + 20 + 80 = 830` bytes. | Avoids double counting the three inline handles. Separates owner, allocator overhead and process residency. |
| M03 | Requests 35 additional bytes while the current length is 10. Explains why subtracting capacity can under-reserve. | Checks limits, reserves before clearing and stages any remaining fallible work or provides rollback. |
| M04 | Checks conversions, multiplication, addition and the limit before allocation. The payload permits at most 87,381 items including this header. | Distinguishes requested output from over-allocation, input, other owners, allocator behavior and concurrent memory. |
| M05 | Explains `usize::MAX` capacity with no element buffer. | Accounts for item limits, logical length, work and destructor cost. |
| M06 | Covers slot capacity, inner text buffers, output growth and destruction or reuse of nested values. | Defines the exact scope including callbacks and errors. Verifies with a local bound and separately attributed observations. |
| M07 | Traces the real owner and lifetime extension, including any other users. | Compares an owned copy with a borrow on lifetime, memory and required independent identity. |
| M08 | Separates destruction of the inner value from the lifetime of the reference-counted allocation. | Recognizes that the vector's own buffer can drop earlier than storage occupied by inline data. |
| M09 | Identifies repeated release for common frames and distinguishes the peak from post-reset retention. | Tests small, near-threshold and spike distributions, accounting for workers and byte limits. |
| M10 | Preserves spaces, removes LF and optional preceding CR only, and keeps a bare final CR. | Clears the reused buffer, propagates I/O and UTF-8 failures, and accounts for line size and borrowed lifetime. |
| M11 | Reports one allocation, one reallocation, one free and 320 requested and 320 released bytes under this convention. | Separates request volume from copied bytes, lifetime peak and RSS. Explains that failure would preserve the old allocation. |
| M12 | Treats the barrier as best effort and observes meaningful output bytes. | Validates against a reference, controls inputs and checks surprising results against optimized code. |
| M13 | Uses equivalent optimized builds and inputs, moving unrelated I/O and logging outside the timed interval. | Repeats with balanced order, states setup and teardown scope, and checks end-to-end effects separately. |
| M14 | Rejects converting a batch average into request p99. | Collects sufficient individual latencies including waits at matched offered load, with timeouts, errors and throughput. |
| M15 | Computes `0.75 + 0.25 / 2 = 0.875` of original time. | Distinguishes a 12.5% time reduction from about 1.143× speedup under unchanged serial work. |
| M16 | Checks unequal lengths and leftover bytes explicitly. | Keeps the original failure behavior, tests boundaries and requires measurements before crediting removed checks. |
| M17 | Investigates sparse capacity and actual scan versus lookup work. | Compares shrinking, rebuilding or alternate representations on the real key distribution without assuming a universal crossover. |
| M18 | Distinguishes shared cache lines from synchronization and scheduling limits. | Preserves the ordering proof and compares local aggregation, sharding or padding against workload and memory effects. |
| M19 | Separates profile experiments, deployment CPU compatibility and changes to panic or FFI behavior. | Measures release runtime, size and build cost on the actual application and target. |
| M20 | Checks equal-key stability, tie handling and required order. | Compares repeated key computation with extra cached storage on representative data. |
