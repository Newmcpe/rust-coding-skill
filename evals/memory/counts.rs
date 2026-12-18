//! Standalone, single-threaded observation binary. Do not link this allocator
//! into an application or the timing binary. No formatting occurs in a hook.
#![deny(unsafe_op_in_unsafe_fn)]

use memory_work::{CASES, EncodeError, POLICIES, batch, verify};
use std::alloc::{GlobalAlloc, Layout, System};
use std::hint::black_box;
use std::sync::atomic::{AtomicUsize, Ordering::Relaxed};

struct CountingSystem;

#[global_allocator]
static ALLOCATOR: CountingSystem = CountingSystem;

static ALLOC: AtomicUsize = AtomicUsize::new(0);
static REALLOC: AtomicUsize = AtomicUsize::new(0);
static FREE: AtomicUsize = AtomicUsize::new(0);
static REQUESTED: AtomicUsize = AtomicUsize::new(0);
static RELEASED: AtomicUsize = AtomicUsize::new(0);

fn record_new(ptr: *mut u8, size: usize) -> *mut u8 {
    if !ptr.is_null() {
        ALLOC.fetch_add(1, Relaxed);
        REQUESTED.fetch_add(size, Relaxed);
    }
    ptr
}

// SAFETY: every operation forwards the original pointer, sizes and layout
// to the same System allocator. The return value is forwarded unchanged.
// Only non-allocating, non-panicking atomic additions run inside these hooks.
// No safety decision depends on any counter or on allocation being observed.
unsafe impl GlobalAlloc for CountingSystem {
    unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
        // SAFETY: the GlobalAlloc caller provides a valid, nonzero layout.
        let ptr = unsafe { System.alloc(layout) };
        record_new(ptr, layout.size())
    }

    unsafe fn alloc_zeroed(&self, layout: Layout) -> *mut u8 {
        // SAFETY: the caller provides a valid, nonzero layout. Forward the
        // zeroing obligation directly to System and never touch the bytes.
        let ptr = unsafe { System.alloc_zeroed(layout) };
        record_new(ptr, layout.size())
    }

    unsafe fn dealloc(&self, ptr: *mut u8, layout: Layout) {
        // SAFETY: this live allocation came from System through this adapter.
        // The GlobalAlloc caller supplies the matching original layout.
        unsafe { System.dealloc(ptr, layout) };
        FREE.fetch_add(1, Relaxed);
        RELEASED.fetch_add(layout.size(), Relaxed);
    }

    unsafe fn realloc(&self, ptr: *mut u8, layout: Layout, new_size: usize) -> *mut u8 {
        // SAFETY: the caller supplies the matching live allocation and layout
        // and a valid nonzero replacement size with the same alignment.
        let new_ptr = unsafe { System.realloc(ptr, layout, new_size) };
        if !new_ptr.is_null() {
            REALLOC.fetch_add(1, Relaxed);
            // Count a successful replacement as the full new request and
            // retirement of the old request, even when the address is unchanged.
            REQUESTED.fetch_add(new_size, Relaxed);
            RELEASED.fetch_add(layout.size(), Relaxed);
        }
        new_ptr
    }
}

// These loads are a diagnostic snapshot only in a quiet, single-threaded
// window. A process with concurrent allocator traffic needs another design.
fn snapshot() -> [usize; 5] {
    [
        ALLOC.load(Relaxed),
        REALLOC.load(Relaxed),
        FREE.load(Relaxed),
        REQUESTED.load(Relaxed),
        RELEASED.load(Relaxed),
    ]
}

fn main() -> Result<(), EncodeError> {
    println!("case,policy,bytes,max_capacity,retained,alloc,realloc,free,requested,released");
    for case in CASES {
        let inputs = case.inputs();
        verify(&inputs);
        for policy in POLICIES {
            let mut max_capacity = 0_usize;
            let mut bytes = 0_usize;
            let before = snapshot();
            let retained = batch(black_box(&inputs), policy, |output, capacity| {
                let _ = black_box(output);
                bytes += output.len();
                max_capacity = max_capacity.max(capacity);
            })?;
            let after = snapshot();
            // The interval must fit in the counter width. These sample batches
            // are small. Discard any result where a whole wrap is plausible.
            let [alloc, realloc, free, requested, released]: [usize; 5] =
                std::array::from_fn(|i| after[i].wrapping_sub(before[i]));
            let name = case.name();
            let strategy = policy.name();
            println!(
                "{name},{strategy},{bytes},{max_capacity},{retained},{alloc},{realloc},{free},{requested},{released}"
            );
        }
    }
    Ok(())
}
