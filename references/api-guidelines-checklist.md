# API Guidelines Checklist

The rules a reviewer applies to a public Rust crate, distilled from the official Rust API
Guidelines. Item codes (`C-…`) are kept so you can look any rule up. `api-design-naming.md` covers
the same ground for everyday code; open this file when you are designing or reviewing a **public**
API, publishing to crates.io, or asked whether an interface is idiomatic.

## Naming

### Conversion prefixes advertise their cost (C-CONV)

The prefix is a promise about allocation and ownership, so picking the wrong one misleads every
caller. `as_` is a free borrow-to-borrow view, `to_` does real work (allocates, copies, or converts
representation), `into_` consumes the receiver and is usually cheap.

| Prefix | Cost | Receiver | Example |
| --- | --- | --- | --- |
| `as_` | free | `&self` → `&T` | `str::as_bytes`, `Path::as_os_str` |
| `to_` | expensive | `&self` → owned | `str::to_owned`, `f64::to_string`, `Path::to_path_buf` |
| `into_` | variable, consuming | `self` → owned | `String::into_bytes`, `CString::into_string` |

```rust
// Idiomatic
impl Config {
    pub fn as_bytes(&self) -> &[u8] { &self.raw }        // no allocation
    pub fn to_json(&self) -> String { /* ... */ }        // allocates: says so
    pub fn into_raw(self) -> Vec<u8> { self.raw }        // consumes
}

// Avoid: `as_` on a method that allocates lies to the caller
pub fn as_json(&self) -> String { /* ... */ }
```

Mutable views take the `_mut` suffix (`as_mut_slice`, `get_mut`), and a `to_`/`into_` pair on the
same conversion is fine when both directions are useful.

### Iteration methods use the standard triple (C-ITER, C-ITER-TY)

A collection offers `iter()` yielding `&T`, `iter_mut()` yielding `&mut T`, and `into_iter()`
yielding `T` — the last one via the `IntoIterator` impl, plus impls on `&Collection` and
`&mut Collection` so `for x in &coll` works. Callers already know this vocabulary from `std`.

For a library, return a **named** iterator type (`pub struct Iter<'a, T>`), not
`impl Iterator<Item = &T>`: the named type can gain `DoubleEndedIterator`, `Debug`, or `Clone`
later without a breaking change, and it shows up in rustdoc as a real item.

### Getters drop the `get_` prefix (C-GETTER)

```rust
// Idiomatic
impl Message {
    pub fn payload(&self) -> &[u8] { &self.payload }
    pub fn payload_mut(&mut self) -> &mut Vec<u8> { &mut self.payload }
}

// Avoid
pub fn get_payload(&self) -> &[u8] { &self.payload }
```

The exception is a type whose *whole purpose* is holding one value — `Cell::get`, `RefCell::get_mut`
— where bare `get` is the standard spelling.

### Word order follows `std` (C-WORD-ORDER)

`SendError`, `JoinPathsError`, `is_empty`, `is_ok`: verb-object, `is_`/`has_` for predicates. Within
one crate, consistency beats matching `std` in the rare cases they conflict.

## Interoperability

### Implement common traits when their semantics fit (C-COMMON-TRAITS)

Downstream users cannot add a foreign trait impl to your type, so review common traits deliberately.
Implement those whose semantics are natural and stable. Each impl is a promise: `Default` needs a
sensible value, ordering needs domain meaning, and `Clone`/`Copy` constrain future representation and
cost. Do not derive a checklist mechanically.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Hash, PartialOrd, Ord, Default)]
pub struct UserId(u64);
```

Add `Display` for values with a user-facing textual form. Pair it with `FromStr` only when parsing
that form is meaningful and define whether the round trip is promised. Put
`serde::Serialize`/`Deserialize` behind an optional `serde` feature (C-SERDE) so consumers who don't
want the dependency don't pay for it. Be conservative with `Copy` on public types: removing it later
is a breaking change (see `api-design-naming.md`).

`Debug` output is never empty (C-DEBUG-NONEMPTY) — a struct that prints `Foo` tells a debugger
nothing. Derive it rather than hand-writing a stub.

### Errors are well-behaved (C-GOOD-ERR)

`Display` for an error should compose cleanly inside a larger diagnostic, usually as a lowercase
phrase without trailing punctuation. Require `Send + Sync + 'static` when the error crosses task or
thread boundaries or must support downcasting. Consider `#[non_exhaustive]` for public error enums
when callers should not rely on exhaustive matching; it also makes construction and matching less
ergonomic. See `error-handling.md` for the construction details.

### Types are `Send + Sync` where they can be (C-SEND-SYNC)

Auto-traits are part of your public API even though you never wrote them down, and losing one later
is a **breaking change**. Pin them with a static assertion so a stray `Rc` in a private field turns
into a failing test rather than a broken release.

```rust
#[test]
fn traits_are_stable() {
    fn assert_send_sync<T: Send + Sync + 'static>() {}
    assert_send_sync::<Client>();
}
```

### Collections implement `FromIterator` and `Extend` (C-COLLECT)

If your type is conceptually a collection, `collect()` should build it and `extend()` should append
to it. Both are one small impl and unlock the whole iterator ecosystem for your users.

### Conversions go through `From`/`TryFrom`, never `Into` (C-CONV-TRAITS)

Implement `From<A> for B` and get `Into<B> for A` free from the blanket impl; `?` looks for `From`,
so a type that only implements `Into` silently fails to propagate. Use `TryFrom` when the conversion
can fail, and `AsRef`/`AsMut` for cheap reference-to-reference views. `AsRef` is a plain view;
`Borrow` additionally promises that `Hash`, `Eq`, and `Ord` agree with the borrowed form — pick
`Borrow` only when you can keep that promise, since `HashMap` lookups depend on it.

### `Deref` is for smart pointers, not inheritance (C-DEREF)

Implementing `Deref<Target = Inner>` on a non-pointer type to "inherit" `Inner`'s methods produces
an API where method resolution is invisible, `Self`-returning methods hand back the wrong type, and
trait bounds don't see the borrowed methods at all. Write the delegating methods, or expose the
inner value through a named accessor.

```rust
// Avoid: Wrapper is not a pointer to Inner
impl Deref for Wrapper { type Target = Inner; /* ... */ }

// Idiomatic: explicit surface
impl Wrapper {
    pub fn inner(&self) -> &Inner { &self.0 }
    pub fn len(&self) -> usize { self.0.len() }
}
```

### Smart pointers don't add inherent methods (C-SMART-PTR)

`Rc::clone(&x)`, not `x.clone()`; associated functions keep the pointer's own API from shadowing the
methods of the pointee.

## Type safety and flexibility

### Arguments carry meaning in their types (C-CUSTOM-TYPE)

`bool`, bare `Option`, and stringly-typed parameters put the meaning at the *call site* where the
reader can't see it. A two-variant enum costs three lines and documents itself.

```rust
// Idiomatic
pub enum Overwrite { Yes, No }
pub fn save(path: &Path, overwrite: Overwrite) -> io::Result<()>;
save(&p, Overwrite::Yes);

// Avoid: what is `true`?
pub fn save(path: &Path, overwrite: bool) -> io::Result<()>;
save(&p, true);
```

The same reasoning promotes meaningful primitives to newtypes (`UserId(u64)`) — see
`data-modeling.md`.

### Newtypes hide implementation types (C-NEWTYPE-HIDE)

Returning `std::iter::Map<std::slice::Iter<'_, T>, fn(&T) -> U>` welds your internals into the public
API. Return `impl Iterator<Item = U> + '_` for application code, or a named wrapper struct for a
library (see C-ITER-TY).

### Fields are private by default (C-STRUCT-PRIVATE)

Public fields freeze the layout *and* forfeit every invariant. Expose accessors; make fields public
only for genuinely inert data (`struct Point { pub x: f64, pub y: f64 }`), and pair that with
`#[non_exhaustive]` if you expect to grow.

### Destructors that can fail need an explicit close (C-DTOR-FAIL)

`Drop` cannot return an error and must not panic during unwinding, so a type that flushes, commits,
or closes needs a `close(self) -> Result<(), E>` (or `shutdown`, `finish`) that callers can `?`.
Keep the `Drop` impl as a best-effort fallback.

```rust
impl Writer {
    pub fn finish(mut self) -> io::Result<()> { self.flush() }  // errors reach the caller
}
impl Drop for Writer {
    fn drop(&mut self) { let _ = self.flush(); }                // best effort only
}
```

## Documentation

- **C-CRATE-DOC** — `//!` docs on the crate root explaining what the crate is for, with a
  runnable example.
- **C-EXAMPLE** — every public item gets an example. Examples are compiled and run by `cargo test`,
  so they are also regression tests.
- **C-QUESTION-MARK** — examples use `?`, not `unwrap()`; wrap in `fn main() -> Result<(), E>` or
  hide the wrapper with `#` lines.
- **C-FAILURE** — document a `# Errors` section for every `Result`-returning function and a
  `# Panics` section for every function that can panic. `clippy::pedantic` enforces both
  (`missing_errors_doc`, `missing_panics_doc`), and `# Safety` is mandatory on `unsafe fn`.
- **C-LINK** — link items with intra-doc links (`` [`Config::load`] ``) so rustdoc resolves them;
  gate the crate on `-D rustdoc::broken_intra_doc_links` in CI.
- **C-METADATA** — `Cargo.toml` carries `description`, `license`, `repository`, `documentation`,
  `keywords`, `categories`, and `rust-version`.
- **C-HIDDEN** — don't `#[doc(hidden)]` things users must call; document feature-gated items with
  `#[cfg_attr(docsrs, doc(cfg(feature = "…")))]`.

## Predictability and future-proofing

### Review interfaces on four axes

- **Unsurprising:** names, conversions, ownership, errors, and trait behavior match established Rust
  conventions and the caller's likely mental model.
- **Flexible:** callers can supply the forms they already own and choose relevant implementation
  strategies without paying for unused generality.
- **Obvious:** the type signature and documentation make the correct call easy to discover, including
  cost, failure, and mutation.
- **Constrained:** invalid states and unsupported operations are rejected by types or construction
  boundaries, while implementation details remain private.

Use the axes as review questions, not as a demand for maximum genericity. More flexibility can make
an interface less obvious or less constrained.

### Opaque return types leak auto-traits

A public `-> impl Trait` hides the concrete type's name, but callers can still rely on auto-traits and
other inferred bounds implemented by that hidden type. Replacing a `Send + Sync + Unpin` iterator
with one that captures an `Rc`, a non-`Sync` cell, or a pinned state can break downstream code without
changing the written signature.

Decide which traits are part of the promise. State required bounds explicitly when the language
allows it, test them with static assertions, and run `cargo semver-checks` when the hidden concrete
type changes. Use a named wrapper or boxed trait object when you need tighter control over what the
API exposes.

- **C-CTOR** — construction is a static inherent method (`Config::new`), not a free function.
- **C-FEATURE** — features are strictly *additive*. Never ship a `no_std` feature that removes
  items; ship an additive `std` feature that is on by default. Cargo unifies features across the
  dependency graph, so any subtractive feature breaks somebody.
- **C-STABLE / C-PERMISSIVE** — publish `1.0.0` when the API is settled (pre-1.0, `0.x.y` treats
  `x` as major); the ecosystem default is dual `MIT OR Apache-2.0`.

## Review pass

Before publishing or approving a public API, walk this list:

1. Do all conversion names match their cost (`as_`/`to_`/`into_`)?
2. Which standard and auto-traits are meaningful API promises, and are important ones asserted?
3. Do error types expose the recovery information and thread-safety bounds required at their boundary?
4. Any `bool`/`Option` parameter that should be an enum? Any public field that should be private?
5. Does every public item have an example, a `# Errors`/`# Panics` section where relevant, and
   intra-doc links?
6. Do any signatures leak `Map<Filter<…>>`, a dependency's types, or an implementation detail?
7. Would adding a field, a variant, or a feature next month be a breaking change?
8. What auto-traits and lifetime captures does each `impl Trait` return expose today?
