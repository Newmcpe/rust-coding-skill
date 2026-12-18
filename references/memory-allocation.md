# Memory allocation and retention

Trace the owner, the size in bytes and the last use of each buffer. Separate allocation frequency from the amount of memory kept live.

## Start with the symptom

| Observation | Evidence to collect first | Candidate change to test |
| --- | --- | --- |
| Many small allocations per operation | Count requests by call site, size class and phase. Check nested fields and temporaries. | Borrow a view, move an existing owner, reuse scratch or write directly into the destination. |
| Peak memory during a conversion | Identify which inputs, outputs, temporary copies and old buffers coexist. | Convert in chunks, move fields or release a completed stage earlier. Preserve error and ordering behavior. |
| High memory after a burst | Compare live object counts, capacities, strong and weak owners, queues and idle workers before, during and after drain. | Bound retention per worker or evict based on bytes and age. Test a second burst. |
| Resident memory stays high after drops | Compare current residency with live allocations, allocator caches, fragmentation, thread stacks and mapped files. Check whether the graph shows a historical high-water mark. | Verify actual ownership and release before changing allocator settings. |
| Memory rises with concurrency | Account for every worker, active request, pending job, buffered result and replica. | Limit simultaneous bytes and queue depth. Check throughput and wait time under backpressure. |
| Large stack frame or suspended future | Measure target layout, recursion depth, stack allowance, and state held across suspension. | Reduce live scope, stream work or introduce indirection after measuring the cost. |

A high allocation rate can coexist with a small live heap. A single long-lived buffer can dominate retained memory with very few allocation calls. Identify which one matters before recommending a change.

## Account for distinct storage

- `size_of::<T>()` measures inline size including alignment padding between array elements. `size_of_val` on a slice measures its elements. Neither walks the graph of owned pointers. `Sized` means compile-time-known size. It does not specify a storage region.
- A `Vec<T>` has a handle, storage for up to `capacity()` elements and `len()` initialized elements. Use checked multiplication by `size_of::<T>()` for the element storage estimate. Count buffers owned by live elements separately. Spare slots own no initialized T. A `String` reports length and capacity in UTF-8 bytes.
- Example on a target where `size_of::<String>() == 24`. With an outer `Vec<String>` capacity of 100 and two live strings of capacities 80 and 120, the buffers account for `100 × 24 + 80 + 120 = 2,600` bytes. The outer handle, allocator overhead and any other owners are outside that estimate. Do not count the two inline string handles a second time.
- For a zero-sized T, `Vec<T>` reports `usize::MAX` capacity without element storage. Track logical length and any destruction work. Check element-count limits independently of byte limits. For raw layouts, use `Layout::array::<T>` and obey the allocator's size and alignment contract.
- Count shared allocations once. `Arc::clone` increments a strong count. It can keep a large object alive and add contention. The last strong drop destroys T, while a remaining `Weak` keeps the backing allocation alive. Contrast a large inline T with a T that owns a separate vector buffer released by its destructor. Account for other strong owners and reference cycles.
- Estimate worst-case overlap. If 32 idle workers can each retain an 8 MiB scratch buffer, that allows 256 MiB of idle capacity alone. Active work, queues, shared state and allocator overhead are additional. Use checked arithmetic and avoid adding mutually exclusive maxima as if they were measured peaks.

For diagnosis, record the units and whether the number is a logical length, reserved capacity, requested bytes, live heap estimate, allocator-reserved memory or current resident set size (RSS). A capacity sum is a model. Compare it with allocator and process observations from the same interval.

## Make growth and failure explicit

1. **Validate units and limits.** Convert wire counts with `try_from`. Check multiplication by element width, headers, alignment and addition to existing length. Use a logical item limit for zero-sized or tiny records. Bound expansion before materializing output. For text transformations check the encoded byte length.
2. **Choose append or replacement.** `reserve(k)` and `try_reserve(k)` ask for room for at least k more elements relative to the **current length**. For appending k elements, pass k. For a replacement with final length n and old length m, pass `n.saturating_sub(m)` while keeping the old data intact. Saturation is intentional here because a shorter replacement needs no extra capacity.
3. **Choose a growth policy.** `with_capacity(n)` starts with length zero. `reserve` may round up for future growth. The `_exact` forms avoid deliberate speculative growth by the collection, but the allocator can supply more. Repeated exact reservation before each push can cause repeated growth. No fixed doubling factor or physical copy count is guaranteed.
4. **Select the failure contract.** `try_reserve` and `try_reserve_exact` return a `TryReserveError` on capacity overflow or reported allocation failure. Preserve that error where useful. Check the allocator's failure policy, nested allocations, formatting and later pushes. One successful reservation covers only that storage and requested size. A full process can still abort or be terminated under memory pressure.
5. **Commit at the right time.** If previous bytes must survive rejection, complete every fallible step before clearing or publishing. For a fallible producer choose a rollback plan, a temporary owner or documented partial progress. Buffering the full replacement can double live memory. Streaming changes what callers can observe after an error.
6. **Initialize exactly what readers see.** Ordinary `Read::read` takes an initialized mutable byte slice. Give it a real length and use only the returned prefix. For raw writes to spare capacity see [Unsafe Rust](unsafe-ffi.md) and [FFI contracts](ffi-contracts.md). Never turn unused capacity into readable values by changing length alone.

**Worked replacement.** A buffer with length 9 and capacity 16 needs to hold 24 replacement bytes. Request 15 additional bytes before clearing. Asking for 8 would request space for just 17 bytes. If the check or reservation fails, the original nine bytes remain readable. The [encoder](../evals/memory/work.rs) checks a four-byte count and two bytes per word, reserves before mutation and uses bounded pushes after that point. The tests exercise exact and rejected sizes without requesting enormous allocations.

A maximum encoded size limits the application payload. It cannot alone enforce an allocator or process budget. If the storage limit must be strict, consider a caller-provided slice with a checked cursor, a fixed-capacity representation or admission based on reserved blocks. Include the input, output and every simultaneous owner.

## Choose a representation from the lifetime

| Need | Starting point | Tradeoff to verify |
| --- | --- | --- |
| Temporary access | `&[T]`, `&str`, a short iterator or a writer | A small view can keep an entire backing object live. A small owned copy can save memory if the large owner can then drop. |
| Independent result | Move the existing `Vec` or `String` if possible. Use `clone_from` when replacing like-owned data where appropriate. | Check whether reuse is supported by this implementation and whether cloning recursively duplicates fields. |
| Mostly unchanged data | `Cow<'a, str>` or another borrow-or-own representation | Measure the proportion of borrowed results, conversion on mutation and how long the input stays live. |
| Known capacity or small common case | An array, fixed-capacity container or small inline buffer | Inline storage lives wherever the parent lives. Include per-instance size, move cost, overflow policy and the distribution of spills. |
| Frozen sequence | `Box<[T]>` or `Box<str>` | Converting an overallocated owner may resize or copy. Compare layout on the target and confirm no later growth is needed. |
| Shared immutable object | `Rc` on one thread or `Arc` when thread sharing is needed | Cloning shares lifetime and identity. Copy-on-write can copy the payload. `Arc::make_mut` can also dissociate weak pointers. |
| Many values with a shared end of life | Arena, slab or owned batch | Check peak reserved chunks, reset frequency, stale handles and whether each element's destructor runs. See [Arena graphs](arena-graphs.md). |
| Repeated text or binary output | Reuse a `String` or `Vec<u8>`, or write to a buffered sink | Define the flush point, partial output on error, text delimiter behavior and the idle capacity limit. |

`Box<T>` can reduce the inline size of its parent at the cost of indirection and usually an allocation. Moving a Box moves its handle. A large value passed to `Box::new` can still require temporary storage during construction. For large inputs, construct incrementally or use a safe constructor that meets the stack budget. For large futures, inspect state across each `.await` and measure `size_of_val` on the concrete future before type erasure.

## Bound reuse after bursts

`Vec::clear` drops live elements and retains the vector's own capacity. Clearing a `Vec<String>` therefore releases the owned string values while retaining the outer slots. Clearing a `String` keeps its byte buffer. Neither operation guarantees erasure of the old bytes. A `Vec` can also retain capacity after truncation or filtering.

- Compare a fresh buffer for every request, reuse within a bounded scope, and replacement with an empty buffer after an oversized request. Base retention decisions on observed capacity. Apply the policy on errors and cancellation as well as success.
- `shrink_to_fit` requests a smaller allocation and may leave spare capacity. `shrink_to` provides a lower bound when shrinking. Neither guarantees a decrease in RSS. Frequent shrink and regrow cycles can increase latency.
- Limit both pool entry count and retained bytes. Count checked-out buffers too. A pool per thread multiplies the idle budget. Consider hysteresis or a separate large-request path if work often lands just above the cutoff.
- Inspect maps after large deletions. The current standard `HashMap` can visit empty buckets during full iteration. Sparse capacity can affect both memory and scan time. Preserve lookup behavior, order requirements and the key policy when testing alternatives.

The [three-policy exercise](../evals/memory-cases.md) uses a 4 KiB cutoff as a test variable. Its largest legal output is 131,076 bytes. The capped policy can still allocate that much for current work. It bounds retained scratch after reset.

## Verify the claim you intend to make

For a request to eliminate allocation, name the exact scope. Distinguish construction, first use, steady state, error formatting and destruction. Check child elements, callbacks, logging and conversions. A pre-sized vector and bounded single-element pushes establish a useful local guarantee. They say nothing about allocations in element construction or neighbors.

Use an allocation profiler to attribute requests to call sites and lifetimes. If the project needs a counting allocator, keep it isolated. Preserve allocator identity, layout, alignment, zeroing and failure behavior. A successful reallocation replaces the old allocation even when the address stays equal. On failure the original allocation remains owned. Never allocate, log or unwind from an instrumentation hook. Treat observations as build-specific evidence. Optimizations may remove or relocate allocations.

For an allocator comparison keep the same target, allocator boundary, workload phases and worker count. Compare throughput, tail latency, memory after drain and startup in separate repeated processes. Include native allocations and matching release functions in the inventory. See [Performance](performance.md) for experimental design and [source notes](../BOOKS.md) for the documented contracts.
