# Async

Async Rust is concurrency for I/O-bound work: many tasks waiting on sockets, timers, and processes,
multiplexed onto a few threads. `concurrency.md` covers threads, channels, and atomics; this file
covers futures, tasks, and the failure modes specific to them.

## Async or threads

Async tasks are usually much lighter than OS threads, but their costs depend on the runtime,
allocator, hardware, and workload. Use async when many operations spend time waiting. Long CPU-bound
work between `.await` points delays other tasks on the executor; use Rayon, dedicated threads, or a
bounded blocking pool when measurement shows that work should be offloaded.

## Futures are lazy; tasks are what run

An `async fn` returns a `Future` that does nothing until it is polled — futures are `#[must_use]`
for exactly this reason. Awaiting inline is *sequential*; concurrency starts when you hand futures
to the runtime or to a combinator.

```rust
// Idiomatic — each connection becomes an independently scheduled task
while let Ok((stream, _)) = listener.accept().await {
    tokio::spawn(handle_client(stream));
}

// Idiomatic — two futures, one task, genuinely concurrent
let (users, posts) = tokio::join!(fetch_users(), fetch_posts());

// Avoid — one at a time, no concurrency gained
let users = fetch_users().await;
let posts = fetch_posts().await;
```

`join!` waits for all and needs every future to succeed independently; `try_join!` short-circuits on
the first `Err`; `futures::future::join_all` / `try_join_all` do the same for a dynamic collection.

## Never block the executor thread

A blocking call inside a future stalls every task scheduled on that executor worker: a blocking
syscall, `std::thread::sleep`, a contended synchronous mutex, or expensive CPU work. There is no
portable duration threshold; decide from latency goals and measurement, and offload work that can
materially delay peer tasks.

```rust
// Idiomatic
let hash = tokio::task::spawn_blocking(move || verify_password(&pw, &h)).await?;
tokio::time::sleep(dur).await;      // yields the task, not the thread

// Avoid — pins the executor thread and starves everything on it
std::thread::sleep(dur);
let ok = verify_password(&pw, &h);
```

`spawn_blocking` moves work to a dedicated pool and hands back a `JoinHandle`. `block_in_place` is
the multi-thread-only escape hatch when the work can't move (it borrows); it makes the current
worker leave the pool, so it is unavailable on a `current_thread` runtime. Nesting `block_on` inside
an async runtime can panic, deadlock, or starve work depending on the executor; keep runtime entry at
the synchronous boundary.

## Cancellation safety is the async-specific correctness rule

Dropping a future stops further polling of that future. It may never have been polled, or it may have yielded Pending. Dropping a handle to an independently running task can leave the task running.
`select!` drops losing branch futures when it exits. Passing `&mut fut` lets the caller retain the underlying future. Check what happens if a partially completed operation is dropped and retried.

```rust
// Idiomatic — recv() is cancel-safe: a message is either taken or still queued
loop {
    tokio::select! {
        Some(msg) = rx.recv() => handle(msg),
        _ = shutdown.cancelled() => break,
    }
}

// Avoid — read_exact is NOT cancel-safe: bytes already read are lost on every
// iteration where the timer wins, silently corrupting the stream
loop {
    tokio::select! {
        r = sock.read_exact(&mut buf) => handle(r?),
        _ = tokio::time::sleep(tick) => flush(),
    }
}
```

Cancellation safety is an API-specific contract; check the method's documentation rather than
inferring it from the name. Tokio channel `recv`, `Notify::notified`, `AsyncBufReadExt::read_until`,
and `Lines::next_line` are cancel-safe. Tokio's `read_line`, `read_exact`, and `write_all` are not:
if another `select!` branch wins, partial progress can be lost. Fixes, in order of preference:

1. Move the non-cancel-safe operation into its own `tokio::spawn`ed task and select on its
   `JoinHandle` or a channel.
2. Keep the partial state *outside* the `select!` (a buffer field on the struct) so a cancelled
   branch resumes rather than restarts.
3. Create the future once, `tokio::pin!` it, and select on `&mut fut` across iterations so the same
   future is resumed instead of being rebuilt.

The same applies to `timeout(dur, op)`: on expiry `op` is dropped mid-flight. That is fine for an
idempotent request and wrong for a half-written frame.

## Structured concurrency and shutdown

A detached `tokio::spawn` outlives its parent scope and is killed abruptly when the runtime shuts
down, so in-flight work vanishes without a trace. Own your tasks.

```rust
// Idiomatic — bounded fan-out with results collected, tasks aborted on drop
let mut set = tokio::task::JoinSet::new();
for job in jobs { set.spawn(process(job)); }
while let Some(res) = set.join_next().await { handle(res??); }

// Idiomatic — cooperative shutdown
let token = tokio_util::sync::CancellationToken::new();
let child = token.clone();
tokio::spawn(async move {
    tokio::select! {
        _ = child.cancelled() => cleanup().await,
        _ = work() => {}
    }
});
tokio::signal::ctrl_c().await?;
token.cancel();
tracker.wait().await;   // TaskTracker: wait for the drain to finish
```

Always give shutdown a deadline (`timeout(grace, tracker.wait())`) so one stuck task can't hang the
process, and remember `JoinHandle`s report panics: a task that panicked returns `Err(JoinError)`,
which is easy to ignore and shouldn't be.

## Bound your concurrency

Unbounded `spawn`-per-item exhausts sockets, file descriptors, and memory, and removes all
back-pressure from the producer.

```rust
// Idiomatic — at most `limit` in flight, back-pressure preserved
stream::iter(jobs)
    .map(process)
    .buffer_unordered(limit)
    .try_collect::<Vec<_>>()
    .await?;

// Idiomatic — same idea with an explicit permit
let sem = Arc::new(Semaphore::new(limit));
let permit = sem.clone().acquire_owned().await?;
tokio::spawn(async move { let _permit = permit; process(job).await });
```

Pick the channel by shape: `oneshot` for a single reply, bounded `mpsc` for a work queue (bounded is
what gives you back-pressure), `broadcast` for fan-out, `watch` for latest-value state.

## Locks and `.await`

A standard `MutexGuard` is not Send. Holding it across suspension can prevent spawning the future and leave other callers blocked while the holder is paused. A synchronous lock acquisition can block an executor thread. Check `clippy::await_holding_lock`. For a concurrency-safe client that supports parallel requests, prefer its intended shared API over adding a mutex around each call.

If a snapshot can go stale during the await, validate it at commit or use a transaction. If the operation truly requires exclusive protocol access across suspension, define cancellation cleanup and compare an owning task with an async mutex. See [Shared state](shared-state.md).

```rust
// Idiomatic — the guard's scope ends before the await
let snapshot = {
    let state = self.state.lock().expect("state mutex poisoned");
    state.clone()
};
send(snapshot).await?;

// Idiomatic — genuinely need the lock across await points
let mut client = self.client.lock().await;   // tokio::sync::Mutex suspends the task
client.request(req).await?;

// Avoid
let state = self.state.lock().unwrap();
send(&*state).await?;                        // guard held across .await
```

For short, low-contention critical sections that end before suspension, a blocking mutex can work. Check whether contention could block an executor thread. For a lock held across suspension consider an async mutex or split the operation. Poisoning is advisory. In edition 2024 an `if let` scrutinee temporary is dropped before entering the `else` branch.

## `Send` bounds, AFIT, and `!Send` futures

A plain `async fn` trait method makes no general `Send` promise for the returned future. Individual implementations may return sendable futures. Where generic callers need to spawn work, express the required bounds and also account for the task's ownership and lifetime.

```rust
// Idiomatic — the bound is part of the contract
pub trait Fetcher {
    fn fetch(&self, url: &str) -> impl Future<Output = Result<Bytes, FetchError>> + Send;
}
```

`#[trait_variant::make(Fetcher: Send)]` generates a `Send` variant from a plain async trait.
`#[async_trait]` can support dynamic dispatch by returning boxed futures. Measure boxing and dispatch separately when call volume matters. Keep `!Send` work on a suitable local executor or use a dedicated thread with a channel.

For many concurrent tasks, measure live state across each suspension, including queued payloads, buffers and child futures. Multiply by a realistic number of simultaneous tasks. See [Memory allocation](memory-allocation.md).

## Async closures

Since 1.85 a closure can be `async` (`async || …`) and be bounded by `AsyncFn` / `AsyncFnMut` /
`AsyncFnOnce`. An async closure can lend captured state to the future it produces. With a regular closure returning an async block, a future may carry references borrowed from outside the closure. A future borrowing state owned by the closure itself may require a lending async closure or a change in ownership.

```rust
// Idiomatic — the future borrows the captures; nothing is cloned per attempt
async fn retry<F: AsyncFn() -> Result<Bytes>>(op: F, times: u32) -> Result<Bytes> {
    let mut last = op().await;
    for _ in 1..times {
        if last.is_ok() { break; }
        last = op().await;
    }
    last
}
retry(async || client.fetch(&url).await, 3).await?;

// Avoid — clones `url` on every attempt to satisfy the `move` block
retry(|| { let url = url.clone(); async move { client.fetch(&url).await } }, 3).await?;
```

## Streams

A `Stream` is an async `Iterator`: `while let Some(item) = stream.next().await`. `StreamExt` and
`TryStreamExt` give you the familiar adapters (`map`, `filter_map`, `chunks`, `buffer_unordered`,
`try_for_each_concurrent`). Return `impl Stream<Item = T>` from library functions rather than
collecting into a `Vec` — the caller keeps the back-pressure and can stop early.

`tokio_stream::wrappers` turns channels, intervals, and TCP listeners into streams;
`ReceiverStream::new(rx)` is the usual bridge from an `mpsc`.

## Pinning and borrowed futures

An async state machine may hold an internal reference across suspension. Pinning protects a location-sensitive pointee from being moved or invalidated before destruction. A `Pin<Box<F>>` handle can move without moving F. `std::pin::pin!` supports safe local pinning on Rust 1.68+. Pinning leaves ordinary lifetime and Send requirements intact. See [Lifetime design](lifetime-design.md).

An `async move` block can own a reference whose referent still lives only in the calling scope. Await a borrowing future locally or pass owned state when a spawned task requires `'static`. A multithreaded executor may require Send as well. If a borrowed guard is live across suspension, check both the executor bounds and the risk of blocking other tasks.

For a custom Future that can make progress later, arrange a wakeup for the current task before returning `Poll::Pending`. A polled child future may already arrange that wakeup. Ensure the latest waker is used and avoid lost notifications. Stop polling after Ready unless the future explicitly supports more polls.

## Runtime hygiene

- `#[tokio::main]` expands to building a runtime and calling `block_on`. `flavor = "multi_thread"`
  for servers; `current_thread` for CLIs and tests.
- **Libraries must not create a runtime** — take the caller's, and don't depend on a specific one
  where an executor-agnostic trait will do. If runtimes must coexist, isolate tasks and keep timers and I/O resources attached to the correct driver.
- Put a timeout on every outbound call. A hung request with no deadline is an unbounded resource
  leak, and it is invisible until the pool is exhausted.
- Instrument with `tracing` (`#[instrument]`), not `println!` — task interleaving makes plain logs
  unreadable, and `tracing` spans survive await points.

## Testing async code

```rust
#[tokio::test(flavor = "current_thread", start_paused = true)]
async fn retries_after_backoff() {
    let task = tokio::spawn(client.fetch_with_retry(url));
    tokio::time::advance(Duration::from_secs(30)).await;  // no real sleeping
    assert!(task.await.unwrap().is_ok());
}
```

`start_paused`/`advance` make timer-dependent tests instant and deterministic; sleeping in a test to
"let the task finish" is a flake generator. Assert on channel output or a completion signal instead.
See `testing.md` for the rest.
