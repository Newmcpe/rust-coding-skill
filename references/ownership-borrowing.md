# Ownership and borrowing

Trace a Rust move or borrow from its source to the conflicting use. Choose a fix that preserves the caller's ownership and observable behavior.

## Diagnose the actual conflict

1. Read the primary diagnostic, its labels and the function signature. Reproduce in the crate's edition. Follow type aliases, method receivers and iterator item types. Record whether the operation consumes a value, copies it, borrows a place or reborrows a reference.
2. Name the **place** affected, such as `job.name`, `*slot` or the whole receiver. Mark the first move or borrow, the conflicting access and the later use that keeps the earlier borrow live. Check returned values, closures, iterators, guards, futures and destructors. Different branches can have different last uses.
3. State the operation the caller needs afterward. Retaining a view while changing its backing data, saving an independent snapshot and looking up the current value later are three different requirements. Preserve which one the user asked for.
4. Choose the smallest change that preserves that requirement. Try an existing owner, a narrower borrow, reordered independent operations, a field split or a corrected signature. Check aliasing, side effects, panic behavior and cleanup before changing order. Explain the cost if a new owner is necessary.
5. Verify the previously failing use and a follow-up use of the owner. For an API lifetime change, test a caller with a shorter unrelated input. Also check that a view still cannot escape its real owner. Report compiler results separately from reasoning.

### Diagnostic lookup

Use the message and spans to confirm the cause. The rows point to runnable examples in [borrow cases](../evals/borrow-cases.md). The same error code can have several causes.

| rustc | Investigate | First repair to consider | Case |
| --- | --- | --- | --- |
| E0382 | Whole or partial move, including a moved `&mut` | Borrow a field or reborrow the pointee. Consume only when finished. | L01, L02 |
| E0499 | Exclusive access overlaps another mutable use | Finish the first use, split fields, or decouple the receiver borrow from stored data. | L03, L04, L17 |
| E0502 | A live shared view overlaps mutation | Finish reading, copy a small fact or obtain a new view after mutation. | L05 |
| E0505 | A move would invalidate a loan | Finish using the view before handing off ownership. | L06 |
| E0506 | Assignment while a borrow is live | Inspect implicit destructor uses and end the guard's scope. | L07 |
| E0507 | Non-Copy value moved through a borrow | Borrow it, transfer ownership of the container, or leave a valid replacement. | L08 |
| E0509 | Field moved from a value with a destructor | Use a safe consuming method that preserves the destructor invariant. | L09 |
| E0515 | Result borrows a local owner | Return the value or borrow from caller-owned storage. | L10 |
| E0597 | Owner dies before final use | Extend the owner's scope or remove an unrelated lifetime coupling. | L11, L12, L16, L18 |
| E0716 | Temporary drops at the end of a statement | Bind the owner before creating the view. | L13 |
| E0106 | Missing lifetime relationship | Identify which input backs the output. Name that relationship. | L14 |
| E0521 | Borrow escapes a closure | Scope the consumer or accept data with a lifetime that covers storage. | L15 |

If a signature is involved, see [Lifetime design](lifetime-design.md) before adding annotations. For a runtime `RefCell` borrow error inspect guard scopes in [Smart pointers](smart-pointers.md).

## Choose what crosses the boundary

| Caller needs | Useful shape | Check |
| --- | --- | --- |
| Read an existing buffer | `&str`, `&[T]`, `&Path` | Borrow the existing data. Accept `&String` or `&Vec<T>` only for owner-specific operations. |
| Update in place | `&mut [T]` for elements, `&mut Vec<T>` to change length | Document shape changes and what happens on error. |
| Transfer a value | `T`, `String`, `Vec<T>` or consuming `self` | Let the caller move an existing allocation. Small Copy inputs can go by value. |
| Return a view | `&str`, `&[T]` or a borrowing struct | Link the result to the storage it actually uses. |
| Return unchanged or transformed data | `Cow<'a, str>` or `Cow<'a, [T]>` | Preserve a borrowed fast path when it pays for the added API complexity. |
| Return data independent of its input | Owned result | Return a local value directly. A move transfers ownership without requesting a deep clone. |
| Share one identity | `Rc<T>` locally or `Arc<T>` with suitable thread bounds | Cloning a handle shares the payload. A snapshot may require a separate copy. |

`AsRef<T>` exposes a view. `Borrow<T>` additionally requires the owned and borrowed forms to agree on relevant equality, ordering and hashing semantics. Prefer the latter for equivalent lookup keys. Avoid using `impl AsRef<str>` by value when an output has to borrow from that parameter. The callee could own and drop the very buffer it wants to return a slice of.

## Moves, patterns and loops

- A non-Copy binding passed by value generally moves. `String`, `Vec<T>`, `Box<T>` and `&mut T` are non-Copy. Shared references implement Copy even for non-Copy pointees. A type implementing Copy also implements Clone and cannot implement Drop. Cloning can duplicate data, increment a shared count or run custom logic.
- Moving one field from an owned struct without a custom destructor can leave other fields usable. A whole-value use then requires reinitializing the moved field if assignment is possible. Match on `&record` to inspect it. Use `option.as_ref()` or `option.as_mut()` to inspect a borrowed option without extracting its contents. A struct update can move non-Copy fields from its base.
- A `for` loop calls `IntoIterator::into_iter` on its expression. For `Vec<T>`, `v` yields owned items, `&v` shared views and `&mut v` exclusive views. Copy inputs can remain usable. For `rows: &mut [T]`, iterate with `rows.iter_mut()` or `for row in &mut *rows` if the reference is needed afterward. For a by-value adapter such as `take` use `iter.by_ref().take(n)` to keep using the iterator. Use `std::io::Read::by_ref` for the analogous reader case.
- A `move` closure captures by value. It can still implement `Fn` if it only reads what it captured. Moving a short reference into a closure cannot make that reference static. Scoped threads may borrow locals. Detached work often needs owned input.

## Reborrow and split

A parameter expecting `&mut T` can trigger a fresh, shorter loan. Passing the same reference to an unconstrained by-value generic can move the reference instead. In that case explicitly pass `&mut *r`. While the child loan is active, avoid conflicting uses of the parent. When a shared view suffices, use `&*r`.

```rust
pub fn normalize(parts: &mut [String]) {
    for part in &mut *parts {
        part.make_ascii_lowercase();
    }
    parts.sort_unstable();
}
```

An exclusive borrow grants access to the borrowed place. With `slot: &mut &str`, assignment to `*slot` replaces the stored reference. It grants no ability to mutate the string bytes. Shared access can still permit mutation through specific APIs such as `Cell` and `Mutex`.

- Rust can distinguish direct struct fields. A method taking `&mut self` can access the entire receiver. Pass just `&mut self.queue` and `&mut self.stats` to a helper or destructure the fields if no whole-object invariant is needed.
- Two dynamic indices need a disjointness argument. Check bounds and equality, then use `split_at_mut`. If the operation is simply an exchange, use `slice.swap` with validated indices. Preserve the requested order of results.
- The compiler allows selected implicit mutable borrows to be reserved before activation, as in `v.push(v.len())`. An explicit `&mut v` in an ordinary argument does not receive that same treatment. Compute the length first if needed. This cannot justify two overlapping active exclusive accesses.

```rust
pub fn two_mut<T>(items: &mut [T], i: usize, j: usize) -> Option<(&mut T, &mut T)> {
    if i == j || i >= items.len() || j >= items.len() {
        return None;
    }
    if i < j {
        let (lo, hi) = items.split_at_mut(j);
        Some((&mut lo[i], &mut hi[0]))
    } else {
        let (lo, hi) = items.split_at_mut(i);
        Some((&mut hi[0], &mut lo[j]))
    }
}
```

A reference obtained by indexing a vector can conflict with a later `push` even with spare capacity. The method requires exclusive access. An index avoids the loan but can later denote a different item after removal, sorting or replacement. For lasting identity see [Arena graphs](arena-graphs.md).

## Borrow duration and destruction

A non-lexical lifetime describes where a reference must be valid in control flow. A last use in one branch need not affect the other branch. Follow uses through subsequent iterations, returned values and destructors. A borrow can end while its binding is still in scope. That does not cause a guard's destructor to run early.

For example, `let view = text.as_str(); if reset { text.clear(); } else { consume(view); }` can work because the mutation and the use of the view are on separate paths. Using `view` again after the branches merge would keep the borrow live across `clear`. Decide whether that later use requires the old contents or the updated text.

- A guard, iterator with cleanup or borrowing struct with Drop can keep data borrowed until destruction. Inspect fields with destructors too. Put the guard in a smaller block or call `drop(guard)` on the owned guard. Dropping `&guard` leaves the guard alive. Binding `let _guard = …` keeps an owner, while `let _ = …` creates no named owner.
- Locals in the same scope normally drop in reverse declaration order. A value's own destructor runs first, then its initialized fields in declaration order. After a partial move the remaining fields still drop. Prefer field order, scopes or `Option::take` to manual destruction. Any state left for Drop must remain valid even if later code unwinds.
- To extract through `&mut` use `mem::take` when Default is valid, `mem::replace` for a deliberate successor, `mem::swap` for an exchange or `Option::take` when absence is valid. Check whether a subsequent failure must restore the previous state. If replacement would violate the abstraction, borrow the field or redesign the transition.
- Certain direct borrows of temporaries in `let` initializers get lifetime extension. An arbitrary method call that returns a borrow generally does not. Bind the backing value explicitly. During edition migrations inspect temporary scopes in `if let` and block tail expressions. Matching a lock expression can retain its temporary guard into a match arm.

When the compiler accepts the code, still test what the caller sees. A stale copied value, an unexpectedly long-held lock or omitted cleanup can be a bug without any borrow error.
