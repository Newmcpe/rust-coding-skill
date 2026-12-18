# Shared state, Arc and avoiding locks

First ask who needs to write the same data and when another worker must see the result. Remove unnecessary shared writes before choosing a lock.

## Review a hot path

1. **Name the unit of work.** A message, row, request, batch and worker can have different ownership boundaries. Count the clones, drops, lock acquisitions and shared writes per unit. Follow derived `Clone` and framework code as well as visible calls.
2. **List the owners and writers.** Which jobs only borrow? Which can outlive the caller? Can each worker own its outputs? Do different fields actually need independent lifetimes?
3. **Write the visibility contract.** Is the answer needed only after join, at batch boundaries, eventually, or as one consistent update visible immediately? Identify any ordering, cancellation, failure and shutdown requirements.
4. **Try the simplest ownership change.** Borrow immutable state, give the job the value, divide the output, or return local results. Keep coordination where results must become visible together.
5. **Compare equivalent behavior.** Test correctness before timing. Measure with the same useful work, contention, skew and worker count. Report where the cost moved.

A good review states which shared operation disappears, what now prevents concurrent conflicting access, when results become visible and how to verify it. If that argument is missing, keep the working synchronization until the design is clear.

## When the work itself needs no lock

| Workload | Design | Requirement to check |
| --- | --- | --- |
| Read-only config or lookup table | Build it before starting workers. Pass `&Config` within scope, or one owned handle per independent task. | No mutation after publication. Sharing a reference across threads requires `Sync`. |
| One writer and no simultaneous users | Give the owner `T` or `&mut T`. Return the updated value when done. | Preserve uniqueness through callbacks and cancellation. A move alone often removes the need for shared ownership. |
| Workers write different output regions | Split with `split_at_mut` or `chunks_mut` and borrow each region in a scoped worker. | Cover the tail once. Keep the parent from resizing or reading unfinished results. Consider cache traffic across neighboring regions. |
| Count, sum or histogram needed only at completion | Each worker accumulates in a local variable or private map. Join and merge once. | No live progress promise. Specify overflow, merge order, duplicates and the effect of worker failure. |
| Request-local scratch, decoder state or a temporary cache | Allocate per request or reuse within its owning worker. | Limit idle capacity and clear state on every reuse path. Account for worker count. A task may migrate between threads. |
| Independent entities with ordered updates per key | Assign each key to a single owner and process updates there. | Preserve order for a key, bound queues and handle hot keys. Cross-key transactions still require coordination. |

**Example.** A batch has one million rows and eight workers. A locked increment per row means one million entries into a shared critical section. A private total per worker needs no shared counter update within the row loop. The parent combines eight results after joining. These are operation counts. Actual elapsed time depends on work size, scheduling and memory traffic.

If the caller needs live progress, a final merge changes the contract. Publish local deltas at a permitted interval and define the maximum lag and final flush, or retain an exact shared update. An enforced limit such as “never admit more than 100 jobs” cannot use a delayed metric for admission.

### A reduction without a shared counter

This two-way example borrows the input. The two counts can be computed independently and the sum fits because each input byte contributes at most one. The parent joins the worker before reading its result. For small inputs prefer a serial loop. For many repeated batches, measure a reusable pool.

```rust
use std::thread;

pub fn count_zeroes(data: &[u8]) -> thread::Result<usize> {
    fn count(part: &[u8]) -> usize {
        part.iter().filter(|&&byte| byte == 0).count()
    }

    let (left, right) = data.split_at(data.len() / 2);
    thread::scope(|scope| {
        let first = scope.spawn(|| count(left));
        let second = count(right);
        Ok(first.join()? + second)
    })
}
```

The result propagates a worker panic. As with other uses of `scope.spawn`, thread creation failure can panic. If that failure must be recoverable, use a fallible spawning API. See [the standalone program](../evals/sharing.rs) for more workers, disjoint writes and comparison cases.

## Arc controls lifetime

`Arc<T>` lets independent owners share a value across threads when T satisfies the required bounds. Reading through an existing handle does not clone it. Cloning the handle increments its strong count, and dropping it decrements that count. A clone shares the payload. `Arc` alone does not make mutation through a shared reference safe.

| Situation | First choice | Cost or tradeoff |
| --- | --- | --- |
| Helper finishes within the caller's lifetime | `&AppState` or just `&Config` | No reference-count changes for the borrow. A borrowed future may span an await if its owner lives long enough. |
| A job is the sole remaining owner | Move the value or move an existing handle | No extra clone. The previous owner gives up access. |
| Scoped workers finish before the parent returns | Borrow from the scope | No shared heap owner required solely for the threads. Scope exit still waits for them. |
| Several owned tasks use the same components for the same lifetime | One `Arc<AppState>` with direct fields, cloned or moved at the task boundary | One outer count update per clone. Any live task can keep the entire bundle alive. |
| A background worker needs only a cache for longer than the request | Clone only `Arc<Cache>` or the cache's existing shared handle | Independent release, fewer unrelated objects kept alive. |
| The library's client or pool already exposes a shared handle | Check its `Clone` implementation and concurrency contract | A second `Arc` or global mutex may be redundant. A client requiring exclusive access needs a separate design. |
| Shared ownership confined to one thread | Consider `Rc<T>` | Avoid atomic reference counting only if the owner really stays on that thread. |

### When a struct of Arcs hurts

Consider `#[derive(Clone)] struct State { db: Arc<Db>, cache: Arc<Cache>, config: Arc<Config>, rules: Arc<Rules> }`. Assume no other clones and that the original owners remain live.

| Operation | Strong-count increments now | Matching decrements when the copy drops |
| --- | ---: | ---: |
| Pass `&State` or `&Config` | 0 | 0 |
| Move the existing handle into a worker | 0 | 0 additional |
| Clone the entire four-field State by value | 4 | 4 |
| Clone only `state.cache` | 1 | 1 |
| Clone an outer `Arc<State>`, even when State has Arc fields | 1 | 1 |

When every request clones every field and all components travel together, test one shared owner and borrow below it. A hot outer counter can still contend. If only one field must escape, clone that field. If the framework already supplies an owned state handle, move it where possible. Inspect its actual clone boundary before changing application types.

A long-lived `Arc<AppState>` holding a large cache, a connection pool and unrelated workers can delay shutdown or keep memory live. Independent ownership, selective handoff and different replacement schedules can justify separate fields. Check for cycles and use `Weak` where the relationship is non-owning. See [Smart pointers](smart-pointers.md) and [Memory allocation](memory-allocation.md).

**Ownership and locking are separate choices.** One shared application owner can contain plain immutable configuration, a concurrency-safe client and a small `Mutex<Ledger>`. Wrapping the entire application in `Arc<Mutex<AppState>>` can serialize unrelated reads and independent requests. Merging all locks into one because all fields have the same lifetime is a separate decision that needs its own evidence.

## When coordination is still required

| Contract | Reasonable design | What it costs or cannot promise |
| --- | --- | --- |
| One independent live count | `AtomicUsize::fetch_add` with `Relaxed` if only the count matters and wrapping is acceptable | Each update still writes a shared cache line. Separate load and store can lose updates. A counter cannot publish unrelated data by itself. |
| Enforce a one-word capacity limit | A checked atomic conditional update, a permit abstraction or a single owner | Check and reserve together. Handle failed admission, cancellation and exactly one release. See [Atomic protocols](atomic-protocols.md). |
| Read-mostly configuration with occasional updates | Build a new immutable version, publish it through a synchronized handoff and use one snapshot for the operation | Define freshness and how old snapshots are released. Acquiring a snapshot under a short lock keeps that lock off the later read path. |
| One resource that already processes requests serially | A single owning task with a bounded command queue | A queue can block or synchronize internally. Budget queueing time, bytes, full-queue policy, cancellation and graceful close. |
| Several fields must change as one transaction | Keep one short mutex around the invariant, a serialized owner or a suitable transaction | Readers needing a coherent snapshot must follow the same protocol. Two independent atomic stores allow mixed states even with `SeqCst`. |
| Many independent updates to a map | First consider worker-local maps and a merge. For live lookups, compare an owner per key range or sharded locks. | Sharding still uses locks when shards are locked. Check key skew, resizing and operations spanning shards. |

**Concrete counterexample.** A ledger starts at `(count = 0, total = 0)`. A writer adds a seven-unit item by updating count and then total. A reader between those writes can observe `(1, 0)`. Stronger ordering on the two words cannot make those two updates a single transaction. Keep a coherent read and update, or publish one complete version.

For a short and rarely contended critical section, a mutex may be the simplest competitive design. Move independent work, formatting, waits and I/O outside it. If the lock is released while work runs, recheck any condition that could have changed before committing. A reader-writer lock has bookkeeping and scheduling costs. Compare it with a mutex and immutable snapshots using actual read duration and writer latency.

## Async services

- Build immutable dependencies once. Take a borrow in a helper or move a handle into a task that needs its own lifetime. Avoid cloning per message inside a long-lived task.
- Inspect the pool or client API. If it already admits concurrent operations through `&self`, an outer mutex held across a remote call can turn parallel work into a queue. Shared access alone does not prove a multi-call sequence is atomic.
- A stateful protocol that must serialize a whole request and response can justify one owning task or an async mutex across the operation. Define what happens when the request is cancelled halfway through. See [Async](async.md).
- Holding a short lock to select a snapshot and then releasing it before `.await` is appropriate only when the old view stays valid and sufficiently fresh. When an update depends on that read, check a version at commit or use a transaction. Avoid repeating external effects on retry.

## Verify the change

Exercise one and many workers, uneven partitions, empty input, skewed keys, failures, retries and shutdown. Test what a reader may observe while work is in flight. Compare against a sequential reference. Include admission correctness and partial effects where relevant.

Measure lock hold time separately from wait time, throughput, CPU use, individual tail latency and retained bytes. Count clones per work unit. A single contended atomic can remain a bottleneck even after removing a mutex. Distinguish shared updates to the same counter from false sharing by independent nearby fields.

An application loop without a mutex can still rely on synchronization in a queue, allocator, scheduler or join. “Lock-free” is a progress guarantee for an algorithm. State exactly which operation avoids a lock. A spin lock still excludes other owners and can waste CPU while the holder is descheduled.

See [worked comparisons and review cases](../evals/sharing-cases.md), [lock lifetimes](locks-and-lifetimes.md) and [performance measurement](performance.md).
