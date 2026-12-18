# Concurrency

Decide who owns each write, when results become visible and how workers finish. Follow [Shared state](shared-state.md) before choosing a lock or adding Arc clones.

## Spawning threads

`thread::spawn` requires its closure to be `'static`, because the new thread may outlive the scope that created it. Borrowing local data into it is rejected; use a `move` closure to transfer ownership of captured values into the thread, then check `Send` independently. Moving an `Rc` fails that bound. Moving a short borrow preserves its lifetime.

```rust
// Idiomatic
let v = vec![1, 2, 3];
let handle = thread::spawn(move || println!("{v:?}"));
handle.join().unwrap();

// Avoid
let v = vec![1, 2, 3];
thread::spawn(|| println!("{v:?}")); // closure may outlive `v`
```

Keep the `JoinHandle` and `join()` it. Returning from `main` exits the entire program even while other threads are still running, so unjoined work is silently lost. `join()` blocks until the thread finishes and surfaces a thread's panic as an `Err`; return a value out of a thread by returning it from the closure and reading it from `join()`'s `Ok`.

```rust
let t = thread::spawn(move || numbers.iter().sum::<u64>());
let total = t.join().unwrap();
```

When you need a stack size, a thread name (shown in panic messages and debuggers), or to handle spawn failure instead of panicking, build with `thread::Builder::new()` — bare `thread::spawn` panics if the OS can't create the thread, whereas `Builder::spawn` returns an `io::Result`.

To join a `Vec<JoinHandle>`, iterate by value (`for h in handles`) or drain with `while let Some(h) = handles.pop()` — `join()` consumes the handle, so iterating by `&` fails with E0507 (cannot move out behind a shared reference).

When threads provably won't outlive the current scope, use `thread::scope` instead of `spawn` + `move` + manual `join`. Scoped threads carry no `'static` bound, so they can borrow local variables by reference, and every unjoined thread is automatically joined when the scope closes — no leaked handles, no forced ownership transfer. The borrow checker still applies inside the scope: concurrent shared (`&`) borrows of unmodified data are allowed, but two threads taking `&mut` to the same local is a compile error.

```rust
let data: Vec<i32> = (1..=3).collect();
thread::scope(|s| {
    s.spawn(|| println!("len {}", data.len()));
    s.spawn(|| data.iter().sum::<i32>());
});
```

Bound CPU worker counts and measure throughput on the target workload. The best count depends on
simultaneous multithreading, blocking, memory bandwidth, and the scheduler; physical-core count is
a starting hypothesis, not a rule. Avoid one OS thread per work item. Prefer Rayon or a bounded
pool and benchmark representative work before fixing a pool size.

## Message passing

Use channels when ownership can move between producers and consumers; use shared state when several
operations must observe or update one coherent value. Channels can simplify application-level lock
ordering, but their implementations still synchronize and can block or contend. Choose from the
communication shape, back-pressure needs, shutdown behavior, and required consistency rather than
treating either channels or `Arc<Mutex<T>>` as universally preferable.

`send` takes ownership of its argument, so using the value afterward is a compile-time use-after-move error — exactly the guarantee that prevents the receiver and sender touching the same value concurrently.

```rust
tx.send(val).unwrap();
// val is moved; touching it here is a compile error
```

Consume the receiver as an iterator instead of a manual `recv()` loop. Iteration yields each message and ends cleanly when all senders are dropped, with no explicit termination branch.

```rust
// Idiomatic
for received in rx {
    println!("Got: {received}");
}

// Avoid
loop {
    match rx.recv() {
        Ok(msg) => println!("{msg}"),
        Err(_) => break,
    }
}
```

For multiple producers, `tx.clone()` once per thread; all clones feed the single receiver. The same `tx` cannot be moved into two threads.

Make the message type an `enum`. It gives exhaustiveness checking, a compact representation, and self-documenting variants — far better than stringly-typed or raw-byte messages that must be parsed and offer no type safety.

```rust
enum Work { Task(Job), Shutdown }
match rx.recv().unwrap() {
    Work::Task(j) => run(j),
    Work::Shutdown => return,
}
```

Signal shutdown with a dedicated message, not a side-channel `AtomicBool` polled in a busy loop. A poison-pill (one `Shutdown` per worker, or dropping the sender so `recv()` returns `Err`) flows through the same channel, preserving ordering and giving deterministic exit. Dropping the sender is idiomatic when you have one consumer; a per-worker sentinel makes intent explicit when you have many.

For out-of-order results, an aggregator can use initialized `Option<T>` slots and validated indices to preserve order. `Vec::with_capacity(n)` alone creates no indexable slots. Account for missing, repeated and failed results. Bound pending output in bytes as well as by item count. See [Memory allocation](memory-allocation.md).

## Shared state: Arc and Mutex

For temporary access, use a shared borrow in a scope. For independent ownership across threads, `Arc<T>` generally requires `T: Send + Sync`. The reference count protects the lifetime of the value. Check the contents' access rules independently. Give each worker its own mutable state where possible.

For an exact total needed only after completion, let workers return partial results and merge after joining. For in-place processing, `chunks_mut` can give workers disjoint slices. See the [comparison program](../evals/sharing.rs). The following mutex demonstrates a protected update. A one-off result can also be returned directly by the worker.

```rust
// Multi-threaded shared mutability
let counter = Arc::new(Mutex::new(0));
let c2 = Arc::clone(&counter);
thread::spawn(move || *c2.lock().unwrap() += 1).join().unwrap();

// Single-threaded shared mutability
let v = Rc::new(RefCell::new(vec![]));
```

An owned `RefCell<T>` can move to another thread when T is Send. It cannot be shared via `&RefCell<T>` across threads. For guard bounds and handoff, see `references/locks-and-lifetimes.md`.

Avoid `static mut`; reading or writing it needs `unsafe` and races under concurrent access. Use a `static COUNTER: Mutex<u32> = Mutex::new(0)` or an atomic instead.

## Lock discipline

A shared `Mutex<T>` protects an invariant while its guard is held. Limit guard lifetime to the operations that must stay together. With exclusive `&mut Mutex<T>`, consider `get_mut` and handle poisoning. With ownership, `into_inner` can recover the value. Neither requires acquiring a shared guard.

```rust
// Idiomatic — guard dropped at the inner brace, before unrelated work
fn add(&self, delta: i32) {
    { *self.value.lock().unwrap() += delta; }
    // more work without holding the lock
}

// Avoid — lock held for the rest of the function
fn add(&self, delta: i32) {
    let mut v = self.value.lock().unwrap();
    *v += delta;
    // ...
}
```

Use a `let` binding, not `while let`, when receiving from a `Mutex`-guarded channel: a `while let` keeps the guard temporary alive for the whole loop body, holding the lock across the job and starving other workers. A `let` statement drops the temporary at its `;`.

```rust
// Idiomatic — lock released before the job runs
let job = receiver.lock().unwrap().recv().unwrap();
job();

// Avoid — lock held for the entire job
while let Ok(job) = receiver.lock().unwrap().recv() {
    job();
}
```

Further deadlock-avoidance rules:

- Release guards before unrelated callbacks, waits or expensive operations. If a public API intentionally lends a guard, document the critical section, lock order and reentrancy rules.
- Protect a coupled update with one transaction, such as a short mutex or a single owning task. Keep unrelated immutable data and independently owned work outside that critical section.

```rust
// Idiomatic
struct GameServer { state: Mutex<GameState> }
// Avoid — two locks acquired in differing orders deadlock
struct GameServer {
    players: Mutex<HashMap<String, Player>>,
    games: Mutex<HashMap<GameId, Game>>,
}
```

**Mutex poisoning.** Treat a poisoned standard mutex as a warning about inconsistent state. `into_inner()` recovers the guard without repairing the data. Validate or restore invariants before reuse. Poisoning can be skipped and cannot underpin safety.

## Waiting without spinning: `Condvar` and parking

A thread that waits by re-locking a `Mutex` in a loop burns a core and starves the thread it is
waiting on. `Condvar` puts the waiter to sleep and releases the mutex atomically, so the notifier
can actually make progress.

```rust
// Idiomatic — sleeps until notified; the closure re-checks on every wake
let (lock, cvar) = &*shared;
let mut queue = lock.lock().expect("queue mutex poisoned");
queue = cvar.wait_while(queue, |q| q.is_empty()).expect("queue mutex poisoned");
let job = queue.pop_front();

// Avoid — burns CPU and holds the lock most of the time
loop {
    if let Some(job) = lock.lock().unwrap().pop_front() { break job; }
}
```

Always re-check the condition after waking (`wait_while` does it for you): wakeups can be spurious,
and another thread may have taken the item first. `notify_one` for a work queue where any waiter will
do, `notify_all` for a state change everyone must observe. Parking stores at most one wake token per
thread. Multiple unpark calls can coalesce and park can return spuriously. Keep a separate predicate,
loop on it, and account for other code consuming the token. A timeout alone cannot fix a lost wake.

## Atomics and memory ordering

Use `std::sync::atomic` for state whose complete invariant fits an atomic operation, such as an
independent metric or a one-word state machine. Use a lock when multiple fields or multiple steps
must change together. A flag that publishes other data is a synchronization protocol, not a
"plain flag", and its ordering must make those writes visible.

```rust
let counter = Arc::new(AtomicUsize::new(0));
counter.fetch_add(1, Ordering::Relaxed); // only the numeric total matters
```

Do not choose an ordering by trying progressively stronger variants until a test passes. If the
protocol is not understood, use a mutex, channel, or established synchronization primitive. In
low-level atomic code, first write down the required happens-before edges and then select the weakest
ordering that establishes them. `SeqCst` adds a single global order for sequentially consistent
operations; it does not create a missing synchronization edge. A Release operation publishes earlier
writes only to an Acquire operation that observes that release or its release sequence.

An incorrect ordering can produce stale or logically impossible results. It becomes undefined
behavior when the broken protocol permits conflicting non-atomic accesses without a happens-before
relationship. `Relaxed` is suitable when only the atomic value matters, such as an approximate
metric; it does not publish separate data.

Prefer a dedicated fetch operation when it exactly matches the update. Hardware may implement it with retries. For bounded counters and publication see `references/atomic-protocols.md`.

Use compare-and-exchange for a conditional atomic update. Weak CAS may fail spuriously. Retry it only where the loop handles that case.

```rust
// Idiomatic — single atomic check-and-set, weak inside the retry loop.
// Acquire on success pairs with the Release in unlock(); the failure
// ordering can be Relaxed here because failure only retries and never reads protected data.
loop {
    match lock.compare_exchange_weak(false, true, Ordering::Acquire, Ordering::Relaxed) {
        Ok(_) => break,
        Err(_) => std::hint::spin_loop(),
    }
}
// ... critical section ...
lock.store(false, Ordering::Release); // publishes the section's writes

// Avoid — TOCTOU: another thread can slip in between load and store
while lock.load(Ordering::Acquire) {}
lock.store(true, Ordering::Release);
```

An atomic spin loop implementing mutual exclusion is still a lock. Test whether ownership or partitioning can eliminate the shared update first. When coordination remains, prefer a standard primitive with the required semantics. A custom algorithm also needs a progress argument, a lifetime proof and measurements. See [Shared state](shared-state.md).

**Watch for false sharing.** Independent writes to one cache line can cause cache traffic between cores. Compare per-worker accumulation and padding against a shared counter on the target workload.

```rust
// Idiomatic — per-thread accumulation, one merge at the end
let total: u64 = handles.into_iter().map(|h| h.join().expect("worker panicked")).sum();

// Avoid — every increment invalidates the other threads' cache line
counters[thread_id].fetch_add(1, Ordering::Relaxed);
```

**Prove ordering choices, don't guess them.** `SeqCst` is not a correctness argument: it can hide
which happens-before edge the protocol relies on, and it does not make a missing edge appear.
When you relax, write the pairing down in a comment (`// Release here pairs with the Acquire in
pop()`). Use Loom to model the small protocol and Miri to detect undefined behavior exercised by
tests; neither tool replaces the proof.
`fetch_update` expresses a read-modify-write loop without hand-rolling `compare_exchange_weak`.

## Testing and debugging concurrent code

Don't try to flush out races only by running a test ten thousand times; rare interleavings may never
appear. Loom deterministically explores executions that are visible through its replacement sync,
atomic, and thread types. Keep models small and assert the invariant under `loom::model`. Operations
hidden in ordinary `std` types are invisible to Loom, large models may require bounds, and Loom
cannot represent every behavior allowed by relaxed ordering. Report a passing model with those
limits rather than as proof of every possible execution.

Don't debug with `println!`. Each call acquires the stdout `Mutex`, adding a synchronization point that can mask the very race you are chasing (a Heisenbug). Use `tracing` or a per-thread in-memory ring buffer instead.

## Data parallelism with rayon

For data-parallel work, compare a sequential baseline, disjoint scoped workers and a suitable thread pool. Rayon can split work across its pool. Check whether iteration order, error selection and any shared side effects remain acceptable.

```rust
use rayon::prelude::*;
let results: Vec<_> = items.into_par_iter().map(process).collect();
```

Use independent output regions or per-worker accumulation followed by a merge. Bound parallelism and measure scheduling, shared cache traffic and temporary memory. Avoid serializing the inner step through a shared vector behind a mutex.

## Async/await

Async is I/O-bound concurrency and has its own failure modes — cancellation safety, blocking the
executor, locks held across `.await`, `Send` bounds on trait futures. See `references/async.md`.
The short version: async tasks for waiting, threads or rayon for computing, and never mix the two on
one thread.

## Signal handlers

A signal handler runs asynchronously, can interrupt or block other deliveries of the same signal, and must do the absolute minimum. Set a flag and return; do all real cleanup in the main loop that polls the flag. Heavy work inside a handler risks re-entrancy, missed signals, and deadlock.

```rust
use std::sync::atomic::{AtomicBool, Ordering};
static SHUT_DOWN: AtomicBool = AtomicBool::new(false);

fn handle_signal(_: i32) {
    SHUT_DOWN.store(true, Ordering::Relaxed); // AtomicBool, not `static mut` — a plain bool write here is a data race
}
// main loop:
while !SHUT_DOWN.load(Ordering::Relaxed) { do_work(); }
```

Prevent duplicate process instances with a single-instance lock keyed on a stable machine-derived identifier, rather than trusting the OS or a scheduler (cron may launch a fresh instance every minute, racing your shared state) to enforce single execution.

## Building a thread pool

A pool bounds concurrency: spawning one thread per request invites DoS via resource exhaustion. Fix the size and feed work through a shared channel.

Bound the job type as `FnOnce() + Send + 'static` — `FnOnce` because each job runs once, `Send` to cross the thread boundary, `'static` because the worker may outlive the submitting frame.

```rust
pub fn execute<F>(&self, f: F)
where F: FnOnce() + Send + 'static { /* ... */ }
```

The receiver is single-consumer, not `Clone` and not `Sync`, so share it as `Arc<Mutex<Receiver<T>>>`: `Arc` for shared ownership, `Mutex` so exactly one worker dequeues at a time.

```rust
let receiver = Arc::new(Mutex::new(receiver));
for id in 0..size {
    workers.push(Worker::new(id, Arc::clone(&receiver)));
}
```

Receive into a local variable inside a block so the guard drops before matching and running a job. Close every sender before joining workers. Join from a supervisor outside the pool and report worker failures through explicit shutdown. Avoid panicking during Drop.

```rust
fn shutdown(mut self) -> thread::Result<()> {
    drop(self.sender.take());
    let mut result = Ok(());
    for worker in &mut self.workers {
        if let Some(t) = worker.thread.take() {
            result = result.and(t.join());
        }
    }
    result
}
```

## Implementing Send and Sync (unsafe)

Let the compiler derive `Send` and `Sync` from the fields when possible. An unjustified manual implementation can let safe code cause undefined behavior. Prove transfer and final destruction on another thread for `Send`, and all uses through shared references across threads for `Sync`. Check each generic bound and the foreign library's thread and callback rules. See [FFI contracts](ffi-contracts.md).

```rust
// Required bounds for the standard Arc with its default allocator.
fn require_send_sync<T: Send + Sync>() {}
fn check_arc<T: Send + Sync>() {
    require_send_sync::<std::sync::Arc<T>>();
}
```

`NonNull<T>` encodes non-nullness and is covariant in T. Like raw pointers it implements neither Send nor Sync automatically. Check variance, aliasing, destruction and ownership independently before adding any unsafe implementation.

For reference counts, prove overflow prevention, last-drop ordering and weak upgrades together. See `references/locks-and-lifetimes.md` before implementing a custom pointer.
