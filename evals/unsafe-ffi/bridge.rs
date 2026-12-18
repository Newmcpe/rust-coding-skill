//! Self-contained Rust side of the example in frame.h. No native linkage here.
//! For the calls across the real C ABI see native.rs and the Python runner.
#![deny(unsafe_op_in_unsafe_fn)]

use core::ffi::c_int;
use std::mem::MaybeUninit;

pub const OK: c_int = 0;
pub const INVALID: c_int = 1;
pub const SHORT: c_int = 2;

#[repr(C)]
pub struct RawHeader {
    pub kind: u8,
    pub units: u32,
    pub flags: u16,
}

#[derive(Debug, PartialEq, Eq)]
pub enum Kind {
    Plain,
    Packed,
}

#[derive(Debug, PartialEq, Eq)]
pub struct Header {
    pub kind: Kind,
    pub units: u32,
    pub flags: u16,
}

#[derive(Debug, PartialEq, Eq)]
pub enum DecodeError {
    Short,
    Foreign(c_int),
    UnknownKind(u8),
    UnknownFlags(u16),
}

pub type Decode = unsafe extern "C" fn(*const u8, usize, *mut RawHeader) -> c_int;

/// Decode into an ABI record first, then validate the domain values.
///
/// # Safety
/// The decoder must accept every input slice, including an empty one. It
/// may read only the supplied input range, write only into the output and
/// must neither retain pointers nor unwind. It must not read unwritten
/// output. On OK every field must be initialized. Any nonzero status is
/// permitted and must leave no owned resources for the caller to release.
///
/// # Errors
/// Returns the foreign status or the rejected tag or flag bits.
pub unsafe fn decode_with(bytes: &[u8], decode: Decode) -> Result<Header, DecodeError> {
    let mut slot = MaybeUninit::<RawHeader>::uninit();
    // SAFETY: bytes is a live readable slice. slot is unique, aligned storage
    // disjoint from bytes. The caller supplies the decoder contract above.
    let status = unsafe { decode(bytes.as_ptr(), bytes.len(), slot.as_mut_ptr()) };
    match status {
        SHORT => return Err(DecodeError::Short),
        OK => {}
        other => return Err(DecodeError::Foreign(other)),
    }
    // SAFETY: OK guarantees every integer field was written. Any bit pattern
    // is valid for those integers. Padding is never read as a byte sequence.
    let raw = unsafe { slot.assume_init() };
    let kind = match raw.kind {
        0 => Kind::Plain,
        1 => Kind::Packed,
        other => return Err(DecodeError::UnknownKind(other)),
    };
    if raw.flags & !0b11 != 0 {
        return Err(DecodeError::UnknownFlags(raw.flags));
    }
    Ok(Header {
        kind,
        units: raw.units,
        flags: raw.flags,
    })
}

/// Count occurrences without retaining caller memory. Returns INVALID for
/// a missing output, a null nonempty input or a length above isize::MAX.
/// No error changes the output. Empty input can be null.
///
/// # Safety
/// For a non-null input with a positive length up to isize::MAX, the range must be
/// initialized, readable, within one live allocation and unchanged until
/// return. A non-null output must be aligned, writable, exclusively available
/// for one usize and disjoint from the input. No range may wrap.
// SAFETY: frame.h reserves rcs_count as the unique C symbol of this fixture.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn rcs_count(
    data: *const u8,
    len: usize,
    needle: u8,
    out: *mut usize,
) -> c_int {
    if out.is_null() || len > isize::MAX as usize || (len != 0 && data.is_null()) {
        return INVALID;
    }
    let bytes: &[u8] = if len == 0 {
        &[]
    } else {
        // SAFETY: checked non-null and byte size. u8 has alignment 1.
        // The caller guarantees one live immutable range, used only here.
        unsafe { std::slice::from_raw_parts(data, len) }
    };
    let count = bytes.iter().filter(|&&byte| byte == needle).count();
    // SAFETY: the caller supplies exclusive, disjoint, aligned output
    // storage. The null case returned early. No previous value is read.
    unsafe { out.write(count) };
    OK
}

/// Rust owns the layout. C sees only a pointer to an incomplete struct.
#[repr(C)]
pub struct Snapshot {
    units: u32,
}

/// Transfer a fresh, immutable snapshot to the caller. A successful return
/// is non-null. The normal Box allocation failure policy applies.
// SAFETY: this fixture reserves the unique rcs_snapshot_new name in frame.h.
#[unsafe(no_mangle)]
pub extern "C" fn rcs_snapshot_new(units: u32) -> *mut Snapshot {
    Box::into_raw(Box::new(Snapshot { units }))
}

/// Copy the value without transferring ownership. Null arguments return INVALID.
///
/// # Safety
/// A non-null snapshot must come from rcs_snapshot_new and remain live and
/// unchanged throughout the call. A non-null output must be disjoint, aligned,
/// writable and exclusively available for one u32.
// SAFETY: frame.h reserves rcs_snapshot_units as the unique reader symbol.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn rcs_snapshot_units(snapshot: *const Snapshot, out: *mut u32) -> c_int {
    if snapshot.is_null() || out.is_null() {
        return INVALID;
    }
    // SAFETY: the caller keeps the original object live and unchanged.
    let units = unsafe { (*snapshot).units };
    // SAFETY: checked non-null, and the caller supplies disjoint output storage.
    unsafe { out.write(units) };
    OK
}

/// Consume the owning slot and clear it. A null slot or null handle is a no-op.
///
/// # Safety
/// A non-null slot must be initialized, aligned, uniquely readable and writable
/// and separate from the allocation. Its value must be null or the original
/// live pointer from rcs_snapshot_new. All other uses of the handle must have
/// finished. No copy of the old pointer may be used again.
// SAFETY: frame.h reserves rcs_snapshot_free as the unique release symbol.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn rcs_snapshot_free(slot: *mut *mut Snapshot) {
    if slot.is_null() {
        return;
    }
    // SAFETY: the caller supplies exclusive access to an initialized slot.
    let old = unsafe { slot.replace(std::ptr::null_mut()) };
    if !old.is_null() {
        // SAFETY: the slot transferred the one live Box pointer created by
        // rcs_snapshot_new. All outstanding uses have ended, including reads.
        unsafe { drop(Box::from_raw(old)) };
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::ptr;

    /// Rust stand-in for an output function, usable without native calls.
    ///
    /// # Safety
    /// The caller must meet the input and output requirements of rcs_decode
    /// in frame.h, including the live, disjoint ranges through return.
    unsafe extern "C" fn example(data: *const u8, len: usize, out: *mut RawHeader) -> c_int {
        if out.is_null() || (len > 0 && data.is_null()) {
            return INVALID;
        }
        if len < 7 {
            return SHORT;
        }
        // SAFETY: the caller supplies the readable input and len is at least 7.
        let chunk = unsafe { data.cast::<[u8; 7]>().read() };
        let [kind, a, b, c, d, e, f] = chunk;
        let record = RawHeader {
            kind,
            units: u32::from_le_bytes([a, b, c, d]),
            flags: u16::from_le_bytes([e, f]),
        };
        // SAFETY: output is non-null and the contract supplies fresh storage.
        unsafe { out.write(record) };
        OK
    }

    fn decode(bytes: &[u8]) -> Result<Header, DecodeError> {
        // SAFETY: example checks the length and initializes exactly one
        // complete record on OK, retaining no input or output pointer.
        unsafe { decode_with(bytes, example) }
    }

    #[test]
    fn short_input_never_reads_output() {
        for len in 0..7 {
            assert_eq!(decode(&[0; 7][..len]), Err(DecodeError::Short));
        }
    }

    #[test]
    fn unknown_status_does_not_publish_a_value() {
        extern "C" fn failed(_: *const u8, _: usize, _: *mut RawHeader) -> c_int {
            -7
        }
        // SAFETY: failed never touches either pointer and never returns OK.
        let result = unsafe { decode_with(&[], failed) };
        assert_eq!(result, Err(DecodeError::Foreign(-7)));
    }

    #[test]
    fn integers_before_domain_values() {
        for tag in 0..=u8::MAX {
            let result = decode(&[tag, 1, 2, 3, 4, 3, 0]);
            match tag {
                0 | 1 => {
                    let h = result.unwrap();
                    assert_eq!(h.kind, if tag == 0 { Kind::Plain } else { Kind::Packed });
                    assert_eq!(h.units, 0x0403_0201);
                    assert_eq!(h.flags, 3);
                }
                n => assert_eq!(result, Err(DecodeError::UnknownKind(n))),
            }
        }
        assert_eq!(
            decode(&[0, 0, 0, 0, 0, 0, 128]),
            Err(DecodeError::UnknownFlags(0x8000))
        );
    }

    #[test]
    fn release_clears_the_owning_slot() {
        let mut handle = rcs_snapshot_new(0xf234_5678);
        let mut result = 5;
        // SAFETY: handle owns one fresh snapshot, result is disjoint and
        // writable, and both reads finish before the only release of a live
        // pointer. Subsequent calls use the cleared slot or a permitted null.
        unsafe {
            assert_eq!(rcs_snapshot_units(handle, ptr::null_mut()), INVALID);
            assert_eq!(rcs_snapshot_units(handle, &mut result), OK);
            assert_eq!(result, 0xf234_5678);
            rcs_snapshot_free(&mut handle);
            assert!(handle.is_null());
            result = 11;
            assert_eq!(rcs_snapshot_units(handle, &mut result), INVALID);
            assert_eq!(result, 11);
            rcs_snapshot_free(&mut handle);
            rcs_snapshot_free(ptr::null_mut());
        }
    }

    #[test]
    fn count_accepts_null_only_for_empty_input() {
        let mut count = 42;
        // SAFETY: both null inputs are explicitly handled before any read.
        // The uniquely borrowed count remains valid for each call.
        unsafe {
            assert_eq!(rcs_count(ptr::null(), 1, 0, &mut count), INVALID);
            assert_eq!(count, 42);
            assert_eq!(rcs_count(ptr::null(), 0, 0, &mut count), OK);
            assert_eq!(count, 0);
        }
    }

    #[test]
    fn count_commits_only_on_success() {
        let data = [1_u8, 2, 1];
        let mut count = 42;
        // SAFETY: oversize and null-output cases return before access.
        // The successful call has a disjoint valid slice and a unique output.
        unsafe {
            assert_eq!(rcs_count(data.as_ptr(), usize::MAX, 1, &mut count), INVALID);
            assert_eq!(count, 42);
            assert_eq!(rcs_count(data.as_ptr(), 3, 1, ptr::null_mut()), INVALID);
            assert_eq!(rcs_count(data.as_ptr(), 3, 1, &mut count), OK);
        }
        assert_eq!(count, 2);
    }
}
