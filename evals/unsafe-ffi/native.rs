//! Compiled separately with the actual native objects by test_unsafe_ffi.py.
#![deny(unsafe_op_in_unsafe_fn)]

mod bridge;

use bridge::{DecodeError, Header, Kind, RawHeader};
use core::ffi::{c_int, c_void};
use std::mem::{align_of, offset_of, size_of};

type Visitor = unsafe extern "C" fn(u8, *mut c_void) -> c_int;

// SAFETY: these declarations match frame.h in the test build. The host
// toolchains must agree on the C ABI, including size_t and struct packing.
unsafe extern "C" {
    fn rcs_decode(data: *const u8, len: usize, out: *mut RawHeader) -> c_int;
    fn rcs_layout(selector: u32) -> usize;
    fn rcs_visit(data: *const u8, len: usize, visit: Option<Visitor>, ctx: *mut c_void) -> c_int;
    fn rcs_check_exports() -> c_int;
}

fn confirm_layout() {
    let rust_layout = [
        size_of::<RawHeader>(),
        align_of::<RawHeader>(),
        offset_of!(RawHeader, kind),
        offset_of!(RawHeader, units),
        offset_of!(RawHeader, flags),
    ];
    for (selector, expected) in rust_layout.into_iter().enumerate() {
        // SAFETY: rcs_layout takes any selector and has no pointer arguments.
        let observed = unsafe { rcs_layout(selector as u32) };
        assert_eq!(observed, expected, "ABI selector {selector}");
    }
}

fn read_record(bytes: &[u8]) -> Result<Header, DecodeError> {
    // SAFETY: frame.c implements the output and lifetime guarantees in
    // frame.h. The input is borrowed synchronously for this call.
    unsafe { bridge::decode_with(bytes, rcs_decode) }
}

#[test]
fn decode_across_c_abi() {
    confirm_layout();
    assert_eq!(read_record(&[]), Err(DecodeError::Short));
    assert_eq!(
        read_record(&[1, 0x78, 0x56, 0x34, 0xf2, 3, 0]),
        Ok(Header {
            kind: Kind::Packed,
            units: 0xf234_5678,
            flags: 3,
        })
    );
    assert_eq!(
        read_record(&[250, 1, 2, 3, 4, 0, 0]),
        Err(DecodeError::UnknownKind(250))
    );
    assert_eq!(
        read_record(&[0, 1, 2, 3, 4, 0, 128]),
        Err(DecodeError::UnknownFlags(0x8000))
    );
}

struct State {
    stop: u8,
    seen: usize,
}

/// # Safety
/// ctx must point to the initiating call's exclusive State for this invocation.
unsafe extern "C" fn visit(byte: u8, ctx: *mut c_void) -> c_int {
    // SAFETY: only visit_bytes supplies this context. Its local State
    // outlives this call and callbacks cannot overlap or re-enter.
    let state = unsafe { &mut *ctx.cast::<State>() };
    state.seen = state.seen.saturating_add(1);
    c_int::from(byte == state.stop)
}

fn visit_bytes(bytes: &[u8], stop: u8) -> (c_int, usize) {
    let mut state = State { stop, seen: 0 };
    let ctx = std::ptr::from_mut(&mut state).cast::<c_void>();
    // SAFETY: frame.h guarantees sequential calls on this thread, no
    // retention and no callbacks after return. State is untouched by this
    // caller during the call. visit never panics or re-enters.
    let status = unsafe { rcs_visit(bytes.as_ptr(), bytes.len(), Some(visit), ctx) };
    (status, state.seen)
}

#[test]
fn synchronous_callback_owns_no_context() {
    // SAFETY: the empty span may be null. A missing callback is a defined
    // error even for an empty span, and no context can be accessed.
    let missing = unsafe { rcs_visit(std::ptr::null(), 0, None, std::ptr::null_mut()) };
    assert_eq!(missing, bridge::INVALID);
    assert_eq!(visit_bytes(&[], 3), (0, 0));
    assert_eq!(visit_bytes(&[1, 2, 3], 2), (3, 2));
    assert_eq!(visit_bytes(&[1, 2, 3], 9), (0, 3));
}

#[test]
fn c_calls_rust_exports() {
    // SAFETY: caller.c uses only the inputs permitted by frame.h.
    let line = unsafe { rcs_check_exports() };
    assert_eq!(line, 0, "C caller failed at source line {line}");
}
