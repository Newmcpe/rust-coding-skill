//! Two separate batch comparisons. Each batch builds fresh state, spawns
//! scoped workers and joins them. Only the final total is observable.
#![forbid(unsafe_code)]

use std::hint::black_box;
use std::num::NonZeroUsize;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};
use std::thread;

const LIMITS: [u8; 4] = [32, 96, 160, 224];

#[derive(Clone)]
struct Fields {
    low: Arc<u8>,
    medium: Arc<u8>,
    high: Arc<u8>,
    peak: Arc<u8>,
}

impl Fields {
    fn new() -> Self {
        Self {
            low: Arc::new(LIMITS[0]),
            medium: Arc::new(LIMITS[1]),
            high: Arc::new(LIMITS[2]),
            peak: Arc::new(LIMITS[3]),
        }
    }

    fn accepts(&self, byte: u8) -> usize {
        let limit = match byte % 4 {
            0 => *self.low,
            1 => *self.medium,
            2 => *self.high,
            _ => *self.peak,
        };
        usize::from(byte < limit)
    }
}

#[derive(Clone, Copy, Debug)]
enum Mode {
    Locked,
    Atomic,
    Local,
    Borrow,
    Outer,
    Fields,
}

const GROUPS: [[Mode; 3]; 2] = [
    [Mode::Locked, Mode::Atomic, Mode::Local],
    [Mode::Borrow, Mode::Outer, Mode::Fields],
];

fn reference(input: &[u8], group: usize) -> usize {
    input
        .iter()
        .filter(|&&b| {
            let limit = if group == 0 {
                128
            } else {
                LIMITS[usize::from(b % 4)]
            };
            b < limit
        })
        .count()
}

fn run(input: &[u8], workers: NonZeroUsize, mode: Mode) -> usize {
    // All variants create the same small fixtures. Several are unused in a
    // given mode. No worker needs to own the shared counters independently.
    let locked = Mutex::new(0_usize);
    let atomic = AtomicUsize::new(0);
    let shared = Arc::new(Fields::new());
    let width = input.len().div_ceil(workers.get()).max(1);
    let partials = thread::scope(|scope| {
        let mut jobs = Vec::new();
        for part in input.chunks(width) {
            let locked = &locked;
            let atomic = &atomic;
            let shared = &shared;
            jobs.push(scope.spawn(move || {
                let mut local = 0_usize;
                // Each element adds zero or one, so even the combined total
                // is at most input.len(). No other data is published by it.
                for &byte in black_box(part) {
                    match mode {
                        Mode::Locked => {
                            let delta = usize::from(byte < 128);
                            *locked.lock().expect("count lock poisoned") += delta;
                        }
                        Mode::Atomic => {
                            atomic.fetch_add(usize::from(byte < 128), Ordering::Relaxed);
                        }
                        Mode::Local => local += usize::from(byte < 128),
                        Mode::Borrow => {
                            local += black_box(shared.as_ref()).accepts(byte);
                        }
                        Mode::Outer => {
                            let owner = black_box(Arc::clone(shared));
                            local += owner.accepts(byte);
                        }
                        Mode::Fields => {
                            let handles = black_box(Fields::clone(shared.as_ref()));
                            local += handles.accepts(byte);
                        }
                    }
                }
                local
            }));
        }
        // Spawn the whole cohort before joining. The parent reads all
        // partials only after the workers producing them have finished.
        jobs.into_iter()
            .map(|job| job.join().expect("counting worker panicked"))
            .sum::<usize>()
    });
    match mode {
        Mode::Locked => locked.into_inner().expect("count lock poisoned"),
        Mode::Atomic => atomic.into_inner(),
        _ => partials,
    }
}

/// Add one modulo 256 to every byte. Each worker exclusively borrows one
/// non-overlapping region. The caller regains the slice after the scope.
///
/// # Panics
/// The demonstration propagates worker creation failures and worker panics.
pub fn bump_regions(data: &mut [u8], workers: NonZeroUsize) {
    let width = data.len().div_ceil(workers.get()).max(1);
    thread::scope(|scope| {
        for region in data.chunks_mut(width) {
            let _ = scope.spawn(move || {
                for byte in region {
                    *byte = byte.wrapping_add(1);
                }
            });
        }
    });
}

#[cfg(not(test))]
fn main() {
    use std::time::Instant;

    // Fixed total work across all worker counts. Each position occurs twice
    // for every mode. Time includes thread creation, joining and final drops.
    let orders: [[usize; 3]; 6] = [
        [0, 1, 2],
        [1, 2, 0],
        [2, 0, 1],
        [2, 1, 0],
        [0, 2, 1],
        [1, 0, 2],
    ];
    let mut input: Vec<u8> = (0..131_071_usize)
        .map(|i| ((i * 73 + 19) % 256) as u8)
        .collect();
    // A uniform byte distribution hides an accidental swap between groups.
    // 32 is below 128 but fails the first field's strict threshold of 32.
    input[0] = 32;
    let workers = std::env::args()
        .nth(1)
        .expect("supply the worker count")
        .parse::<NonZeroUsize>()
        .expect("worker count must be positive");
    assert!(workers.get() <= 32, "demo allows at most 32 workers");
    println!("group,workers,round,position,mode,items,total,elapsed_ns");
    for (group, variants) in GROUPS.into_iter().enumerate() {
        let expected = reference(&input, group);
        for mode in variants {
            assert_eq!(run(&input, workers, mode), expected);
        }
        for (round, order) in orders.into_iter().enumerate() {
            let mut rows = Vec::with_capacity(3);
            for (position, index) in order.into_iter().enumerate() {
                let mode = variants[index];
                let start = Instant::now();
                let total = run(black_box(&input), workers, mode);
                let elapsed = start.elapsed().as_nanos();
                assert_eq!(total, expected);
                rows.push((position, mode, total, elapsed));
            }
            for (position, mode, total, elapsed) in rows {
                let items = input.len();
                println!("{group},{workers},{round},{position},{mode:?},{items},{total},{elapsed}");
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn compare(input: &[u8], n: usize) {
        let workers = NonZeroUsize::new(n).unwrap();
        for (group, variants) in GROUPS.into_iter().enumerate() {
            let want = reference(input, group);
            for mode in variants {
                assert_eq!(run(input, workers, mode), want, "{mode:?} at {n} workers");
            }
        }
    }

    #[test]
    fn empty_input_starts_no_workers() {
        compare(&[], 3);
        bump_regions(&mut [], NonZeroUsize::new(3).unwrap());
    }

    #[test]
    fn fewer_items_than_workers() {
        compare(&[0, 255], 8);
    }

    #[test]
    fn the_two_predicates_are_distinguishable() {
        assert_eq!((reference(&[32], 0), reference(&[32], 1)), (1, 0));
        assert_eq!((reference(&[131], 0), reference(&[131], 1)), (0, 1));
        compare(&[32], 1);
        compare(&[131], 1);
    }

    #[test]
    fn all_byte_values_and_uneven_tail() {
        let bytes: Vec<u8> = (0..=u8::MAX).collect();
        for workers in [1, 3, 5] {
            compare(&bytes, workers);
        }
    }

    #[test]
    fn disjoint_regions_cover_the_tail_once() {
        let mut bytes = [0, 1, 254, 255, 7, 8, 9];
        bump_regions(&mut bytes, NonZeroUsize::new(3).unwrap());
        assert_eq!(bytes, [1, 2, 255, 0, 8, 9, 10]);
    }

    #[test]
    fn outer_clone_leaves_field_counts_alone() {
        // This is a single-threaded observation, never a uniqueness test.
        let state = Arc::new(Fields::new());
        let outer = Arc::clone(&state);
        assert_eq!(Arc::strong_count(&state), 2);
        for field in [&state.low, &state.medium, &state.high, &state.peak] {
            assert_eq!(Arc::strong_count(field), 1);
        }
        let copy = Fields::clone(state.as_ref());
        for field in [&state.low, &state.medium, &state.high, &state.peak] {
            assert_eq!(Arc::strong_count(field), 2);
        }
        drop(copy);
        drop(outer);
        assert_eq!(Arc::strong_count(&state), 1);
        assert_eq!(Arc::strong_count(&state.low), 1);
    }

    #[test]
    fn independent_field_can_outlive_the_bundle() {
        let state = Arc::new(Fields::new());
        let selected = Arc::clone(&state.low);
        let other = Arc::downgrade(&state.high);
        drop(state);
        assert_eq!(*selected, LIMITS[0]);
        assert!(other.upgrade().is_none());
    }
}
