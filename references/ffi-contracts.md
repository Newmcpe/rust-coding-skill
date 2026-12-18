# Rust and foreign interfaces

Check the exact native declaration, who owns each resource and when the last foreign access can finish. Record the target and library version.

## Specify the boundary first

Find the header used to compile the linked library, its build options, version and documentation. Identify the caller, callee and direction of every callback. For a Rust export, provide the matching header and document its argument rules for C callers. When a contract is missing, say what fact is needed and what code can safely be written without it. A status check alone cannot justify a safe Rust wrapper.

For each operation record these facts in the review or binding docs.

| Question | Required evidence |
| --- | --- |
| What is called? | Symbol, calling convention, target triple, compiler ABI, link mode, packing and configuration macros. |
| What goes in? | Null rules, layout, length units and maximum, readable bytes, aliasing and whether the callee writes or retains anything. |
| What comes out? | Status values, initialized fields and owned resources on each result, who frees them and whether failure leaves the old value intact. |
| What remains valid? | Parent object, next invalidating operation, callback lifetime, thread and reentrancy rules, shutdown and unload order. |
| How can it exit? | Ordinary errors, partial progress, panics, exceptions, cancellation and availability of a drain or join operation. |

Keep the raw declarations in a small private module or a separate bindings crate if multiple clients share them. Expose domain types and checked results to Rust clients. Keep any irreducible caller obligation on an explicitly unsafe function with a usable `# Safety` section. For local pointer and initialization rules see [Unsafe Rust](unsafe-ffi.md).

## Declarations, exports and linking

- **Importing.** In edition 2024 write `unsafe extern "C" { … }`. The author of the declarations must verify their accuracy against the actual library. Functions in the block default to unsafe. Use a `safe fn` declaration there only if every possible safe Rust call satisfies the native requirements, including unusual scalar values and global or thread prerequisites. Keep mutable foreign state behind an access protocol.
- **Exporting.** `pub` controls Rust visibility. `extern "C"` selects a calling convention. A stable exported name additionally needs a naming mechanism such as `#[unsafe(no_mangle)]` or `#[unsafe(export_name = "…")]` in Rust 2024. Reserve a unique symbol, document the reason and check the final library. A function with unchecked raw-pointer obligations is also an `unsafe extern "C" fn`. Use explicit unsafe blocks for the individual operations.
- **Selecting the ABI.** Match the documented convention, including `"system"` where the platform API specifies it. `#[link_name = "…"]` can map an imported item to another symbol. Check native library search paths, link order, dependent runtimes, target features and whether the program loads the same version it built against. Validate any `#[unsafe(link_section = "…")]` against the target's linker and memory requirements.
- **Generating bindings.** Generate Rust declarations from the configured C header or generate the C header from the Rust API. Pin generator inputs and compare regenerated output when the header, features or target change. Compile a native client against the resulting header. Generated declarations cannot supply missing transfer, invalidation or thread rules.
- **C++.** Prefer a small C-compatible surface with C linkage, fixed-width scalars, C records and opaque handles. Pair construction and destruction in the same library. Keep class layout, exceptions, overloaded names, STL values and runtime-specific allocators inside C++. Use a maintained bridge where it explicitly supports the needed types and lifetimes.

## Representations

| Native meaning | Boundary type and validation |
| --- | --- |
| Fixed-width integers, C integers and sizes | Map widths and signedness exactly, using `core::ffi` aliases for C integer types. Check target mappings for `long`, `char`, `size_t` and calling conventions. Use checked conversions before narrowing or interpreting a negative result as a length. |
| Integer code, flag or boolean encoded as a byte | Accept the declared integer first. Match known tags and validate reserved bits before constructing a Rust enum or bool. Decide whether unknown codes are rejected or preserved. Receiving an invalid Rust value and then checking it is too late. |
| C record | Use `#[repr(C)]` and compatible fields. Give nested records their own appropriate representation. Verify size, alignment and offsets. Account for packing and target flags. Avoid references to unaligned fields. |
| One-field wrapper | Use `#[repr(transparent)]` only under its rules. At most one field may have nonzero size or alignment greater than one. Other fields must have size zero and alignment one. Validate any semantic restriction on the inner value. |
| Pointer to optional data | Use a raw pointer with a documented null branch at the boundary. `Option<*mut T>` has no general promise of C pointer layout. A non-null pointer still needs validation and an owner. |
| Nullable callback | Use `Option<unsafe extern "C" fn(…) -> …>` for a nullable C function pointer with caller obligations, matching the exact ABI and signature. Pass a separate context pointer. A Rust closure or trait object has a different representation. |
| Counted buffer | Pass a pointer and a separately specified count. Keep `Vec`, slices, `String`, `CStr`, `Result` and Rust trait objects inside Rust. |
| Opaque object | Keep a distinct opaque pointer type per handle kind. Use a private Rust owner to validate acquisition, track parents and call the matching release function. Never construct or inspect an unknown pointee by value. |

Native layout and serialized data have independent specifications. Padding can remain uninitialized and can change on a move. Decode file or wire fields explicitly with their byte order. Do not copy padding into a byte protocol or use it for equality. In the [sample header](../evals/unsafe-ffi/frame.h) a seven-byte record becomes a native struct whose size depends on the target.

## Calling with borrowed memory

1. Establish whether the count refers to bytes, elements or capacity including a terminator. Check signed conversions, `count.checked_mul(size_of::<T>())`, byte limits and any offset arithmetic. A slice cannot exceed `isize::MAX` bytes or wrap the address space.
2. Follow the specific null policy. If `(NULL, 0)` denotes an empty span, use `&[]` in that branch. If the API uses null for absence, preserve that distinction. Reject a null nonempty range before access. Both slice constructors require a non-null aligned base even for zero length.
3. Before forming a slice prove alignment, one live allocation and a fully initialized range of valid elements. Establish that mutation is excluded for a shared slice except for appropriate interior mutability. For a mutable slice exclude competing reads and writes for the whole borrow. No combination of null checks and size arithmetic validates an arbitrary address.
4. Tie the borrow to the storage owner and the next invalidating operation. If a library overwrites a view on its next call, prevent that call while borrowed or copy before it. If other handles or callbacks can invalidate the view, a lifetime tied to one Rust handle alone may be insufficient.
5. For overlapping input and output, follow the native contract. Avoid simultaneous Rust references that conflict. A library allowing overlap may need a temporary copy or a carefully specified raw operation. A raw pointer from a `Vec` stops being usable after its storage is freed or reallocated.

The export [rcs_count](../evals/unsafe-ffi/bridge.rs) explicitly accepts null for empty input, rejects oversized lengths before any read and updates its output only on success. Its caller still owes live, disjoint storage for accepted ranges.

## Output parameters and partial success

Choose storage according to what the native function **reads before writing** and what every return value guarantees.

| Callee behavior | Wrapper behavior |
| --- | --- |
| Writes every required field on success, never reads initial contents | Allocate `MaybeUninit<Raw>`, pass `as_mut_ptr()` and inspect status first. On success establish field validity before `assume_init`. Prefer a raw record with integer fields for uncertain domain values. |
| Reads size, version or input fields | Supply a fully valid initializer or the library's construction function. Check all required fields. Zero initialization is appropriate only with an explicit guarantee for that type and protocol. |
| Writes a prefix, possibly on error | Obtain the documented initialized count or field mask per status. Preserve or destroy just those values via the matching operation. Never read an unspecified count, create a complete T from a subset of fields or free an untouched slot. |
| Returns a handle even on some errors | Decide ownership separately for every status. Establish a cleanup owner before later fallible conversions. Clean up the acquired handle when validation fails. |
| Fills spare capacity | Reserve first and pass the actual available count, with correct units. The callee must bound its writes and leave a valid initialized prefix of known length. Check the returned count and total length before publishing it. |

For a vector with old length `n` and a documented appended count `k`, require `k <= capacity - n`. Only publish `n + k` after the values are valid. A check after return cannot undo an out-of-range write. Prefer an initialized byte buffer or a temporary native owner when the producer cannot establish the necessary guarantees. A fallible Rust producer can usually `push` each produced value directly and let the vector track cleanup.

[decode_with](../evals/unsafe-ffi/bridge.rs) permits a decoder with documented memory behavior. A generic function pointer alone cannot prove that behavior. The [safe adapter](../evals/unsafe-ffi/native.rs) supplies a particular known decoder. Success makes its integer fields readable. Rust then accepts only kinds 0 and 1 and flag bits 0 and 1. Errors preserve unknown statuses without reading uninitialized storage.

## Strings, ownership and handles

- For a borrowed C string, prove a non-null pointer, a readable NUL terminator within the same allocation, a total range within the documented size limit, and immutability for the borrow. Use `CStr::from_ptr` only after establishing these facts. If a bound is available, prefer a valid byte slice and `CStr::from_bytes_until_nul` or `from_bytes_with_nul` as appropriate. Decide whether to reject invalid UTF-8, preserve bytes or display lossily.
- For a temporary input, keep the `CString` variable alive through the last access. `CString::new` rejects interior NULs. `as_ptr` lends read-only storage. If the library retains it, store the owner for the entire registration or use a documented copying call.
- For ownership transfer, name **one** release function. `CString::from_raw` can take back the original `CString::into_raw` pointer once, with its string length unchanged. Foreign allocations require their matching foreign release. A Rust export can provide a destructor that consumes its own returned pointer. Pair `Box::into_raw` with compatible `Box::from_raw` exactly once, after all borrows end. Do not infer a `Vec` allocator, layout or capacity from a foreign buffer.
- Preserve parent and child order. A borrowed child must be invalidated or released before the parent operation that invalidates it. If a parent must outlive a child even when that child is forgotten, give the child a real ownership share or redesign the binding. A lifetime marker alone cannot force `Drop`.
- Treat fallible close as an explicit operation. Follow the documented rule for whether failure consumes the handle. Preserve a still-live owner on retryable failure. Ensure automatic cleanup cannot release a resource twice. For thread-affine objects, check creation, calls, callbacks and **final destruction**. Do not add `Send` or `Sync` solely because a pointer fits in a word or sits inside a mutex.

### Worked ownership transfer

The [snapshot exports](../evals/unsafe-ffi/bridge.rs) transfer a boxed Rust object to an opaque C handle. The [C client](../evals/unsafe-ffi/caller.c) borrows the handle to read a value, then passes the address of the owning slot back to Rust for release. Rust clears the slot before reconstructing and dropping the original box. A second release through that cleared slot is a documented no-op. Clearing one slot does not invalidate copies mechanically. The caller must end all other uses before releasing the owner. Never test a second release through a stale copy.

## Callbacks and shutdown

**Synchronous visitor.** A stack context can work when the library finishes all accesses before returning and never retains or publishes the pointer. To form `&mut State` per invocation, exclude overlapping and recursive access and leave the context untouched by the initiating Rust code during the call. Check callback thread, early stop, empty input, null callbacks and what happens on error. [visit_bytes](../evals/unsafe-ffi/native.rs) relies on exactly these promises from [frame.c](../evals/unsafe-ffi/frame.c).

**Retained registration.** A registration needs a live context, its dependencies and the callback code until the final possible access. Track the following sequence for success, partial registration failure and cancellation.

1. Initialize a stable owned context before registration. Registration itself may call back. Define who owns it on every result. An outstanding registration must remain sound if safe code forgets its Rust handle.
2. Specify who admits new callbacks and whether they can overlap or re-enter. Use synchronization or message passing when required. Never fabricate simultaneous exclusive references. Avoid holding a lock across foreign code that may call back.
3. Stop admission. Determine whether an already queued or dispatched invocation can still start. A counter incremented inside the callback misses the interval between a dispatcher acquiring the raw pointer and entering Rust.
4. Obtain a documented drain, join, final acknowledgement or equivalent ownership guarantee covering queued **and** running calls. Avoid waiting for the current callback to finish from inside itself. Route shutdown to another owner if necessary.
5. Only then reclaim the context, release dependent resources and permit unloading the library. If shutdown fails, retain ownership for retry or keep all needed resources alive. When no safe completion guarantee exists, change the protocol or leave that obligation explicit. A destructor that simply calls `stop` and frees the pointer is insufficient.

**Event-loop example.** A UI thread can deadlock by waiting for an event that only its own loop can process, even outside a callback. Stop submissions, return control to the loop and defer release to the final completion. The [single-thread model](../evals/unsafe-ffi/dispatch.rs) reserves an ownership share before each event is queued. A pending event can run after stop or be cancelled. The context drops on the loop thread after the last reservation and registration share are gone. This model assumes the dispatcher participates in ownership and cannot prove that a foreign library follows the same protocol.

A heap address or `Arc` alone does not close the gap. A raw pointer cannot safely gain a new strong reference after the last owner may have gone away. Arrange for the dispatcher to reserve ownership **before** handing work off, or for the registration to keep a strong owner through the drain. See [Locks and lifetimes](locks-and-lifetimes.md).

## Panics and exceptions

| Boundary event | Consequence and design |
| --- | --- |
| Rust panic reaches a non-unwinding ABI such as ordinary `extern "C"` | The process aborts. Design ordinary failures as status returns. If recovery is required and unwinding is enabled, contain the Rust panic inside Rust before it reaches that boundary. |
| Foreign exception enters Rust through a non-unwinding ABI | Undefined behavior. Catch exceptions inside a C++ adapter before returning to Rust. A `noexcept` declaration alone terminates on an escaping exception and cannot translate it into an error. |
| Rust compiled with `panic = "abort"` | A panic aborts immediately. `catch_unwind` cannot recover it. Check the final build profile. |
| Intentional cross-language unwinding | Use a compatible unwinding ABI such as `"C-unwind"` at every relevant boundary. Verify target support, runtime compatibility, cleanup and native frames before relying on it. Prefer status translation when the stack contract is unknown. |

`catch_unwind` handles unwinding Rust panics. It is not a reliable foreign exception handler. Establish invariants on both success and panic, including output commitment and callback state. Audit any `AssertUnwindSafe` claim. Even dropping the panic payload can panic. Define a containment or termination policy that does not let a second panic escape. Check callbacks as well as top-level exports.

## Verification to report

Compile a test against the actual header and library using matching target settings. Check the size, alignment and field offsets of shared records before exchanging them. Exercise known values in both directions, including exact limits, specified failures, ownership release and callback shutdown. Match debug and release panic strategies to the supported builds. Repeat for each supported target and packing configuration.

Report which of the Rust-only, native-only, linked and Miri checks ran. Label any stand-in. The [exercise suite](../evals/unsafe-cases.md) separates these checks. For official contracts and edition differences, see [source notes](../BOOKS.md).
