# Arenas and Index-Based Graphs

When the data's shape is a graph, tree with parent links, scene hierarchy, syntax graph, or dependency
network, store nodes in one owner and represent edges with IDs. This keeps ownership separate from
topology and lets ordinary `&mut` borrowing govern mutation.

```rust
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
struct NodeId(usize);

struct Node {
    edges: Vec<NodeId>,
    payload: Payload,
}

struct Graph {
    nodes: Vec<Node>,
}
```

Use a `Vec<Node>` plus a newtyped index when nodes are append-only or indices are rebuilt together
with the graph. Avoid exposing bare `usize` throughout the program: newtypes stop accidental mixing
of node, edge, and external IDs.

## Deletion and generational keys

A raw index becomes dangerous when slots can be removed and reused. A stale `usize` may then resolve
to a different node at the same slot, the data-structure analogue of the ABA problem. A generational
key combines the slot with a generation counter; reuse increments the generation, so stale keys fail
lookup instead of silently naming a new object.

Choose from the lifecycle:

| Need | Representation |
| --- | --- |
| Append-only nodes or whole-graph rebuilds | `Vec<Node>` plus a newtyped index |
| Frequent deletion while external IDs remain live | `slotmap` or another generational arena |
| Arena allocation with no individual deletion | `id_arena` |
| Graph algorithms, traversal, and edge utilities | `petgraph` |

Document whether IDs survive deletion, compaction, serialization, and process restarts. Most arena
keys are in-memory capabilities, not durable database identifiers. Validate IDs received from an
untrusted or persisted source before lookup.

## Borrowing several nodes

Put graph operations on the arena owner. Resolve IDs only for the duration of an operation, and use
safe multi-borrow APIs, slice splitting, or remove/modify/reinsert patterns when two nodes need mutable
access. Do not work around a borrow conflict by cloning a node or wrapping every node in `RefCell`.

Use `Rc`/`Arc` when independently owned objects truly need shared lifetime. Add `RefCell`, `Mutex`, or
`RwLock` only when mutation must occur through shared ownership. Those tools solve ownership and
synchronization; they do not by themselves provide a good graph model.
