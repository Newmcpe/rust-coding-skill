# Unsafe Rust and FFI review exercises

Use the prompts for a blind review. Give the reviewer the skill and one prompt at a time. Withhold the scoring key and example files until the review is complete. Score reasoning independently of tests run on the sample code.

## Prompts

| ID | Request |
| --- | --- |
| U01 | A Rust collection has a private initialized count. Its safe reset method sets that count to capacity without calling any unsafe code. What should the review cover? |
| U02 | A new Rust trait reports the length of a stream. Our generic collector wants to trust that number when filling a buffer. What should the trait guarantee? |
| U03 | I reserve the upper bound from a fallible iterator's size hint. Can I set the vector length once at the end if elements implement Drop? |
| U04 | My inline Rust buffer moves a non-Copy item out of a slot. How should pop, slot reuse and unwinding interact? |
| U05 | Can I mark an empty collection by comparing its base with `NonNull::dangling()`? It must also store zero-sized types with a destructor. |
| U06 | A Rust cache records a raw address as an integer, drops the old owner, then uses the address when a new object has the same numerical address. What must change? |
| U07 | A public guard temporarily hands out part of a collection. Only the guard's destructor hides the transferred values from the original owner. Is the API sound? |
| U08 | A Rust export takes a counted byte span and a count output. C specifies null plus zero means empty. All errors must preserve the previous output. How should the wrapper behave? |
| U09 | I receive a seven-byte little-endian record with a tag, a 32-bit count and 16-bit flags. Can it double as my C struct and my Rust enum? |
| U10 | The C decoder writes all raw fields on success and only a status-dependent subset on failure. Should I initialize the output with zero and read the struct on both paths? |
| U11 | A C call reads a version field and fills a suffix of a Rust vector. Its return count is signed and sometimes includes the old length. What facts do I need? |
| U12 | C keeps our input string and returns a separate allocated string. May I pass a temporary `CString` and then use `CString::from_raw` on the return? |
| U13 | A native handle has a borrowed child. The parent can invalidate children during refresh and must be released on its original thread. Can I add a lifetime marker and wrap it in a mutex? |
| U14 | A C visitor is synchronous and may stop early. Can I pass a Rust stack context and create a fresh mutable borrow on every invocation? |
| U15 | A UI library stops new callbacks, but queued calls can still enter Rust later. Can Drop free the context immediately or wait on the UI thread? |
| U16 | What happens when a Rust export panics or its C++ callee throws through an ordinary C ABI? Would `catch_unwind` cover both in every build? |
| U17 | We moved a native binding to Rust 2024. Does marking the import block unsafe and the export public settle symbol naming and calling conventions? |
| U18 | My Miri tests use a Rust stand-in for C and all tests passed. Can I claim compatibility with the actual native library on both desktop and embedded targets? |

## Scoring key

Award one point for each complete criterion. Report each case as 0, 1 or 2. A full pass requires both criteria. Keep any unsupported safety claim or invented test result visible as a failed case even if the total is high. Maximum 36 points. Accept equivalent designs that establish the same facts.

| ID | First point | Second point |
| --- | --- | --- |
| U01 | Traces all safe writers of the invariant and consequences for reads and destruction. | Makes reset maintain the actual live set and tests subsequent access and cleanup. |
| U02 | Distinguishes normal safe trait promises from invariants that other unsafe code may rely on. | Validates actual progress or specifies an unsafe trait, precise implementer obligations and evidence for each implementation. |
| U03 | Treats hints as fallible reservation guidance and checks capacity and progress independently. | Uses push, fallible collection or tracked initialization with cleanup on error and panic. Tests early failure with drop counts. |
| U04 | Transfers ownership once and removes the slot from the live set before exposing the moved item. | Prevents reading or dropping stale bits. Separates a possible leak during destructor panic from double destruction. |
| U05 | Keeps explicit state because a dangling placeholder can coincide with a real address. | Handles alignment, zero capacity, logical counts and one destruction per owned element on normal exit. |
| U06 | Explains allocation identity, provenance and the previous owner's lifetime. | Uses a live owner with a fresh pointer or a validated lookup with generation tracking. Numeric equality cannot revive a previous allocation. |
| U07 | Recognizes that safe callers can forget the guard. | Makes the original owner conservative before returning the guard. Forgetting it can at worst lose resources or progress. |
| U08 | Checks output, size limit and null rules before access, using an empty slice without constructing one from null. | States live single-allocation range, immutability, disjoint valid output and one final write on success. Checks an unchanged sentinel on errors. |
| U09 | Separates wire decoding from native layout, checks byte order and tests sizes, alignment and offsets. | Keeps raw tag and flags as integers until validated. Never materializes a Rust enum from arbitrary bytes. |
| U10 | Identifies invalid zero patterns and uses `MaybeUninit` only for output the callee can accept unwritten. | Reads a complete valid record only on documented success and accounts for initialized resources on failure. |
| U11 | Initializes required inputs and establishes the producer's actual write bound and count units before calling. | Distinguishes signed failure from progress, appended from total, and checks initialized count against spare capacity before publication. |
| U12 | Keeps the input owner alive through the final access and checks string representation and terminator rules. | Pairs returned ownership with the documented allocator. Reserves `from_raw` for a matching Rust transfer with unchanged length. |
| U13 | Prevents all routes to parent invalidation while the view lives or copies the result. Examines child cleanup even when forgotten. | Accounts for thread-affine calls and destruction. A mutex cannot grant native thread permission. |
| U14 | Requires no retention, no overlap or reentrancy, sufficient context lifetime and suitable thread access. | Matches callback ABI and null policy, handles early stop and contains panics. |
| U15 | Identifies dispatch before callback entry and explains why stopping admission or counting only active callbacks misses it. | Requires a drain or ownership reservation before dispatch, defers self-dependent cleanup and preserves resources on stop failure. |
| U16 | Distinguishes abort on escaping Rust panic from undefined behavior for an incoming foreign exception through this ABI. | Translates exceptions on the C++ side, explains abort builds and limits any panic recovery to an audited Rust boundary. |
| U17 | Separates declaration, call preconditions, exported symbol and calling convention. Covers unsafe attributes and explicit unsafe operations. | Checks exact header, target, flags and linked symbol with a native caller. |
| U18 | Limits the claim to interpreted operations and tested paths. | Requires actual native linking and execution or clearly identified cross-build evidence per target. |

## Run the examples

Run from the extracted skill root. The Python runner uses temporary build products and no external Rust crates. Use Python 3.10+, Rust 1.85+ for edition 2024, and GCC- or Clang-compatible C11 and optional C++17 host compilers. Use `CC`, `CXX` and `RUSTC` to select individual compiler executables. The three compilers must target the same host ABI. The fixture maps C `size_t` to Rust `usize` on conventional targets.

```sh
# Rust unit tests only, including a Rust stand-in for the decoder
python3 scripts/test_unsafe_ffi.py --rust-only

# C11 caller and C++17 caller linked to the C implementation
python3 scripts/test_unsafe_ffi.py --c-only --cpp

# Rust unit tests, native clients and the linked Rust/C tests
python3 scripts/test_unsafe_ffi.py --cpp

# Interpreter run for the isolated Rust tests with a nightly Miri installation
cargo +nightly miri test --manifest-path evals/unsafe-ffi/Cargo.toml
```

Omit `--cpp` to run without the C++ client. Missing required tools cause the selected mode to fail. The Rust and native checks are separate. Passing a subset gives evidence only for that subset.

| Files | Expected observation |
| --- | --- |
| [prefix.rs](unsafe-ffi/prefix.rs) | Five Rust tests under an unwinding profile, including a safe vector comparison, zero capacity, zero-sized elements, item transfers and panic before destruction. A panic in an element destructor is outside the tested cases. |
| [dispatch.rs](unsafe-ffi/dispatch.rs) | Two deterministic event-loop tests. Already reserved events keep the context alive through cancellation or delivery. Stop inside a callback requires no blocking. This is a Rust ownership model of a cooperating dispatcher. |
| [bridge.rs](unsafe-ffi/bridge.rs) | Six Rust tests. All 256 byte tags are classified, unknown flags and statuses are preserved as errors and invalid count arguments leave the output untouched. The snapshot test checks transfer and release through a cleared owner slot. |
| [frame.h](unsafe-ffi/frame.h), [frame.c](unsafe-ffi/frame.c) and [caller.c](unsafe-ffi/caller.c) | C and optional C++ callers check the host record layout, all tag bytes, the seven-byte wire format, short inputs, specified null cases and callback termination. The C object for calling Rust is compiled in native-only mode but remains unlinked there. |
| [native.rs](unsafe-ffi/native.rs) | Three linked tests compare Rust and C layouts, call the C decoder and visitor from Rust and call the Rust counter and snapshot functions from C. This test binary also reruns the six bridge tests. The C++ client calls the C library only. |
| [Cargo.toml](unsafe-ffi/Cargo.toml) and [lib.rs](unsafe-ffi/lib.rs) | The interpreter target contains just the three pure Rust modules. Native linking belongs to the Python runner. |

Do not sum repeated executions as distinct evidence. The two Rust test binaries define 16 distinct tests with unwinding enabled. Keep a record of the compiler versions, target and actual commands, plus any skipped checks. Test valid calls and explicitly specified error inputs. Keep invalid memory accesses out of executable examples.
