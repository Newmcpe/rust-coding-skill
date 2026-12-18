# Lifetime design for Rust APIs

Derive lifetimes from the storage behind the result. Test signatures with inputs that end at different times.

## Work backward from a caller

1. Sketch a call where an unrelated argument or helper dies first. Should the output still work? Identify the owner of every possible borrowed result, including error paths and iterator items.
2. Expand omitted lifetimes on paper. Each elided input reference normally gets a distinct lifetime. One input lifetime supplies the elided outputs. For methods with a borrowed receiver, receiver elision can tie outputs to that receiver even when an argument or a stored reference is the true source.
3. Choose the narrowest relationship the implementation can honor. Reusing `'a` expresses a common region for those uses. The underlying owners can have different lifespans. A bound `'long: 'short` means the former outlives the latter. No annotation extends storage.
4. Prove the intended freedom with a caller that changes or drops an unrelated input. Keep a negative test showing that the true backing storage cannot disappear first. Compare [L11, the temporary helper](../evals/borrow-cases.md#l11--independent-inputs) with [L16, the actual owner](../evals/borrow-cases.md#l16--the-real-owner-still-matters).

| Backing storage | Signature sketch | Consequence |
| --- | --- | --- |
| Only the text argument | `fn strip<'t>(&self, text: &'t str) -> &'t str` | The helper may be dropped before the result. |
| Either argument | `fn choose<'a>(x: &'a str, y: &'a str) -> &'a str` | Callers use the result within a region supported by both borrows. |
| Buffer owned by the receiver | `fn bytes(&self) -> &[u8]` | The caller must finish with this view before incompatible mutation. |
| External data referenced by the receiver | `impl<'src> Cursor<'src>` with `fn next_line(&mut self) -> Option<&'src str>` | An earlier line may survive the next advance if the data is independently valid. |
| Newly created local data | `fn render(&self) -> String` | Move the allocation to the caller. A lifetime parameter cannot rescue a view into a local String. |

## Separate the call from the stored data

A cursor over stable input can advance while older views remain usable. This example borrows from the input, including when a final field is empty.

```rust
pub struct Fields<'src> {
    rest: Option<&'src str>,
}

impl<'src> Fields<'src> {
    pub fn new(input: &'src str) -> Self {
        Self { rest: Some(input) }
    }
}

impl<'src> Iterator for Fields<'src> {
    type Item = &'src str;

    fn next(&mut self) -> Option<Self::Item> {
        let rest = self.rest.take()?;
        match rest.split_once(',') {
            Some((head, tail)) => {
                self.rest = Some(tail);
                Some(head)
            }
            None => Some(rest),
        }
    }
}
```

`&'src mut self` would ask for exclusive access for the entire source lifetime. Keep the receiver lifetime fresh on each call unless the invariant really demands that restriction. A plain `fn next_line(&mut self) -> Option<&str>` also ties the output to the call by elision. That shorter view is correct when the next call overwrites a scratch buffer. In that case use an inherent method, a callback, an owned item or a lending interface.

```rust
pub trait Lending {
    type Item<'step>
    where
        Self: 'step;

    fn next_item(&mut self) -> Option<Self::Item<'_>>;
}
```

An ordinary `Iterator::Item` is fixed for the iterator type. It may borrow external storage. A generic associated type as above can vary with each borrow of the iterator itself. For a reusable buffer, a second mutable advance must wait until the first borrowed item is no longer needed. If callers need both records simultaneously, give them independently retained storage. Compare [L04](../evals/borrow-cases.md#l04--receiver-lifetime) with [L17](../evals/borrow-cases.md#l17--a-reusable-scratch-buffer).

## Choose a lifetime for each layer

For `&'access mut &'data str`, the outer borrow grants temporary exclusive access to a slot. The slot holds a reference valid for `'data`. The type implies `'data: 'access`. The access may be much shorter than the stored reference.

```rust
pub fn retarget<'data>(slot: &mut &'data str, new: &'data str) -> &'data str {
    std::mem::replace(slot, new)
}
```

The return value comes from the old contents. The caller can change the slot again while using that old value. See L12 for a static inner reference with a local outer borrow.

| Type | Variance | Test the reasoning |
| --- | --- | --- |
| `&'a T` | Covariant in `'a` and T | A longer shared borrow can serve a shorter use. |
| `&'a mut T` | Covariant in `'a`, invariant in T | Shorten the access. Changing the slot type could let a short reference escape into long-lived storage. |
| `Cell<T>` and `UnsafeCell<T>` | Invariant in T | Writes through shared access must preserve the original type. |
| `fn(T) -> U` | Contravariant in T, covariant in U | A function accepting any borrowed string can handle a call restricted to static strings. The converse fails. |

When reviewing custom pointer types, confirm the effects of `PhantomData` on variance, automatic thread-safety traits and drop checking. A marker describes a relationship the implementation must uphold. It cannot create an owner or keep a foreign allocation alive.

## Decide who chooses the lifetime

- A function parameterized by `'a` may use a particular caller-provided borrow. A higher-ranked bound `for<'a>` requires a capability for every permissible lifetime. This matters when the callee creates the temporary being borrowed or when a callback is used at several independent lifetimes.
- `F: Fn(&str) -> &str` already expresses the common per-call relationship. Write it explicitly to expose the relationship in a complex bound. A function item often makes a clearer test than a closure whose parameters lack an expected type.
- A callback that keeps its argument needs a storage contract. Accept a specific sufficiently long borrow or store an owned value. A callback valid for arbitrary short borrows cannot retain all of them in a single longer-lived collection.

```rust
pub fn measure<F>(select: F) -> usize
where
    F: for<'a> Fn(&'a str) -> &'a str,
{
    let temporary = String::from("  sample  ");
    select(&temporary).len()
}
```

`measure(str::trim)` can return a length. It cannot return the selected slice of the temporary. A callback returning a static literal can also satisfy the bound. The signature guarantees validity for the specified region without proving pointer identity.

## Static bounds, trait objects and captured borrows

- `T: 'static` permits a value with no short-lived borrowed dependencies. An owned String qualifies and can be dropped immediately. `&'static T` separately promises that the referent is available for the program's lifetime. Do not leak data to silence a lifetime error.
- In an ordinary item signature, `Box<dyn Display>` defaults to a static object bound when no other bound applies. Use `Box<dyn Display + 'a>` to permit a value borrowing for `'a`. In `&'a dyn Display` the containing reference normally supplies the object bound. Borrowing a box for a shorter period cannot by itself relax the bound inside the box.
- A returned opaque type can capture more than its implementation actually uses. In edition 2024, return-position `impl Trait` implicitly captures all in-scope generic parameters. For free functions and inherent methods before 2024, lifetime capture depends on which lifetimes occur in the opaque bounds. Trait methods and `async fn` already have broader capture rules. With compiler support, `use<…>` restricts capture. Include required type and const parameters. A bound such as `+ 'a` is an outlives promise, not a capture list.

```rust
pub fn positions(bytes: &[u8]) -> impl Iterator<Item = usize> + use<> {
    0..bytes.len()
}
```

The range holds only a length. A caller may clear the vector immediately. Those positions can become stale, so expose them only if that is the intended behavior. For a concrete range API, returning `std::ops::Range<usize>` is simpler.

## Address stability and external owners

- A reference into a locally owned String cannot be packaged with that String by adding a lifetime. Prefer a borrowed view over caller storage, or store a validated range and recheck with `str::get`. Moving a String handle usually leaves its allocation in place, but edits, reallocation and destruction can invalidate a view. Recompute ranges when edits can change their meaning.
- `Pin<P>` protects the pointee's location when the pointee relies on pinning. Moving a `Pin<Box<T>>` handle can leave T in place. Pinning does not extend borrowed lifetimes, stop a Vec buffer from reallocating, or construct internal references. For local futures use `std::pin::pin!` when supported. Use `Box::pin` when ownership of the handle must transfer while the pointee stays put. Treat projection and destruction as explicit safety obligations in custom address-sensitive types.
- For foreign handles, tie a borrowed view to the parent in its safe constructor. Ensure operations that invalidate children require exclusive access or use a different ownership model. For callbacks check who owns the context until the last possible invocation. See [Unsafe and FFI](unsafe-ffi.md) and [Async](async.md).
