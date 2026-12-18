# Rust Idioms & Anti-Patterns

Catch-all do-this-not-that rules for clean, idiomatic Rust that the compiler and other readers will thank you for.

## Bindings & mutability

Default to immutable bindings. `mut` is a signal that other code deliberately changes the value; sprinkling it everywhere hides which values are actually constant and invites bugs where one path mutates what another assumed was fixed.

```rust
// Idiomatic
let x = 5;
// Avoid
let mut x = 5; // never mutated
```

Use shadowing to re-bind a name across a type change instead of inventing `_str`/`_num` twins. `mut` cannot change a variable's type, so shadowing is the only idiomatic option for a transform-then-reuse.

```rust
// Idiomatic
let spaces = "   ";
let spaces = spaces.len(); // re-bound as usize, same concept
// Avoid
let spaces_str = "   ";
let spaces_len = spaces_str.len();
```

Prefix intentionally unused bindings with `_` (e.g. `_i`, or bare `_`) to silence the unused-variable lint while keeping it on for genuine mistakes.

Avoid `static mut` for shared mutable state — every read and write requires `unsafe`, and the need for it is a design smell. Reach for an `AtomicBool`/`AtomicUsize` (or a `Mutex`-protected static) instead; even a signal handler can flip an `AtomicBool` with no `unsafe`.

```rust
// Idiomatic
static SHUT_DOWN: AtomicBool = AtomicBool::new(false);
fn handle_sigterm(_: i32) { SHUT_DOWN.store(true, Ordering::Relaxed); }
// Avoid
static mut SHUT_DOWN: bool = false; // every access needs unsafe {}
```

## Expressions over statements

Functions return their final *expression* — no trailing semicolon, and no redundant `return` on the last line. A semicolon turns the expression into a statement that yields `()`, producing a type mismatch. Reserve `return` for early exits.

```rust
// Idiomatic
fn plus_one(x: i32) -> i32 { x + 1 }
// Avoid
fn plus_one(x: i32) -> i32 { return x + 1; } // redundant return
fn plus_one(x: i32) -> i32 { x + 1; }        // returns (), won't compile
```

`if` is an expression: bind its result directly instead of declaring a `mut` and assigning inside each branch. All arms must yield the same type, or the binding has no single type (E0308).

```rust
// Idiomatic
let number = if condition { 5 } else { 6 };
// Avoid
let mut number;
if condition { number = 5 } else { number = 6 }
```

`loop` is also an expression: return a retry result with `break <value>` rather than threading a `mut` accumulator and a flag through the loop.

```rust
let result = loop {
    counter += 1;
    if counter == 10 { break counter * 2; }
};
```

`if` conditions must be `bool`. Rust never coerces integers or other types to truthiness like C or JS — write the explicit comparison (`if number != 0`).

Use `loop` for an unconditional infinite loop, not `while true`. `loop` states intent and the compiler treats it specially for control-flow and reachability analysis.

Give a function the never type `-> !` when it is guaranteed to diverge (always panics, loops forever, or calls `process::exit`). A diverging call type-checks in *any* position, so `panic!()` / `unimplemented!()` can sit in a `match` arm or `if`/`else` branch that must yield a concrete type without inventing a placeholder value.

```rust
fn dead_end() -> ! { panic!("unreachable") }
let port = parse(s).unwrap_or_else(|| dead_end()); // diverging arm satisfies u16
```

## Control flow: match, if let, while let

Prefer `match` over long `else if` chains (more than two branches) and over `if let` whenever exhaustiveness matters. `match` forces you to handle every variant; `if let` silently drops the unhandled case, hiding logic bugs.

```rust
// Idiomatic — compiler enforces the None case
match opt {
    Some(v) => use_value(v),
    None => handle_none(),
}
// Avoid — None silently ignored
if let Some(v) = opt { use_value(v); }
```

Use `if let` only for *refutable* patterns and plain `let` only for *irrefutable* ones: `let Some(x) = opt;` fails to compile (the `None` case is uncovered) and `if let x = 5` warns about a pointless branch.

When the refutable case simply exits, that is what `let … else` is for. The binding lands in the enclosing scope, so the happy path stays unindented and the failure path is explicit; the compiler enforces that the `else` block diverges (`return`, `break`, `continue`, `panic!`).

```rust
// Idiomatic — no rightward drift, and `host`/`port` are live for the rest of the function
let Some((host, port)) = spec.split_once(':') else {
    return Err(Error::MalformedAddr);
};

// Avoid — the whole body lives inside the `if let`
if let Some((host, port)) = spec.split_once(':') {
    /* ... twenty lines ... */
} else {
    return Err(Error::MalformedAddr);
}
```

Chain conditions rather than nesting them. On edition 2024 (Rust 1.88+), `let` bindings compose with `&&` inside `if` and `while`, so a pattern match and the guards that qualify it live in one condition.

```rust
// Idiomatic
if let Some(user) = session.user() && user.is_admin() && !user.suspended {
    grant(user);
}

// Avoid — a pyramid that says the same thing
if let Some(user) = session.user() {
    if user.is_admin() {
        if !user.suspended { grant(user); }
    }
}
```

For a boolean answer about a shape, `matches!` replaces a two-arm `match` and reads as the predicate it is. It takes a guard too: `matches!(x, Some(n) if n > 0)`. Clippy flags the long form as `match_like_matches_macro`.

```rust
// Idiomatic
let is_terminal = matches!(state, State::Done | State::Failed(_));

// Avoid
let is_terminal = match state {
    State::Done | State::Failed(_) => true,
    _ => false,
};
```

Use `while let` to drain `Option`-yielding sources instead of a `loop`/`match`/`break`:

```rust
while let Some(top) = stack.pop() {
    println!("{top}");
}
```

In tuple/slice patterns, `..` may appear at most once — `(.., x, ..)` is ambiguous and rejected. One `..` at front, middle, or end is fine: `(first, .., last)`.

Use a labelled `break 'outer` to escape nested loops instead of threading a `mut done` flag (or splitting into a function just to `return`). The flag adds mutable state and obscures the exit condition.

```rust
'outer: for x in 0.. {
    for y in 0.. {
        if x + y > 1000 { break 'outer; }
    }
}
```

## Less duplication, less mutable state

Prefer iterator chains over manual `for` loops that push into a `mut` vector. Minimizing mutable state is easier to reason about and unlocks future parallelism.

```rust
// Idiomatic
contents.lines().filter(|l| l.contains(query)).collect()
// Avoid
let mut results = Vec::new();
for line in contents.lines() {
    if line.contains(query) { results.push(line); }
}
results
```

Pass an enum tuple-variant constructor directly to `map` — each is already a function pointer, so the wrapping closure is redundant: `(0..20).map(Status::Value)` not `.map(|i| Status::Value(i))`.

Extract the *varying* values from near-identical branches into bindings and write the shared logic once. This narrows the diff between cases and gives a single update point.

```rust
let (status_line, filename) = if request_line == "GET / HTTP/1.1" {
    ("HTTP/1.1 200 OK", "hello.html")
} else {
    ("HTTP/1.1 404 NOT FOUND", "404.html")
};
let contents = fs::read_to_string(filename).unwrap();
```

Give shared behavior a *default trait method* rather than copying the same body into each implementor; overriding stays available where a type differs.

## Closures & the Fn traits

Don't move a value out of a closure body when the caller needs `FnMut`. Moving makes it `FnOnce` (callable once); APIs like `sort_by_key` call repeatedly. Mutate a captured `mut` binding instead.

```rust
// Idiomatic
let mut count = 0;
list.sort_by_key(|r| { count += 1; r.width });
// Avoid — E0507: cannot move out of captured var in FnMut
list.sort_by_key(|r| { ops.push(owned_string); r.width });
```

Accept callbacks by the `Fn`/`FnMut`/`FnOnce` traits (`fn apply<F: Fn(u8) -> T>(f: F)`), not by a bare `fn` pointer. A `fn` parameter rejects every closure that captures state; a generic trait bound takes both closures and plain functions.

## Imports

Avoid glob imports (`use path::*`) in production code — they hide where each name came from and invite silent collisions as dependencies evolve. They're fine in test modules (`use super::*`) and for intentional crate preludes.

Bring the *parent module* into scope rather than the function when it would otherwise read like a local definition. `env::args()` is unambiguous; a bare `args()` from `use std::env::args` looks locally defined.

```rust
use std::env;
let args: Vec<String> = env::args().collect();
```

## Conversions & types

Annotate `collect()` — it can build many collection types, so the compiler needs the target (`let v: Vec<String> = it.collect();`).

Prefer `From`/`Into` (and `TryFrom`/`TryInto`) over `as` casts for numbers. `as` silently truncates (`u32 as u16` wraps); `From` is rejected by the compiler for lossy conversions, and `TryFrom` surfaces the failure explicitly.

```rust
// Idiomatic
let y: u64 = x.into();
// Avoid
let y = x as u16; // silently lossy when x > u16::MAX
```

When CLI args may contain non-UTF-8 bytes, use `env::args_os` (yields `OsString`) — `env::args` panics on invalid Unicode.

Manipulate filesystem paths with `Path`/`PathBuf`, never raw `String` splitting on `'/'`. String surgery is off-by-one-prone and breaks on Windows separators — `"/tmp/hi".split('/').next()` is `Some("")`, not `Some("/tmp")`. `PathBuf::pop()` / `join()` do the right thing on every platform.

Use byte-string literals (`b"..."`) when building raw protocol or binary bytes rather than `"...".as_bytes()`. It makes the byte nature explicit and avoids any implicit UTF-8/Unicode assumption creeping into a wire format.

A short-lived view into existing storage can keep the API simple. Use an owned result when it must survive independently. Check whether a clone creates a snapshot, allocates a new buffer or only shares a handle.

Choose bounds that match the caller's needs. A higher-ranked callback bound can let the callee safely lend local data. Use shared ownership when the data really has independent owners. See [Lifetime design](lifetime-design.md).

## Numerics & floating point

Integer addition, subtraction and multiplication panic on overflow with checks enabled and wrap with checks disabled (see `references/numeric-boundaries.md`). Never rely on the debug panic to catch overflow in production. When overflow is possible and meaningful, opt in explicitly: `checked_add` (returns `Option`), `saturating_add`, `wrapping_add`, or `overflowing_add` (returns `(value, did_overflow)`).

```rust
// Idiomatic
let n = a.checked_add(b).ok_or("overflow")?;
let (val, carry) = x.overflowing_add(y); // handle carry explicitly
// Avoid
let n = x + 1; // panics in debug, wraps to 0 in release for u8::MAX
```

Compare approximate measurements within a domain tolerance. Use exact equality for exact values when that matches the contract. Decimal values like `0.1` have no exact binary representation, and `f32` vs `f64` widths give bit-different results. Pick the tolerance for your domain — `f32::EPSILON` is only the gap near `1.0`, so it is far too tight for large magnitudes and needlessly loose for tiny ones. Use a relative (or ULP-based) comparison instead of a blanket absolute epsilon.

```rust
// Idiomatic: relative tolerance scaled to the operands' magnitude
let tol = 1e-6 * desired.abs().max(result.abs()).max(1.0);
assert!((desired - result).abs() <= tol);
// Avoid: f32::EPSILON as a universal tolerance — wrong at most magnitudes
assert!((desired - result).abs() <= f32::EPSILON);
// Avoid: exact equality
assert!(0.1_f64 + 0.2 == 0.3); // false on most platforms
```

Guard against `NaN` with `is_nan()` / `is_finite()` before trusting a float result. `NaN` is never equal to anything including itself, so it propagates silently — even `assert_eq!(x, x)` panics when `x` is `NaN`. An explicit `is_finite()` check fails loudly near the source instead.

Parenthesize the receiver when applying unary minus to a float literal before a method call: method calls bind tighter than unary minus, so `-1.0_f32.powf(p)` is `-(1.0.powf(p))`, not `(-1.0).powf(p)`. Write `(-1.0_f32).powf(p)`.

## Performance & memory layout

`Sized` means compile-time-known size. The storage location depends on the owner and generated code. For example, an array embedded in a boxed value lives within its allocation. Track element storage and owned buffers independently. See [Memory allocation](memory-allocation.md).

For sequential scans compare contiguous elements with individually boxed values. Include the hot working set, indirection, object size and any need for address stability. Cache behavior and the cost of moving data depend on access patterns and hardware.

If profiles show duplicated generic code, move type-independent work into a non-generic helper and measure the result. See [Performance](performance.md).

```rust
fn insert<K: Hash + Eq, V>(map: &mut RawMap, key: K, val: V) {
    let hash = compute_hash(&key);   // type-dependent
    insert_at_hash(map, hash, val);  // non-generic, compiled once
}
```

Use `Instant` for elapsed time. Wall-clock settings can change independently of elapsed time. Measure enough work to exceed timer resolution and compare repeated samples.

```rust
// Idiomatic
let start = Instant::now();
let elapsed = start.elapsed();
```

## Macros (last resort)

Think twice before any macro — first try to cut the complexity structurally with a function, generic, or trait. Escalate function → generic → macro. If behavior varies *by type*, use a generic (it cooperates with inference, trait bounds, and tooling); reach for `macro_rules!` only when the repetition genuinely cannot be expressed with generics. Macros hurt readability, slow compiles, confuse rustfmt/rust-analyzer, and produce cryptic errors.

```rust
// Idiomatic
fn process<T: Trait>(x: T) { /* ... */ }
// Avoid
macro_rules! process_for { ($t:ty) => { fn process(x: $t) { /* ... */ } }; }
```

Keep these rules when a macro is genuinely warranted:

- **Use fully-qualified paths and `$crate`.** A macro expands at the call site, where the caller may have shadowed `Result`, redefined `Option`, or be in a `no_std` crate. Write `::core::option::Option::None` and `$crate::Thing`, never bare names or `::std::...` paths — `::core`/`::alloc` paths and `$crate` are the only universally-correct forms.
- **No hidden non-local control flow.** A macro that secretly `return`s or `?`-propagates is invisible at the call site. Emit a `Result` and let the caller write the visible `?`.
- **Evaluate side-effecting arguments once.** Macro args are substituted textually and may expand multiple times. Bind to a local first (`let x = $e; x * x`) so `square!({ n += 1; n })` doesn't run the increment twice.
- **Build on `format_args!`** for custom formatting macros to inherit compile-time-checked, type-safe format specifiers instead of reinventing string concatenation.
- **Prefer derive macros** over function-like/attribute proc macros for per-field or per-variant codegen — `#[derive(Debug, Clone, PartialEq)]` is idiomatic and recognizable; a proc macro that regenerates a whole type is surprising.

## Derives, attributes & config

Derive `Debug`, `Clone`, `Serialize`, and `Deserialize` together on public DTO / wire types: `Debug` for logging and tests, `Clone` for callback patterns, and the serde pair for encoding. Internal types that never cross an API boundary should derive only what they actually use, so you don't accidentally bake in extra semantics.

Scope `#[allow(dead_code)]` / `#[allow(unused_variables)]` to the specific item while sketching an API, not crate-wide with `#![allow(...)]`. A blanket inner attribute hides real warnings everywhere else; a per-`fn` attribute silences only the stub.

Gate debug-only diagnostics behind `if cfg!(debug_assertions)` and print with `eprintln!`, not stray `println!`. The guarded block compiles out entirely in `--release` (zero overhead), and `eprintln!` keeps stdout clean for real output.

```rust
if cfg!(debug_assertions) { eprintln!("debug: {record:?} -> {fields:?}"); }
```

Prefer environment variables (with the `dotenv` crate) over committed config files for server settings. The same code path reads a local `.env` in development and real environment variables in production, integrating cleanly with containers and CI — no recompile per environment.

## Security & cryptography

Never hand-roll cryptographic primitives. Use audited crates (`ring`, `aes-gcm`, `chacha20poly1305`, `ed25519-dalek`) and prefer the hardest-to-misuse option: `XChaCha20-Poly1305`, whose 192-bit nonce eliminates birthday-bound reuse and needs no special CPU instructions, over AES-GCM. Algorithmic correctness is not enough — DIY code leaks through timing and side channels.

Zeroize key material the moment you finish with it via the `zeroize` crate; do not rely on `Drop`. Symmetric keys and X25519 shared secrets linger in heap/stack memory and are recoverable from swap, core dumps, or cold-boot attacks until explicitly overwritten.

```rust
let mut shared = x25519(private, public);
let mut key = derive_key(&shared);
cipher.encrypt(&nonce.into(), plaintext)?;
shared.zeroize();
key.zeroize();
```

## Named anti-patterns

**`Deref` for inheritance.** A wrapper that implements `Deref<Target = Inner>` to borrow `Inner`'s
methods looks convenient and behaves badly: resolution is invisible at the call site, `Self`-typed
methods return the wrong type, and generic bounds never see the inherited methods. `Deref` is for
things that *are* pointers. Delegate explicitly.

**`#![deny(warnings)]` in source.** Denying warnings in CI (`cargo clippy -- -D warnings`) is the
right gate; baking the attribute into the crate makes every future toolchain — which adds lints —
break the build for downstream users who can't edit your source. Keep the policy in `Cargo.toml`'s
`[lints]` table or the CI command, where it can be adjusted without a release.

**Stringly-typed everything.** `fn set(&mut self, key: &str, value: &str)` moves every mistake to
runtime. An enum or a newtype moves it to compile time (see `data-modeling.md`).

## Temporary mutability

When a value needs mutation only while it is being built, scope the mutation so the binding that
escapes is immutable. The reader then knows nothing further modifies it, and the compiler enforces
that.

```rust
// Idiomatic — mutable during construction, immutable afterwards
let data = {
    let mut data = collect_rows()?;
    data.sort_unstable_by_key(|r| r.id);
    data
};

// Also fine: shadow the mutable binding
let mut data = collect_rows()?;
data.sort_unstable_by_key(|r| r.id);
let data = data;

// Avoid — stays `mut` for the rest of the function for no reason
let mut data = collect_rows()?;
data.sort_unstable_by_key(|r| r.id);
```

## Borrowed dynamic dispatch

A borrowed `&mut dyn BufRead` can select a local reader at runtime without a separate owning box. The chosen `BufReader` can still allocate its own buffer.

```rust
// Borrow the chosen reader for this scope.
let (mut stdin_read, mut file_read);
let readable: &mut dyn BufRead = if use_stdin {
    stdin_read = BufReader::new(io::stdin().lock());
    &mut stdin_read
} else {
    file_read = BufReader::new(File::open(path)?);
    &mut file_read
};

// Avoid — heap allocation for a value that never leaves the function
let readable: Box<dyn BufRead> = if use_stdin { /* ... */ } else { /* ... */ };
```

## Ranges

Use inclusive `start..=end` when the upper bound is part of the valid set. `1..=100` includes 100; writing `1..101` to mean the same thing is an off-by-one waiting to happen.
