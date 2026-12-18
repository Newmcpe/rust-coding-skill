# Smart Pointers

Choosing Box, Rc/Arc, RefCell/Cell, Weak, Deref, and Drop to model ownership, sharing, and mutability correctly.

## Choosing a pointer

Pick the lightest type that expresses your real ownership and mutability needs. Default to single ownership and compile-time borrow checking; add sharing and interior mutability only when the data structure genuinely requires them.

- `Box<T>` gives a single owner and indirection, typically with a heap allocation.
- `Rc<T>` gives shared ownership on one thread. Shared handles give shared access.
- `Arc<T>` — shared ownership across threads (atomic refcount).
- `RefCell<T>` uses runtime borrow tracking. `Cell<T>` supports replacement and copying through shared access without borrow guards. Both are single-threaded for shared access.
- `Mutex<T>` / `RwLock<T>` — interior mutability across threads.
- `Weak<T>` — non-owning reference that breaks cycles.

Common compositions: `Rc<RefCell<T>>` can represent shared ownership of an independently useful,
single-threaded object; `Arc<Mutex<T>>` is a thread-safe counterpart when shared mutation is truly
required. They are usually a poor representation of graph topology: each traversal then pays
reference-count and runtime-borrow costs, mutation becomes re-entrant and panic-prone, and cycles
complicate lifetime reasoning. For graph-shaped data, read `arena-graphs.md` first.

Use reference counting when several owners need the same allocation. If a method holds a borrow too long, first separate its receiver lifetime from any stored references. See [Lifetime design](lifetime-design.md).

The nesting order encodes meaning precisely: `Rc<RefCell<Vec<T>>>` shares one mutable vector; `Rc<Vec<RefCell<T>>>` shares a fixed vector whose elements mutate independently. Choose the layout that matches the invariant you want.

## Box: heap allocation and known size

`Box<T>` provides owned indirection, which gives recursive nodes a finite size. A Box can move between owners while the allocation stays put. Boxing a reference preserves its original lifetime.

```rust
// Idiomatic: pointer indirection gives the type a finite size
enum List {
    Cons(i32, Box<List>),
    Nil,
}

// Avoid: recursive type has infinite size (E0072)
enum List {
    Cons(i32, List),
    Nil,
}
```

### Box::leak for program-lifetime values

Prefer an owner, `OnceLock` or `LazyLock` for long-lived state. `Box::leak` intentionally gives up automatic deallocation and cannot extend the life of borrowed data inside the allocation. A static view is possible only when the contents can live that long. Reserve this choice for a documented program-lifetime allocation.

```rust
let config: &'static Config = Box::leak(Box::new(load_config()));
```

### Box::pin for oversized async futures

An async future stores state needed across suspension points. Check the concrete size and number of live instances. A source-level move need not generate a physical copy. Try reducing live state before boxing. `Box::pin` adds indirection and usually allocates, while erasing the type behind `dyn Future` is a separate choice. See [Memory allocation](memory-allocation.md).

```rust
let f: Pin<Box<dyn Future<Output = ()>>> = Box::pin(large_async_fn());
f.await;
```

## Interior mutability: prefer compile-time checks

`RefCell<T>` tracks borrows at runtime. Overlapping mutable borrows panic with `borrow_mut` or return an error with `try_borrow_mut`. `Cell<T>` avoids loaning out the contents through a shared reference. It supports replacement and copying out Copy values. Neither type is Sync. Prefer ordinary borrowing when it fits.

The legitimate use is when a trait forces `&self` but the implementation must record state — for example mock objects:

```rust
// Idiomatic: &self receiver mutates internal state via RefCell
struct MockMessenger {
    sent: RefCell<Vec<String>>,
}
impl Messenger for MockMessenger {
    fn send(&self, msg: &str) {
        self.sent.borrow_mut().push(msg.to_string());
    }
}
```

When an Rc or Arc is unique, `get_mut` can provide exclusive access. `make_mut` supports copy-on-write when the type permits it. Use an interior mutability primitive only when other shared owners really need to see the same mutation.

```rust
let value = Rc::new(RefCell::new(5));
*value.borrow_mut() += 10;
```

Keep each `borrow_mut()` guard in the tightest scope possible. A live `RefMut` aliased by a second `borrow_mut()` panics at runtime, so drop the first guard (end its block) before taking the next.

```rust
// Idiomatic: guard dropped before the next borrow
{
    let mut inner = cell.borrow_mut();
    inner.freq -= 12.34;
}
let mut inner2 = cell.borrow_mut();

// Avoid: two live mutable borrows — panics
let mut a = cell.borrow_mut();
let mut b = cell.borrow_mut(); // already mutably borrowed
```

That said, do not contort signatures with many lifetime parameters just to avoid reference counting. `Arc<Mutex<T>>` can be the clearest model for shared mutable state — reach for it deliberately, not only as a last resort.

## Rc/Arc: shared ownership and clone semantics

`Rc::clone(&a)` and `Arc::clone(&a)` make sharing explicit. These operations increment a reference count and extend allocation lifetime. An atomic count can become a point of contention. For final strong and weak release see [Locks and lifetimes](locks-and-lifetimes.md).

```rust
// Idiomatic: clearly a refcount bump
let b = Rc::clone(&a);

// Avoid: reads like an expensive deep clone
let b = a.clone();
```

### Arc for shared application state

If the handler needs an independent owner of the whole application state, accept an `Arc<AppState>`. Pass a borrow or the specific service to helpers. Move the handle into a task when the caller can give it up. Check what the framework already clones. Borrowing through an existing Arc does not increment the count.

A by-value clone of a struct with four Arc fields normally clones four handles. Cloning an outer Arc increments only its own strong count. Independent fields are appropriate when callers need different subsets or release schedules. One bundle can retain unrelated resources. See [Shared state](shared-state.md) for a comparison and a test of both lifetimes.

```rust
// Idiomatic: state passed in, dependency visible
let app_state = Arc::new(AppState::new(service));

pub async fn create_job(
    state: Arc<AppState>,
    input: CreateJob,
) -> Result<impl warp::Reply, warp::Rejection> { /* ... */ }

// Avoid: hidden global dependency
static DB: Lazy<Pool<Postgres>> = Lazy::new(|| /* ... */);
```

## One-time initialization: `OnceLock` and `LazyLock`

For a value computed once and then shared for the rest of the program — a compiled regex, a parsed
config, a connection pool — `std` has the primitives; `lazy_static` and `once_cell` are no longer
needed. `LazyLock` initializes on first deref, `OnceLock` lets you supply the value later (useful
when initialization needs arguments that aren't available at load time).

```rust
// Idiomatic — initialized once, on first use, thread-safely
static PATTERN: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"^\d{4}-\d{2}-\d{2}$").expect("static pattern is valid"));

static CONFIG: OnceLock<Config> = OnceLock::new();
pub fn config() -> &'static Config {
    CONFIG.get_or_init(Config::from_env)
}

// Avoid — re-parses on every call, and references to `static mut` are denied by default in edition 2024
fn pattern() -> Regex { Regex::new(r"...").unwrap() }
```

These static examples can yield static references. A field borrows for the lifetime of its owner. A panicking `OnceLock::get_or_init` leaves the cell uninitialized for retry. A panicking `LazyLock` initializer poisons it permanently. Avoid recursive initialization.

## Cow: borrow until you must own

A `Cow` can borrow a valid UTF-8 string and own a replacement if decoding requires it. Take a borrowed `CStr` once the boundary has established its lifetime and terminator. Keep the owner alive through the final use. See [FFI contracts](ffi-contracts.md).

```rust
use std::borrow::Cow;
use std::ffi::CStr;

pub fn display_name(name: &CStr) -> Cow<'_, str> {
    name.to_string_lossy()
}
```

## Weak: break reference cycles

`Rc`/`Arc` cycles keep strong counts above zero forever, leaking memory; Rust does not detect them.
`Weak` can model a non-owning observer or back-reference when the objects already require shared
ownership. It should not be the default way to encode a graph or tree with cross-links; an arena with
ID edges is usually simpler and makes topology explicit. See `arena-graphs.md`.

```rust
// Idiomatic: owning down, non-owning back-reference up
struct Node {
    parent: RefCell<Weak<Node>>,
    children: RefCell<Vec<Rc<Node>>>,
}

// Avoid: parent <-> child both owning — never freed
struct Node {
    parent: RefCell<Rc<Node>>,
    children: RefCell<Vec<Rc<Node>>>,
}
```

A `Weak` may already be dead, so always `upgrade()` and handle `None`:

```rust
if let Some(parent) = leaf.parent.borrow().upgrade() {
    // use parent
}
```

## Deref: make custom pointers transparent

Implement `Deref` (and `DerefMut`) so a custom pointer behaves like a reference: it enables `*` and deref coercion. Coercion chains are resolved at compile time with zero runtime cost, so prefer it over manual `*&` juggling.

Implement it **only for types that really are pointers to their target**. Using `Deref` to inherit an
inner type's methods onto a wrapper (the "`Deref` polymorphism" anti-pattern) produces an API where
method resolution is invisible, `Self`-returning methods hand back the wrong type, and trait bounds
never see the borrowed methods. Delegate explicitly instead, or expose the inner value through a
named accessor — see `api-guidelines-checklist.md` (C-DEREF).

```rust
use std::ops::Deref;
impl<T> Deref for MyBox<T> {
    type Target = T;
    fn deref(&self) -> &T {
        &self.0
    }
}

// Coercion: &MyBox<String> -> &String -> &str, automatically
hello(&m);
```

For a custom contiguous buffer, deref to a slice (`Deref<Target=[T]>` + `DerefMut`) to inherit the entire slice API — `len`, indexing, `iter`, `sort`, `binary_search` — without re-implementing any of it.

## Drop: deterministic, RAII-style cleanup

Use owning fields to release resources on normal scope exit, early return and unwinding. Destructors can be skipped, for example on abort or when an owner is forgotten. Treat this as a safety constraint if the type wraps raw data. Local variables in a block usually drop in reverse declaration order, while fields drop in declaration order after the object's own destructor.

Call `drop(guard)` to release an owned guard early. Dropping a reference to it leaves the guard in place. If Drop observes borrowed state, keep its owner valid through the guard's destruction. See [Ownership and borrowing](ownership-borrowing.md).

When shutdown can fail or must await a result, expose an explicit operation that reports failure. Keep the destructor non-panicking and avoid performing the same operation twice. For example, take the resource out of an Option before explicitly releasing it. Design what happens if that operation fails or gets cancelled. For a thread pool, close all job senders and join on an explicit supervisor path as described in [Concurrency](concurrency.md).

### Move a field out from behind `&mut`

To extract a non-Copy field through a mutable reference, leave a valid state. For an optional resource use `Option::take`. If absence is invalid, consider an explicit replacement or a consuming API.

```rust
struct Worker {
    thread: Option<thread::JoinHandle<()>>,
}
if let Some(thread) = worker.thread.take() {
    thread.join().unwrap();
}
```

## Buffer writes to batch syscalls

Each `write()` on a raw `File` can become a syscall. For many small sequential writes, wrap the writer in `BufWriter` so writes accumulate in a user-space buffer and flush in larger chunks. Hold the `BufWriter` for the burst, then let it drop (or `flush()`) to commit.

```rust
let mut f = BufWriter::new(&mut self.f);
f.write_u32::<LittleEndian>(checksum)?;
f.write_u32::<LittleEndian>(key_len as u32)?;
f.write_all(&tmp)?;
```

## Unsafe smart-pointer internals

When hand-writing a reference-counted pointer:

- A `NonNull<T>` is non-null and covariant in T. Check whether the representation needs invariance before exposing mutation and establish validity separately.
- Use `PhantomData` to model logical ownership or borrowing omitted by raw fields. Check variance, drop checking and auto traits separately. A marker cannot validate a pointer.
- Never rely on a destructor running to uphold a safety invariant. `mem::forget` is safe and can skip any `Drop`, so design so a skipped destructor leaks at worst — never causes UB.

```rust
pub struct Arc<T> {
    ptr: NonNull<ArcInner<T>>,
    phantom: PhantomData<ArcInner<T>>,
}
```

For allocation measurements prefer an external profiler. A custom `GlobalAlloc` implementation must satisfy its allocation and layout contracts on every path and must never unwind. Output, formatting, locks and thread-local access can allocate recursively, block or panic. A recursion flag alone cannot establish those guarantees. Review hooks and cleanup using [Unsafe Rust](unsafe-ffi.md).
