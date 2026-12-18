# Unsafe Rust and sound abstractions

State the invariant, identify who maintains it and justify each operation. For a foreign boundary also read [FFI contracts](ffi-contracts.md).

## Start with the public operation

1. **Describe the promised result.** State what a safe caller can do before, during and after the operation. Include partial progress on error, ownership after transfer and whether another thread or callback may observe the object.
2. **Look for a safe implementation.** Use `get`, `split_at_mut`, `copy_from_slice`, `copy_within`, `Vec::push`, `from_le_bytes`, `to_bits` or a standard synchronization primitive when it expresses the requirement. Require a specific reason to take on a manual memory contract.
3. **Name the facts that must hold.** For each fact, point to a check, type, constructor, source declaration, documented precondition or state transition. Look through helpers and safe methods that can change private state. A comment repeating “the pointer is valid” leaves the central question open.
4. **Check every exit.** Include errors, panic during construction, a callback that calls back into the object, cancellation, moves, partial destruction and forgotten guards. Keep a valid state visible at every point where control may leave the implementation.
5. **Choose the boundary.** If the implementation establishes every memory-safety condition for all safe inputs, offer a safe API. If a necessary fact can only be guaranteed by the caller, document it in `# Safety` and use `unsafe fn` at that boundary, or change the interface. State any missing evidence explicitly.
6. **Test the promise.** Use the smallest safe comparison model. Exercise boundary values, ownership transitions and cleanup. Only pass inputs allowed by the contract, including explicitly supported error cases. Never demonstrate an invalid contract by executing undefined behavior.

A concise review identifies the operation, precondition, evidence or missing fact, smallest defensible change and a regression check. Separate a wrong answer or a leak from a violation of the language's validity rules.

## Put obligations in the right place

| Construct | Who owes what |
| --- | --- |
| `unsafe fn` | Document the caller's obligations before entry, how long they last, and the effects on success and failure. |
| `unsafe { … }` | Explain in a nearby `// SAFETY:` comment why the specific operation's requirements hold here. Keep the block small enough to see the dependencies. |
| `unsafe trait` | Specify the additional guarantees every implementation must uphold for safe clients. Use this only when other unsafe code can depend on those guarantees for soundness. |
| `unsafe impl` | Justify the complete trait contract for every admitted generic argument, including sharing, teardown and panic paths. |
| `unsafe extern` block | The binding author verifies symbol, ABI, parameter and result types, target and library version. Separately specify call preconditions. |
| Unsafe attributes | Justify symbol uniqueness or the target's section constraints. Check the final linked artifact. |

Enable `#![deny(unsafe_op_in_unsafe_fn)]` where compatible with project policy. Use explicit blocks even inside unsafe functions. Enforce privacy around representation changes. Review all ways to construct, clone, reset, expose or destroy a value, including derived trait implementations. A private field alone cannot establish an invariant.

Safe trait methods can misbehave or panic. An arbitrary iterator can report an inaccurate `size_hint`. Use it as an allocation hint with appropriate limits. It cannot prove the number of initialized elements. Likewise, a safe comparison, hash function or callback cannot be trusted to preserve a memory-safety property unless your implementation enforces it independently.

## Pointer and reference decisions

Before forming a reference, show all of the following facts for the **entire** borrow, including when it crosses a callback or suspension point.

| Fact | What to identify |
| --- | --- |
| Origin and lifetime | The allocation or owner, its permitted accesses and the event that ends validity. Identify anything that could move, reallocate, release or invalidate the storage first. |
| Range | Distinguish elements from bytes. Check conversion, multiplication and addition before indexing. A slice spans one allocation with total bytes at most `isize::MAX` and no address wrap. Adjacent allocations remain separate. |
| Address | A reference must be non-null and suitably aligned, including empty slices and zero-sized elements. Check stricter conditions for the actual operation. |
| Initialization and validity | Each referenced T is initialized and valid. For raw data, validate integer tags, encodings and lengths before producing restricted Rust values. |
| Access | A shared view generally prohibits mutation during its lifetime outside `UnsafeCell`. For a mutable slice, keep unrelated access out for its lifetime. Account for reborrows, foreign aliases and concurrent access. |
| Ownership | A raw pointer conveys neither a deallocation right nor a drop obligation by itself. Name the resource owner and the permitted release operation. |

Use `&raw const` or `&raw mut` when a place must be addressed without first creating a Rust reference. For a possibly unaligned packed field, copy a Copy field by value or use a raw pointer with `read_unaligned` after proving the bytes hold a valid value. Avoid implicit borrows in formatting. Unaligned reads still require initialized, readable storage.

- **Arithmetic.** `add` and `offset` count elements. Establish the method's in-bounds requirements before calculating the pointer. A one-past pointer is not a readable element. Wrapping address arithmetic grants no permission to dereference the result.
- **Provenance.** Prefer retaining the original pointer and deriving the next one with pointer APIs. Where supported, `addr` inspects the address and `with_addr` or `map_addr` preserves the original pointer's provenance. Pointer/integer casts use the exposed-provenance model. An integer address cannot extend a lifetime, make a handle portable or resurrect an allocation. Exact aliasing rules continue to evolve. Rely on documented guarantees.
- **Nullability.** `NonNull<T>` guarantees non-nullness only. `NonNull::dangling()` can supply an aligned placeholder for an operation with zero byte extent when that operation permits it. Its address can coincide with a real object. Track initialization separately.
- **Raw to borrowed.** A return type `&'a T` derived solely from a raw pointer gives no relationship to a real owner. Bind the lifetime to a safe owner and prevent invalidation while the view lives. See [Lifetime design](lifetime-design.md).
- **Interior mutability.** A cast from a shared pointer to a mutable pointer gives no additional write authority. `UnsafeCell<T>` allows interior mutation of its contents. It does not relax unique-reference requirements or synchronize competing accesses. Use `Cell`, `RefCell`, a lock or atomics when appropriate.

## Initialization, moves and cleanup

Treat storage and live values separately. Keep the exact set of initialized elements in a count or another representation that survives every early exit.

| Transition | Required reasoning |
| --- | --- |
| Allocate storage | Use `MaybeUninit<T>`, `Vec::spare_capacity_mut` or a fully initialized buffer. The all-zero pattern must be valid for every field before constructing a zeroed T. |
| Initialize one slot | Write to a free slot with `MaybeUninit::write` or an appropriate raw write. A raw write skips destruction of any previous contents. Do not first form a reference to an uninitialized T. |
| Publish a prefix | Verify capacity and actual initialized count. Update length only after initialization and before another fallible operation. Keep ownership of any still-unpublished resources clear. |
| Read or move out | `ptr::read` and `assume_init_read` copy the representation even for non-Copy types. Transfer the logical ownership once. The old location must no longer be reachable as a second live owner. |
| Drop or reuse | Remove the slot from the live set before invoking destructors that could panic. Destroy each remaining owned element once on ordinary cleanup. Keep the representation sound during unwinding. |

`MaybeUninit<T>` can itself be safely borrowed. Its contents cannot be borrowed as T before initialization. Use `assume_init` only when all required fields are initialized and the value is valid, including any ownership invariants. Padding may remain uninitialized. Dropping a `MaybeUninit<T>` does not run T's destructor.

### Worked example — fixed inline storage

[Prefix](../evals/unsafe-ffi/prefix.rs) stores an initialized prefix in an array of slots. Read its implementation together with the tests.

- `push` obtains a free slot, writes the element and then increments length. At capacity, it returns the original element.
- `pop` shortens the live prefix first and moves from its old last slot exactly once. Reusing the slot cannot drop its stale representation.
- `as_slice` exposes only initialized elements tied to a borrow of the owner. Its array gives alignment even when capacity is zero. Zero-sized elements still have logical counts and may require destruction.
- The destructor removes an element before dropping it. If that drop panics, the remaining slots may leak. No already-removed value is dropped again. The tests distinguish ordinary cleanup from unwinding before destruction.

For raw heap storage, compute layout with checked operations such as `Layout::array`. Match the exact allocator and layout for deallocation. Treat zero-sized allocations according to the allocator's contract. `Vec::from_raw_parts` needs ownership, correct allocation layout and capacity, a valid initialized prefix and the correct allocator. A pointer and length alone are insufficient.

## Panic, cancellation and skipped destructors

- Establish the next valid state before calling user code, allocating, formatting or awaiting. A cleanup guard can track a partially initialized region through unwinding. Check whether a caller could forget or move that guard.
- Safe code can skip destruction with `mem::forget`, leaked ownership or reference cycles. A forgotten public guard may leak or delay progress, but cannot leave a future safe operation accessing freed storage. Never rely on poisoning for soundness.
- Prefer normal field order, smaller scopes and `Option::take` to manual destruction. `ManuallyDrop<T>` has the validity rules of T, so it cannot stand in for uninitialized storage. Review moves, safe accessors and derived traits after any manual drop. Avoid representing a publicly movable, already-destroyed owner this way.
- Keep allocation hooks free of unwinding and operations that might recursively allocate. Logging, formatting, locks and thread-local teardown all require scrutiny. Prefer an external profiler for allocation measurements.

## Type layout, traits and embedded targets

Use explicit decoding, `from_bits` or checked conversions in place of `transmute`. For a bit reinterpretation establish equal size, validity at both ends, how padding is treated, provenance, later alignment requirements and who destroys any resources. Equal size alone cannot prove compatibility. See [FFI representations](ffi-contracts.md) for native records, nullable pointers and field offsets.

For raw-pointer owners check variance, logical ownership and auto traits separately. `NonNull<T>` is covariant in T. A representation that permits writes may need invariance. Choose `PhantomData` to model the actual relationship. It supplies neither memory nor synchronization. Prove `Send` by following ownership and final destruction to another thread. Prove `Sync` by considering every operation available through simultaneous shared references. Check the role of each generic parameter. Prefer automatic derivation. For shared guards and atomics see [Locks and lifetimes](locks-and-lifetimes.md) and [Atomic protocols](atomic-protocols.md).

For `no_std` and freestanding targets, inspect the target ABI, startup runtime, available atomics, allocation support and panic strategy. A library should leave the final panic handler to the application or its runtime. Prefer immutable statics with synchronized interior access. Rust 2024 denies references to `static mut` by default. A raw address avoids implicit reference formation but leaves synchronization and lifetime obligations with the implementation. For hardware I/O use the platform's documented types, width, address and volatile-access contract. Volatile operations do not provide inter-thread synchronization.

## Verification

Run the crate's normal tests, exercise zero length, exact capacity, early exits and destruction, then check the pure Rust paths under Miri where supported. Compare against a simple safe model. Keep actual foreign calls in a separate native test that includes the real header. Report the exact target, compiler, modes run and remaining assumptions. A clean run covers the paths executed. See the [exercises and commands](../evals/unsafe-cases.md).
