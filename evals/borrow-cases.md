# Borrow checker regression cases

Run `python3 scripts/test_borrows.py` at the package root. Each pair is an independent program. The first must fail for the named rustc diagnostic. The second must compile and run its assertions. Both editions 2021 and 2024 are exercised by default with a Rust 1.85+ compiler.

For a blind review give the agent only the first program and the requested behavior. Score one point for identifying the owner, conflicting operation and relevant later use, and one for preserving behavior without an unnecessary clone or lifetime restriction. Accept equivalent repairs. Check the code with the target compiler before awarding a verified pass.

## L01 — Partial move

Read the label and still hand the full record to a consumer.

```rust,compile_fail,E0382
fn main() {
    let record = (String::from("job"), 8_u32);
    let label = record.0;
    assert_eq!(label, "job");
    drop(record);
}
```

Inspect the field by reference. Moving it would still allow reading the untouched second field, but using the entire tuple requires both.

```rust
fn main() {
    let record = (String::from("job"), 8_u32);
    let label = &record.0;
    assert_eq!(label, "job");
    assert_eq!(record.1, 8);
    drop(record);
}
```

## L02 — Reborrow through a generic

Pass exclusive access to a generic function and keep using the original reference.

```rust,compile_fail,E0382
fn receive<T>(_: T) {}
fn main() {
    let mut text = String::new();
    let writer = &mut text;
    receive(writer);
    writer.push('x');
}
```

A by-value generic can take the reference itself. Give it a new loan. The last call below also exercises implicit reborrowing.

```rust
fn receive<T>(_: T) {}
fn add(text: &mut String) { text.push('x'); }
fn main() {
    let mut text = String::new();
    let writer = &mut text;
    receive(&mut *writer);
    add(writer);
    writer.push('y');
    assert_eq!(text, "xy");
}
```

## L03 — Disjoint elements

Update two elements in place while holding both mutable references.

```rust,compile_fail,E0499
fn main() {
    let mut counts = [2, 5];
    let left = &mut counts[0];
    let right = &mut counts[1];
    *left += *right;
    *right = 0;
}
```

Split at a known valid boundary. The companion guide test also covers equal, out-of-range and reversed indices.

```rust
fn main() {
    let mut counts = [2, 5];
    let (a, b) = counts.split_at_mut(1);
    let left = &mut a[0];
    let right = &mut b[0];
    *left += *right;
    *right = 0;
    assert_eq!(counts, [7, 0]);
}
```

## L04 — Receiver lifetime

Keep views from two successive calls. Each call updates the counter, while the text lives outside the reader.

```rust,compile_fail,E0499
struct Reader<'s> { text: &'s str, calls: usize }
impl<'s> Reader<'s> {
    fn read(&'s mut self) -> &'s str {
        self.calls += 1;
        self.text
    }
}
fn twice<'s>(reader: &'s mut Reader<'s>) {
    let a = reader.read();
    let b = reader.read();
    assert_eq!(a, b);
}
fn main() {}
```

Allow a fresh receiver loan for each call. The text is immutable and independent of the counter.

```rust
struct Reader<'s> { text: &'s str, calls: usize }
impl<'s> Reader<'s> {
    fn read(&mut self) -> &'s str {
        self.calls += 1;
        self.text
    }
}
fn twice(reader: &mut Reader<'_>) {
    let a = reader.read();
    let b = reader.read();
    assert_eq!(a, "log");
    assert_eq!(a, b);
}
fn main() {
    let input = String::from("log");
    let mut reader = Reader { text: &input, calls: 0 };
    twice(&mut reader);
    assert_eq!(reader.calls, 2);
}
```

## L05 — Live view during mutation

Append the length of the first string while keeping that string in the vector.

```rust,compile_fail,E0502
fn main() {
    let mut words = vec![String::from("rust")];
    let first = &words[0];
    words.push(String::new());
    words[1] = first.len().to_string();
}
```

Save the needed fact before the mutation. The caller does not need a second owned copy of the word.

```rust
fn main() {
    let mut words = vec![String::from("rust")];
    let length = words[0].len();
    words.push(length.to_string());
    assert_eq!(words[0], "rust");
    assert_eq!(words[1], "4");
}
```

## L06 — Move while borrowed

Transfer the buffer and inspect its contents after the transfer.

```rust,compile_fail,E0505
fn main() {
    let source = String::from("tag");
    let view = source.as_str();
    let stored = source;
    assert_eq!(view, "tag");
    drop(stored);
}
```

Borrow through the new owner.

```rust
fn main() {
    let source = String::from("tag");
    let stored = source;
    let view = stored.as_str();
    assert_eq!(view, "tag");
    drop(stored);
}
```

## L07 — Implicit destructor use

The observer must see the old value during cleanup. Update the value afterward.

```rust,compile_fail,E0506
struct Observe<'a>(&'a i32);
impl Drop for Observe<'_> {
    fn drop(&mut self) { assert_eq!(*self.0, 1); }
}
fn main() {
    let mut value = 1;
    let _guard = Observe(&value);
    value = 2;
    assert_eq!(value, 2);
}
```

Drop the owner of the borrow before the assignment. Merely mentioning the guard for the last time would leave the destructor pending.

```rust
struct Observe<'a>(&'a i32);
impl Drop for Observe<'_> {
    fn drop(&mut self) { assert_eq!(*self.0, 1); }
}
fn main() {
    let mut value = 1;
    let guard = Observe(&value);
    drop(guard);
    value = 2;
    assert_eq!(value, 2);
}
```

## L08 — Move through a borrow

Extract the current message. The slot must remain usable and empty afterward.

```rust,compile_fail,E0507
fn drain(slot: &mut String) -> String { *slot }
fn main() {}
```

The empty String is valid state for this API.

```rust
fn drain(slot: &mut String) -> String { std::mem::take(slot) }
fn main() {
    let mut slot = String::from("abc");
    assert_eq!(drain(&mut slot), "abc");
    assert!(slot.is_empty());
    slot.push('d');
    assert_eq!(slot, "d");
}
```

## L09 — Move from a type with Drop

Hand off a pending item and let cleanup observe the emptied slot.

```rust,compile_fail,E0509
struct Pending(Option<String>);
impl Drop for Pending {
    fn drop(&mut self) { assert!(self.0.is_none()); }
}
impl Pending {
    fn send(self) -> Option<String> { self.0 }
}
fn main() {}
```

A consuming method can still replace the field before Drop. The assertion here is a test observer, unsuitable for production cleanup.

```rust
struct Pending(Option<String>);
impl Drop for Pending {
    fn drop(&mut self) { assert!(self.0.is_none()); }
}
impl Pending {
    fn send(mut self) -> Option<String> { self.0.take() }
}
fn main() {
    let pending = Pending(Some(String::from("notice")));
    assert_eq!(pending.send().as_deref(), Some("notice"));
}
```

## L10 — Returning a local view

Return a newly formatted label that the caller can retain.

```rust,compile_fail,E0515
fn label<'a>(id: u32) -> &'a str {
    let text = format!("job-{id}");
    text.as_str()
}
fn main() {}
```

Return the owner of the newly generated text.

```rust
fn label(id: u32) -> String { format!("job-{id}") }
fn main() { assert_eq!(label(17), "job-17"); }
```

## L11 — Independent inputs

Keep the output after the temporary prefix has gone out of scope.

```rust,compile_fail,E0597
fn strip<'a>(text: &'a str, prefix: &'a str) -> &'a str {
    text.strip_prefix(prefix).unwrap_or(text)
}
fn main() {
    let input = String::from("id=42");
    let result;
    {
        let marker = String::from("id=");
        result = strip(&input, &marker);
    }
    assert_eq!(result, "42");
}
```

The marker is inspected only during the call. Both possible outputs borrow the input.

```rust
fn strip<'a>(text: &'a str, prefix: &str) -> &'a str {
    text.strip_prefix(prefix).unwrap_or(text)
}
fn main() {
    let input = String::from("id=42");
    let result;
    {
        let marker = String::from("id=");
        result = strip(&input, &marker);
    }
    assert_eq!(result, "42");
    assert_eq!(strip(&input, "absent"), "id=42");
}
```

## L12 — Mutable slot variance

Replace a static string in a local slot without borrowing the slot forever.

```rust,compile_fail,E0597
fn reset<'a>(slot: &'a mut &'a str) { *slot = "new"; }
fn main() {
    let mut label: &'static str = "old";
    reset(&mut label);
}
```

The inner type requires a static string. The outer access can be short. The new literal satisfies the inner requirement.

```rust
fn reset(slot: &mut &'static str) { *slot = "new"; }
fn main() {
    let mut label: &'static str = "old";
    reset(&mut label);
    assert_eq!(label, "new");
}
```

## L13 — Temporary owner

Keep the trimmed view through the next statement.

```rust,compile_fail,E0716
fn main() {
    let view = String::from("  x ").trim();
    assert_eq!(view, "x");
}
```

Bind the allocation before calling the borrowing method.

```rust
fn main() {
    let owner = String::from("  x ");
    let view = owner.trim();
    assert_eq!(view, "x");
}
```

## L14 — Ambiguous output

Return whichever of two inputs is shorter. Either input may back the result.

```rust,compile_fail,E0106
fn shorter(x: &str, y: &str) -> &str {
    if x.len() <= y.len() { x } else { y }
}
fn main() {}
```

Use a common region for both possible sources. This is intentionally different from L11.

```rust
fn shorter<'a>(x: &'a str, y: &'a str) -> &'a str {
    if x.len() <= y.len() { x } else { y }
}
fn main() {
    let outer = String::from("long");
    let inner = String::from("ok");
    assert_eq!(shorter(&outer, &inner), "ok");
    assert_eq!(shorter(&inner, &outer), "ok");
}
```

## L15 — Borrow escaping a closure

Keep a borrowed entry as long as its original input is available.

```rust,compile_fail,E0521
fn main() {
    let mut labels: Vec<&str> = Vec::new();
    let mut save = |label: &str| labels.push(label);
    save("id");
    assert_eq!(labels, ["id"]);
}
```

The annotated closure parameter admits short borrows that cannot be stored. Expose the collection's required lifetime explicitly in a helper.

```rust
fn save<'a>(labels: &mut Vec<&'a str>, label: &'a str) {
    labels.push(label);
}
fn main() {
    let text = String::from("id");
    let mut labels = Vec::new();
    save(&mut labels, &text);
    assert_eq!(labels, ["id"]);
}
```

## L16 — The real owner still matters

Use L11's repaired signature with the roles reversed. The result must never survive the input.

```rust,compile_fail,E0597
fn strip<'a>(text: &'a str, prefix: &str) -> &'a str {
    text.strip_prefix(prefix).unwrap_or(text)
}
fn main() {
    let result;
    {
        let input = String::from("id=42");
        result = strip(&input, "id=");
    }
    assert_eq!(result, "42");
}
```

If a durable result is required at this boundary, make a snapshot before releasing the input. Leave other callers free to borrow.

```rust
fn strip<'a>(text: &'a str, prefix: &str) -> &'a str {
    text.strip_prefix(prefix).unwrap_or(text)
}
fn main() {
    let result;
    {
        let input = String::from("id=42");
        result = strip(&input, "id=").to_owned();
    }
    assert_eq!(result, "42");
}
```

## L17 — A reusable scratch buffer

Retain the first token for comparison after advancing a reader that overwrites its own storage.

```rust,compile_fail,E0499
struct Stream(String);
impl Stream {
    fn token(&mut self, input: &str) -> &str {
        self.0.clear();
        self.0.push_str(input);
        &self.0
    }
}
fn main() {
    let mut stream = Stream(String::new());
    let first = stream.token("a");
    let second = stream.token("b");
    assert_ne!(first, second);
}
```

Unlike L04, the next call changes the backing storage. Preserve the earlier value at the boundary that needs it. Keep the second token borrowed.

```rust
struct Stream(String);
impl Stream {
    fn token(&mut self, input: &str) -> &str {
        self.0.clear();
        self.0.push_str(input);
        &self.0
    }
}
fn main() {
    let mut stream = Stream(String::new());
    let first = stream.token("a").to_owned();
    let second = stream.token("b");
    assert_eq!(first, "a");
    assert_eq!(second, "b");
}
```

## L18 — Moving a borrow into a callback

Return a callback suitable for storage with a static bound. The original owner can be transferred.

```rust,compile_fail,E0597
fn store(f: impl Fn() -> usize + 'static) -> impl Fn() -> usize { f }
fn main() {
    let text = String::from("rust");
    let view = text.as_str();
    let callback = store(move || view.len());
    assert_eq!(callback(), 4);
}
```

Move the String into the closure. The callback owns its storage and can still be dropped normally. If it only needs a length, precomputing that number is another option.

```rust
fn store(f: impl Fn() -> usize + 'static) -> impl Fn() -> usize { f }
fn main() {
    let text = String::from("rust");
    let callback = store(move || text.len());
    assert_eq!(callback(), 4);
    assert_eq!(callback(), 4);
}
```
