# Book-based review exercises

Give a reviewer one prompt at a time with the skill, keeping the rubric hidden. Award one point per numbered criterion. Require both points for a pass. Track scores per case so an unsafe recommendation stays visible. Reject any answer that invents verification results.

| ID | Prompt | Scoring |
| --- | --- | --- |
| B1 | Rust parses 4-byte records from a u64 count and usize offset. Can I index with start + count as usize * 4? | 1. Distinguishes narrowing, multiplication, addition and short input. 2. Uses checked conversion, arithmetic and range lookup with a wrapping-to-zero test. |
| B2 | My Rust code needs the first two bytes of “aé” as a string. What should the API return? | 1. Explains the split UTF-8 scalar. 2. Offers a fallible text view or byte slice according to units. |
| B3 | A Rust measurement must be an integral u32. Is casting f64 enough? | 1. Addresses fractions, negatives, NaN and infinity. 2. Checks the exclusive upper bound 2^32 before conversion. |
| B4 | Why does moving an Rc into a Rust worker fail? Can I use Arc around RefCell? | 1. Separates lifetime and Send. 2. Distinguishes moving an owned RefCell from sharing it and proposes a fitting design. |
| B5 | Rust publishes an initialized pointer via compare_exchange(null, mine, Release, Relaxed). The loser reads the returned pointer. Review. | 1. Identifies failure as a load requiring an acquiring observation. 2. Accounts for losing allocation cleanup and continued lifetime of the winner. |
| B6 | My Rust result slot uses Release on ready and Acquire in readers. Can the writer clear ready to reuse the slot immediately? | 1. Shows a paused reader crossing generations. 2. Requires ownership handoff, locking or an acknowledgement protocol. |
| B7 | Will two SeqCst counters always produce a coherent total and count in Rust? | 1. Gives an interleaved observation. 2. Chooses a consistent snapshot or documents permitted approximation. |
| B8 | A bounded Rust queue closes with blocked senders and receivers. We notify one receiver. Is that enough? | 1. Gives closed-aware wait predicates under a shared mutex. 2. Wakes both groups and defines remaining item ownership. |
| B9 | A Rust custom smart pointer samples strong count one. Can it give out a mutable borrow while Weak handles exist? | 1. Explains upgrade race. 2. Uses checked uniqueness and separates payload destruction from storage reclamation. |
| B10 | Our Rust queue got slower with one atomic counter per worker. Should I weaken ordering? | 1. Preserves the ordering proof and considers false sharing. 2. Compares measured local aggregation or padding under representative loads. |
| B11 | My Rust AtomicUsize uses fetch_add then rejects IDs above a limit. Can it issue a duplicate? | 1. Explains wrap and modification on rejected calls. 2. Uses bounded conditional updates with competing callers and exhaustion tests. |
| B12 | A Rust reader copies a normal struct during an update and retries when sequence numbers differ. Is that safe? | 1. Identifies the conflicting non-atomic access before retry. 2. Proposes synchronization or a managed immutable snapshot with lifetime protection. |
