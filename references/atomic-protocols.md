# Reviewing atomic protocols

Write down the shared invariant, legal transitions, and the observation that makes each subsequent access valid. Include a failing execution when rejecting a design.

## 1. Decide what must agree

| Need | Starting point | Question |
| --- | --- | --- |
| Approximate telemetry | Independent relaxed atomics | Can readers tolerate mixed generations? |
| Consistent balance and revision | One mutex or an immutable snapshot with managed lifetime | What operation commits both fields together? |
| One-time initialization | `OnceLock` when supported | What happens after a panic or recursive initialization? |
| Ownership handoff | Channel with an explicit capacity and close policy | Who owns an unsent value? |
| Custom synchronization | State machine plus a lifetime and progress argument | What measured constraint rules out existing primitives? |

Each atomic has its own modification order. Even sequentially consistent operations on two fields can interleave with a reader between writes. For example, writing count then total allows a reader to see the new count and old total. Use a single critical section if this breaks a required average.

## 2. Draw the publication path

For each payload write, identify the publishing operation and the precise read that observes it. Include initialization before spawning, completion before a successful join and prior critical sections protected by the same mutex where applicable.

**Example.** A producer stores a new value into an atomic result slot with Relaxed, then stores DONE into a separate state with Release. A consumer reads DONE with Acquire before reading the result with Relaxed. This works when DONE uniquely identifies that publication and no writer can reuse the slot during the read. The result store precedes the release, the acquire observes that release, and the result read follows the acquire. A relaxed state read loses that edge. Reading the result before the acquire also fails.

**Counterexample.** A consumer sees DONE and pauses. A producer resets the flag and writes the next result. The consumer resumes and reads the next result under the earlier flag. Stronger ordering still permits this schedule. Transfer ownership, add acknowledgement before reuse, or lock the pair. For non-atomic payloads a concurrent conflicting access can be undefined behavior.

An acquire can also observe a release through a contiguous chain of atomic read-modify-write operations in that atomic's modification order. A plain store interrupts that chain. Equal numeric values alone do not identify their source. For fences identify the atomic write and read that connect the threads, with the release fence before the write and the acquire fence after the observing read when using two fences. A fence alone conveys no value.

## 3. Audit both outcomes of compare-and-exchange

| Path | Ordering decision |
| --- | --- |
| Success consumes earlier data | Acquire on the read half |
| Success publishes earlier writes | Release on the write half |
| Success does both | AcqRel |
| Failure only retries a numeric comparison | Relaxed can suffice |
| Failure uses the winner's published data | Acquire on failure if that read establishes visibility, or perform a fresh acquiring read and use its result |

Failure is a load. Its valid orderings are Relaxed, Acquire and SeqCst. A failed operation can synchronize. For example, two initializers race to install a pointer. The loser must acquire the winning publication before using its payload, dispose of its own candidate and establish that the winner remains alive. Atomic pointer access supplies no reclamation guarantee. Prefer a safe initialization primitive.

Use weak CAS in a loop that tolerates spurious failure. Recompute from the returned observation after every failure. Keep retries free of externally visible effects. Strong CAS can still miss A → B → A. If identity matters, account for address reuse, tag rollover and lifetime separately.

**Bounded tickets.** Start at zero, reserve the exclusive bound as the exhausted state and never reset while tickets remain live. This counter grants numbers only. A successful update is the point at which a ticket becomes unique.

```rust
use std::sync::atomic::{AtomicUsize, Ordering};

pub fn ticket(next: &AtomicUsize, limit: usize) -> Option<usize> {
    next.fetch_update(Ordering::Relaxed, Ordering::Relaxed, |n| {
        (n < limit).then(|| n + 1)
    })
    .ok()
}
```

The increment fits because n is strictly below a usize limit. The error branch means exhaustion for this API. Encapsulate the counter and limit so callers cannot reset or vary them. If a ticket must also publish a record, design that handoff separately.

## 4. Check the evidence

Give the smallest failing schedule, the proposed invariant and the observation that closes the gap. Model two actors and one slot first. Assert that an observed completion implies the matching payload. For a reusable slot add a second generation and pause the reader after observing readiness. Try weakening the publication in a separate negative control. If the model still passes, inspect the model's coverage. Keep the payload visible to the model. Report bounds, unmodeled behavior and untested assumptions. For blocking, reclamation and fairness see `references/locks-and-lifetimes.md`.
