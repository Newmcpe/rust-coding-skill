# Locks, channels and object lifetime

Review who may access the data, who can wake a blocked task, and who eventually destroys the value. Treat these as separate obligations.

## Guards and thread boundaries

- `T: Send` permits transferring ownership across threads. `T: Sync` permits sending `&T`. Moving a reference into a closure preserves its lifetime. Scoped threads relax the lifetime requirement while retaining thread-safety bounds.
- `Mutex<T>` can be shared when T is Send because the guard serializes access. Sharing `RwLock<T>` also requires Sync because several readers can coexist. An ordinary shared `Arc<T>` needs both bounds to cross threads. An atomic count protects ownership bookkeeping. It cannot serialize payload mutation.
- Bind guards explicitly. A temporary guard in a match scrutinee can survive into the arm. Extract the job inside a block, then execute it after unlocking. Check the same boundary before callbacks, joins, blocking sends and awaits. Document a consistent lock order. Avoid nested read acquisition when a waiting writer can block new readers.
- Poisoning is advisory. On panic, propagate failure or validate and restore the invariant before continuing. Unsafe code must stay sound even if poisoning is skipped.
- For a custom guard, justify the unique access granted through `UnsafeCell`, guard lifetime and cross-thread drop behavior. A guard exposing `&T` to several threads needs a sharing argument for T. A forgotten guard may block progress forever and must leave memory safe. Prefer standard primitives.

## Close a queue without stranding waiters

Assume a bounded queue with capacity above zero. Protect contents and a monotonic closed bit with one mutex. Use separate not-empty and not-full condition variables under that mutex.

| Actor | While holding the mutex | After changing the state |
| --- | --- | --- |
| Sender | Wait while full and open. If closed return the unsent item, else enqueue. | Wake one receiver |
| Receiver | Wait while empty and open. Drain an available item even if closed. Empty and closed means end. | Wake one sender after removing an item |
| Closer | Set closed under the same mutex. Make repeated closes harmless. | Wake all senders and receivers |

Each wait releases the mutex and sleeps atomically, then reacquires it. Recheck the predicate on every return. A notification has no stored history. If checking and sleeping are separate, a sender can enqueue and notify in the gap, leaving the receiver asleep beside a ready item. Use an absolute deadline or track remaining time across wakeups. A zero-capacity rendezvous needs a handoff protocol.

For a standard channel, check all sender clones before waiting for disconnect. For a one-shot channel, consuming endpoints can enforce at-most-once use. Check paths for sender abandonment, receiver abandonment, a sent but unread value, and successful receive. Every initialized payload must have a single owner at each step. A read that moves it out must prevent a second read or destructor. Test with a drop counter and a bounded wait.

## Separate value lifetime from allocation lifetime

For an Arc-like design, sketch these transitions before discussing ordering.

1. Clone only from a live strong owner. Check overflow even if callers leak handles. A weak upgrade must increment conditionally while the strong count is positive. Loading a positive count and then incrementing separately races with final drop.
2. Exactly one final strong owner destroys the payload. Storage must remain live during destruction and while weak handles exist. One design holds an implicit weak count for the strong group. Release it after destroying the value.
3. Exactly one final weak release frees the allocation. In a conventional release-decrement design, the final path acquires prior releases before destruction. Trace the chain for each counter, including concurrent upgrade and panic paths.
4. A sampled count of one cannot justify an exclusive borrow while a weak handle can upgrade. Use `Arc::get_mut` for checked uniqueness or `Arc::make_mut` when copy-on-write and possible weak dissociation fit. Test the final upgrade against the last strong drop.

For raw atomic pointers, separately prove visibility, continued allocation, validity of references and eventual reclamation. A version check after a racing non-atomic read cannot undo a data race. For read-mostly updates use managed snapshots or a reviewed reclamation library. For lock-free lists consider address reuse and stalled readers.

## Hardware and operating system review

- Compare uncontended latency, throughput under contention, long waits and CPU use. Benchmark per-worker counters with aggregation before adding padding. A shared writable cache line can serialize independent counters. Line size and instruction costs vary by target.
- Check target atomic widths and fallbacks. An observed x86 instruction sequence supplies no portable ordering proof. A failed weak operation may reflect a lost reservation. Bound spinning and account for preempted owners.
- Address-based waits need a stable live address, correct alignment and width, an expected-value check coupled to sleeping, and a loop on return. Check platform contracts for movement, destruction, interrupts and timeout behavior. A waiter count optimization must preserve the last wake. Prefer portable wrappers.
- Check reader and writer progress separately. Reader preference can starve writers. Writer preference may deadlock recursive readers. Fairness, throughput and bounded latency require separate evidence.
- For semaphores track permit return on cancellation. For queue locks track waiter-node lifetime through handoff. For parking tables ensure keys remain valid until all waiters have left. A successful stress run alone cannot establish progress.
