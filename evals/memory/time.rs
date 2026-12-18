//! Time whole batches without allocator counters. Includes scratch creation,
//! encoding, per-frame reset and final destruction. Excludes input generation,
//! reference validation, reporting, foreign calls and application I/O.
#![forbid(unsafe_code)]

use memory_work::{CASES, Case, EncodeError, POLICIES, Policy, batch, verify};
use std::alloc::System;
use std::hint::black_box;
use std::time::Instant;

// Match the underlying allocator of counts.rs without installing hooks.
#[global_allocator]
static ALLOCATOR: System = System;

const ORDERS: [[usize; 3]; 6] = [
    [0, 1, 2],
    [1, 2, 0],
    [2, 0, 1],
    [2, 1, 0],
    [0, 2, 1],
    [1, 0, 2],
];

fn run(inputs: &[Vec<u16>], policy: Policy, repeats: usize) -> Result<(), EncodeError> {
    for _ in 0..repeats {
        let retained = batch(black_box(inputs), policy, |bytes, _| {
            let _ = black_box(bytes);
        })?;
        let _ = black_box(retained);
    }
    Ok(())
}

fn main() -> Result<(), EncodeError> {
    println!("case,policy,round,position,repeats,bytes_per_batch,elapsed_ns");
    for case in CASES {
        let inputs = case.inputs();
        verify(&inputs);
        let repeats = match case {
            Case::Steady => 1024,
            Case::Spike | Case::Above => 32,
        };
        let bytes: usize = inputs.iter().map(|frame| 4 + 2 * frame.len()).sum();
        for policy in POLICIES {
            run(&inputs, policy, repeats)?;
        }

        // Two complete rotations put each policy first, middle and last
        // equally often. Keep reporting outside the three timing windows.
        for round in 0..12 {
            let order = ORDERS[round % ORDERS.len()];
            let mut elapsed = [0_u128; 3];
            for (position, index) in order.into_iter().enumerate() {
                let start = Instant::now();
                run(&inputs, POLICIES[index], repeats)?;
                elapsed[position] = start.elapsed().as_nanos();
            }
            for (position, index) in order.into_iter().enumerate() {
                let name = case.name();
                let strategy = POLICIES[index].name();
                let ns = elapsed[position];
                println!("{name},{strategy},{round},{position},{repeats},{bytes},{ns}");
            }
        }
    }
    Ok(())
}
