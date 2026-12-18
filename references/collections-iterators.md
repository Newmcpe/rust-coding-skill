# Collections & Iterators

Write idiomatic Rust over `Vec`, `HashMap`, `String`, and iterators: prefer iterator chains and the entry API over manual index bookkeeping.

## Iterating without indices

A bare `for` loop is bounds-safe and eliminates off-by-one bugs and stale-length checks. Index-based `while` loops force you to manage the counter and the bound by hand. Iterate the collection directly.

```rust
// Idiomatic
for element in &v {
    println!("{element}");
}
for element in &mut v {
    *element += 50;
}

// Avoid
let mut i = 0;
while i < v.len() {
    println!("{}", v[i]);
    i += 1;
}
```

For countdowns use a reversed range instead of a manual decrement: `for n in (1..4).rev()`.

Iteration makes valid traversal clear. The optimizer can eliminate checks for iterators and proven index ranges. Inspect optimized code before attributing cost to a particular loop. See [Performance](performance.md).

### enumerate over a manual counter

When you need the index, use `enumerate()` rather than a separate mutable counter. The bookkeeping lives inside the iterator protocol where it can't be forgotten or mis-incremented.

```rust
// Idiomatic
for (i, line) in quote.lines().enumerate() {
    println!("{}: {}", i + 1, line);
}

// Avoid
let mut n = 1;
for line in quote.lines() {
    println!("{}: {}", n, line);
    n += 1;
}
```

### Borrow vs. consume

A `for` loop passes its expression to `IntoIterator::into_iter`. A Vec passed by value moves. A shared reference copies. An existing mutable slice reference can itself move, so iterate with `slice.iter_mut()` or `&mut *slice` to reuse it later. See [Ownership and borrowing](ownership-borrowing.md).

```rust
// Idiomatic — collection survives the loop
for item in &collection {
    println!("{}", item.0);
}
println!("{collection:?}"); // still valid

// Avoid — value moved, won't compile below
for item in collection { /* ... */ }
println!("{collection:?}"); // error: value moved
```

Pick the iterator deliberately:
- `iter()` — immutable references (`&T`), collection intact.
- `iter_mut()` — mutable references (`&mut T`) for in-place edits.
- `into_iter()` consumes its receiver. A Vec yields owned values, while a borrowed Vec yields references.

## Indexed access: panic vs. recover

`&v[i]` panics on out-of-bounds. Use `v.get(i)` when the index may legitimately be out of range (user input, parsing) so the caller can recover via the returned `Option<&T>`.

```rust
// Idiomatic — recoverable
match v.get(index) {
    Some(val) => println!("{val}"),
    None => println!("index out of range"),
}

// Avoid when index is untrusted
let val = &v[index]; // panics if index >= v.len()
```

## Iterator adapters over manual loops

Iterator adapters (`map`, `filter`, `take`, `zip`, `sum`, `collect`, ...) express intent at a higher level, drop mutable accumulator state, and are zero-cost: they compile to the same assembly as hand-written loops (sometimes better, e.g. the compiler can skip bounds checks because each element is known in range). Prefer them for simple pipelines.

```rust
// Idiomatic
let results: Vec<_> = contents
    .lines()
    .filter(|line| line.contains(query))
    .collect();

let even_sum_squares: u64 = values
    .iter()
    .filter(|x| *x % 2 == 0)
    .take(5)
    .map(|x| x * x)
    .sum();

// Avoid
let mut results = Vec::new();
for line in contents.lines() {
    if line.contains(query) {
        results.push(line);
    }
}
```

**Adapters are lazy.** They do nothing until a *consuming* adapter (`collect`, `sum`, `for_each`, ...) drives the chain. Leaving `v.iter().map(...)` unconsumed produces an `unused_must_use` warning and has no effect.

```rust
let v2: Vec<_> = v1.iter().map(|x| x + 1).collect(); // good
v1.iter().map(|x| x + 1);                            // warning: unused `Map`
```

### filter_map over filter + map

When the mapping is fallible or returns `Option`, use `filter_map`: it runs in a single pass and consumes `Option`-returning calls (`parse`, checked arithmetic, fallible lookups) directly, instead of nesting `if let`/`match` inside a closure or chaining a separate `filter`.

```rust
// Idiomatic — one pass, drops the Nones
let positives: Vec<i64> = strings
    .into_iter()
    .filter_map(|s| s.parse::<i64>().ok())
    .filter(|&n| n > 0)
    .collect();

// Avoid — mutable accumulator + nested conditionals
let mut positives = Vec::new();
for s in &strings {
    if let Ok(n) = s.parse::<i64>() {
        if n > 0 { positives.push(n); }
    }
}
```

### flatten nested iterators instead of nested loops

To produce one flat collection from a per-item sub-sequence, map each item to its sub-iterator and `flatten()` (or use `flat_map`) rather than a nested `for` with a shared mutable target. Combines naturally with `collect()` into a `HashSet`/`Vec` for dedup-and-filter pipelines.

```rust
let subdomains: HashSet<String> = entries
    .into_iter()
    .flat_map(|e| e.name_value.split('\n').map(str::trim).map(String::from).collect::<Vec<_>>())
    .filter(|s| s != target && !s.contains('*'))
    .collect();
```

### fold vs reduce

Use `reduce` when the accumulator and item types match (sum, product, min). Use `fold` when the output type differs from the item type — e.g. accumulating `&str` items into a `String`, or items into a struct — because `reduce` can't change the type and returns `Option<Item>`.

```rust
let sentence = words.iter().fold(String::new(), |acc, w| acc + w); // &str items -> String
let total = nums.iter().copied().reduce(|a, b| a + b);             // Option<i32>, same type
```

### When to keep an explicit loop

Iterator transforms win for *simple* pipelines. When the body is large, multi-purpose, or has complex early-exit / error logic that doesn't map cleanly to `try_for_each` or `collect::<Result<_>>()`, an explicit loop is clearer. Don't force an awkward closure.

## Use `itertools` when it removes real machinery

Prefer standard-library adapters when they express the operation clearly. Add `itertools::Itertools`
when adapters such as `join`, `tuple_windows`, `interleave`, `unique`, or grouping replace a bespoke
state machine, intermediate allocation, or error-prone indexing. Keep the dependency local to the
module that uses it and check its MSRV and feature set.

```rust
use itertools::Itertools;

let csv = names.iter().format(", ").to_string();
for (previous, current) in samples.iter().tuple_windows() {
    inspect_transition(previous, current);
}
```

Do not import `Itertools` merely to replace an equally clear standard adapter. At a public boundary,
return an ordinary iterator or collection rather than exposing an adapter type from the dependency.

## collect into Result and propagate errors

`collect::<Result<Vec<_>, _>>()` short-circuits on the first `Err`, so you can propagate with `?` instead of unwrapping (and panicking) inside the closure.

```rust
// Idiomatic — first error propagates to caller
let result: Vec<u8> = inputs
    .into_iter()
    .map(|v| u8::try_from(v))
    .collect::<Result<Vec<_>, _>>()?;

// Avoid — panics on bad input
let result: Vec<u8> = inputs
    .into_iter()
    .map(|v| u8::try_from(v).unwrap())
    .collect();
```

## Closures: defer fallback work

`unwrap_or` evaluates its argument eagerly even when the `Option` is `Some`. `unwrap_or_else` takes a closure called only on `None`, so it skips wasted work and can capture the environment.

```rust
user_preference.unwrap_or_else(|| self.most_stocked()); // called only when None
user_preference.unwrap_or(self.most_stocked());         // always runs most_stocked()
```

## Implementing a custom iterator

The `Iterator` trait requires only `next()`. Every adapter (`map`, `filter`, `sum`, `collect`, ...) comes free via default implementations, so a custom iterator gains the full API immediately.

```rust
impl Iterator for Counter {
    type Item = u32;
    fn next(&mut self) -> Option<u32> { /* ... */ }
    // map, filter, sum, collect — all free
}
```

## Reading input as an iterator

Use `BufRead::lines` for owned lines with LF or CRLF removed. For repeated processing in one buffer, `read_line` appends to the supplied string and preserves the terminator. Clear the buffer between records and choose matching delimiter semantics. See [Text and I/O](text-and-io.md) for a reusable visitor.

```rust
let reader = BufReader::new(File::open(path)?);
for line in reader.lines() {
    process(&line?);
}
```

## HashMap: the entry API

`entry()` is the idiomatic way to conditionally insert: it avoids a redundant `contains_key` lookup and is borrow-checker-friendly.

```rust
// Insert only when absent
scores.entry(String::from("Yellow")).or_insert(50);

// Update based on previous value — or_insert returns &mut V
let count = map.entry(word).or_insert(0);
*count += 1;
```

`get` returns `Option<&V>`. For `Copy` values, `.copied()` yields `Option<V>`, pairing cleanly with `.unwrap_or` for a default without a manual deref.

```rust
let score = scores.get(&team_name).copied().unwrap_or(0); // good
let score = *scores.get(&team_name).unwrap();             // panics if absent
```

## HashMap vs BTreeMap

Use `HashMap` for general lookup and `BTreeMap` for sorted traversal or range queries. If both fit the required semantics, compare lookup, scans, updates and memory under the actual key distribution. See [Performance](performance.md).

```rust
let index: HashMap<ByteString, u64> = HashMap::new();      // unordered lookups
let mut voc: BTreeMap<u32, &str> = BTreeMap::new();        // need ordered/range scans
for (_k, v) in voc.range(0..500_000) { print!("{v} "); }
```

## Picking a container

Reach past `Vec`/`HashMap` when the access pattern asks for it — the wrong container shows up as an
O(n) scan in a loop or an allocation per operation.

| Need | Container |
| --- | --- |
| Ordered sequence, index or push/pop at the end | `Vec<T>` |
| Push/pop at **both** ends (queue, ring buffer, BFS) | `VecDeque<T>` |
| "Largest so far", scheduling, top-k | `BinaryHeap<T>` (use `Reverse` for a min-heap) |
| Membership only | `HashSet<T>` / `BTreeSet<T>` |
| Key → value, unordered | `HashMap<K, V>` |
| Key → value, sorted keys or range scans | `BTreeMap<K, V>` |
| Fixed size known at compile time | `[T; N]` stores elements inline. Individual elements can still own allocations. |
| Small lookup table | Compare a linear scan with hashing for the actual keys and hit rate. |

`HashMap` keys need `Eq + Hash`; `BTreeMap` keys need `Ord` and give you `range`, `first_key_value`,
and deterministic iteration order — which also makes tests reproducible. Removing from the middle of
a `Vec` is O(n) with `remove` but O(1) with `swap_remove` when order doesn't matter.

## Vec capacity

For a known and bounded result size, `Vec::with_capacity(n)` starts with length zero and room for at least n elements. Pushing up to that count avoids growth of the vector's own buffer. Elements may allocate independently. Zero-sized elements require no element buffer. See [Memory allocation](memory-allocation.md) for byte budgets and fallible growth.

```rust
let mut workers = Vec::with_capacity(size);
for id in 0..size {
    workers.push(Worker::new(id)); // no reallocation
}
```

Ordinary slice-based reads see the initialized length. For `Read::read` or `recv_from` prepare an initialized byte slice, then consume only the returned prefix.

```rust
let mut request_buf: Vec<u8> = Vec::with_capacity(512); // encoder pushes bytes in
let mut response_buf: Vec<u8> = vec![0; 512];           // recv_from reads len() bytes
let (used, peer) = socket.recv_from(&mut response_buf)?;
process(peer, &response_buf[..used]);
```

Removing elements leaves capacity available for reuse. After a lasting reduction consider `shrink_to_fit`, or replace a disproportionately large empty buffer. Shrinking can leave some spare capacity. Check the effect on subsequent growth and on resident memory.

```rust
self.particles.retain(|p| p.alive);
self.particles.shrink_to_fit(); // only after a lasting size reduction
```

## Strings

`String` does not implement `Index<usize>`: a byte index can't reliably map to a Unicode scalar value, so Rust refuses to return a possibly meaningless byte. Iterate instead.

```rust
for c in "Зд".chars() { println!("{c}"); } // Unicode scalar values
for b in "Зд".bytes() { println!("{b}"); } // raw bytes
let h = s[0];                              // compile error
```

Range slicing (`&s[0..4]`) works on *byte* offsets and **panics at runtime** if a bound falls inside a multi-byte character. Slice only when you know the indices sit on character boundaries.

For appending and concatenation:
- `push_str` takes a `&str`, so the source stays usable: `s1.push_str(s2);` leaves `s2` valid.
- Prefer `format!` over chained `+`. The `+` operator moves its left operand and only accepts `&str` on the right, making chains verbose and ownership-confusing. `format!` borrows every argument and moves nothing.

```rust
let s = format!("{s1}-{s2}-{s3}"); // good
let s = s1 + "-" + &s2 + "-" + &s3; // moves s1, verbose
```

Unicode-correct text handling — grapheme clusters, case folding, non-panicking slicing, parsing,
and buffered I/O — lives in `references/text-and-io.md`.

Use `map(...).collect()` for an owned transformation when the collected value is needed. A streaming consumer or a reusable output can avoid storing the whole result. Check allocations under the workload.

```rust
let steps: Vec<Operation> = input.bytes().map(|b| match b {
    b'0' => Home,
    b'1'..=b'9' => Forward((b - 0x30) as isize * SCALE),
    _ => Noop(b),
}).collect();
```
