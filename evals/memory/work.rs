//! An identical byte encoder under three scratch-buffer policies.
//! The application limit is on encoded bytes, including the four-byte count.
#![forbid(unsafe_code)]

use std::collections::TryReserveError;
use std::mem::size_of;

pub const KEEP_BYTES: usize = 4096;
pub const MAX_BYTES: usize = 131_076;
pub const FRAMES: usize = 32;
const HEADER: usize = size_of::<u32>();
const WIDTH: usize = size_of::<u16>();

#[derive(Debug)]
pub enum EncodeError {
    SizeOverflow,
    OverLimit,
    Reserve(TryReserveError),
}

fn plan(words: usize, limit: usize) -> Result<(u32, usize), EncodeError> {
    let count = u32::try_from(words).map_err(|_| EncodeError::SizeOverflow)?;
    let needed = words
        .checked_mul(WIDTH)
        .and_then(|bytes| bytes.checked_add(HEADER))
        .ok_or(EncodeError::SizeOverflow)?;
    if needed > limit {
        return Err(EncodeError::OverLimit);
    }
    Ok((count, needed))
}

/// Replace out with a little-endian u32 count followed by little-endian u16s.
///
/// # Errors
/// A size, limit or reported reservation failure leaves the prior bytes intact.
/// The byte limit does not constrain capacity, allocator overhead or process RSS.
pub fn encode_into(out: &mut Vec<u8>, words: &[u16], limit: usize) -> Result<(), EncodeError> {
    let (count, needed) = plan(words.len(), limit)?;
    // Reservation is relative to the current length. Preserve old contents
    // through every fallible step. A shorter replacement needs no more space.
    let additional = needed.saturating_sub(out.len());
    out.try_reserve_exact(additional)
        .map_err(EncodeError::Reserve)?;

    out.clear();
    // Exactly needed pushes fit in the reserved capacity. Each pushed u8 is
    // initialized and none of these writes needs a second allocation.
    for byte in count.to_le_bytes() {
        out.push(byte);
    }
    for word in words {
        let [lo, hi] = word.to_le_bytes();
        out.push(lo);
        out.push(hi);
    }
    Ok(())
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Policy {
    Fresh,
    Keep,
    Capped,
}

pub const POLICIES: [Policy; 3] = [Policy::Fresh, Policy::Keep, Policy::Capped];

impl Policy {
    pub fn name(self) -> &'static str {
        match self {
            Self::Fresh => "fresh",
            Self::Keep => "keep",
            Self::Capped => "capped",
        }
    }

    fn retains(self, capacity: usize) -> bool {
        match self {
            Self::Fresh => false,
            Self::Keep => true,
            Self::Capped => capacity <= KEEP_BYTES,
        }
    }

    fn reset(self, buffer: &mut Vec<u8>) {
        if self.retains(buffer.capacity()) {
            buffer.clear();
        } else {
            *buffer = Vec::new();
        }
    }
}

#[derive(Clone, Copy, Debug)]
pub enum Case {
    Steady,
    Spike,
    Above,
}

pub const CASES: [Case; 3] = [Case::Steady, Case::Spike, Case::Above];

impl Case {
    pub fn name(self) -> &'static str {
        match self {
            Self::Steady => "steady",
            Self::Spike => "spike",
            Self::Above => "above",
        }
    }

    /// The input is built once outside the observation and timing windows.
    pub fn inputs(self) -> Vec<Vec<u16>> {
        (0..FRAMES)
            .map(|i| {
                let words: usize = match self {
                    Self::Steady => 64,
                    Self::Spike if i == 16 => 65_536,
                    Self::Spike => 64,
                    Self::Above => 2048,
                };
                // The modulo is part of the deterministic sample data.
                (0..words).map(|j| ((17 * i + j) % 65_536) as u16).collect()
            })
            .collect()
    }
}

/// Each batch starts with empty scratch. The observer consumes the view
/// before reset. Returns retained byte capacity after the last reset, just
/// before the local owner is dropped. No output borrow escapes this call.
///
/// # Errors
/// Propagates an encoding error. Earlier observations are already committed.
pub fn batch(
    inputs: &[Vec<u16>],
    policy: Policy,
    mut observe: impl FnMut(&[u8], usize),
) -> Result<usize, EncodeError> {
    let mut scratch = Vec::new();
    for frame in inputs {
        encode_into(&mut scratch, frame, MAX_BYTES)?;
        observe(&scratch, scratch.capacity());
        policy.reset(&mut scratch);
    }
    Ok(scratch.capacity())
}

/// Independently reconstruct every expected frame before benchmarking.
///
/// # Panics
/// Stops the example if any encoded byte, record count or retention rule differs.
pub fn verify(inputs: &[Vec<u16>]) {
    for policy in POLICIES {
        let mut next = inputs.iter();
        let retained = batch(inputs, policy, |bytes, capacity| {
            let frame = next.next().expect("unexpected extra frame");
            let mut reference = u32::try_from(frame.len()).unwrap().to_le_bytes().to_vec();
            reference.extend(frame.iter().flat_map(|x| x.to_le_bytes()));
            assert_eq!(bytes, reference.as_slice());
            assert!(capacity >= bytes.len());
        })
        .expect("fixture fits");
        assert!(next.next().is_none());
        match policy {
            Policy::Fresh => assert_eq!(retained, 0),
            Policy::Capped => assert!(retained <= KEEP_BYTES),
            Policy::Keep => {}
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn exact_bytes_and_endianness() {
        let mut out = vec![99];
        encode_into(&mut out, &[0x1234, 0xff00], 8).unwrap();
        assert_eq!(out, [2, 0, 0, 0, 0x34, 0x12, 0, 0xff]);
    }

    #[test]
    fn empty_frame_still_has_a_header() {
        let mut out = vec![7; 10];
        encode_into(&mut out, &[], HEADER).unwrap();
        assert_eq!(out, [0; HEADER]);
    }

    #[test]
    fn rejected_replacement_preserves_old_bytes() {
        let mut out = vec![41, 42];
        assert!(matches!(
            encode_into(&mut out, &[9, 10], 7),
            Err(EncodeError::OverLimit)
        ));
        assert_eq!(out, [41, 42]);
        assert!(matches!(
            encode_into(&mut out, &[], 3),
            Err(EncodeError::OverLimit)
        ));
        assert_eq!(out, [41, 42]);
    }

    #[test]
    fn large_counts_need_no_large_test_allocation() {
        assert!(matches!(
            plan(usize::MAX, usize::MAX),
            Err(EncodeError::SizeOverflow)
        ));
        assert_eq!(plan(65_536, MAX_BYTES).unwrap().1, MAX_BYTES);
        assert!(matches!(plan(65_537, MAX_BYTES), Err(EncodeError::OverLimit)));
    }

    #[test]
    fn reuse_with_nonzero_previous_length() {
        let mut out = Vec::with_capacity(80);
        out.extend_from_slice(&[0; 9]);
        let old_capacity = out.capacity();
        encode_into(&mut out, &[11; 20], 44).unwrap();
        assert_eq!(out.len(), 44);
        assert_eq!(out.capacity(), old_capacity);
        encode_into(&mut out, &[7], 6).unwrap();
        assert_eq!(out, [1, 0, 0, 0, 7, 0]);
        assert_eq!(out.capacity(), old_capacity);
    }

    #[test]
    fn existing_spare_capacity_can_be_insufficient() {
        let mut out = vec![123; 8].into_boxed_slice().into_vec();
        out.truncate(3);
        assert!(out.len() < out.capacity() && out.capacity() < 8196);
        encode_into(&mut out, &[13; 4096], MAX_BYTES).unwrap();
        assert_eq!(out.len(), 8196);
        assert_eq!(out[8195], 0);
    }

    #[test]
    fn all_policies_match_the_reference() {
        for case in CASES {
            verify(&case.inputs());
        }
    }

    #[test]
    fn only_oversized_scratch_is_released() {
        assert!(Policy::Capped.retains(KEEP_BYTES));
        assert!(!Policy::Capped.retains(KEEP_BYTES + 1));
        let mut small = vec![7; 64].into_boxed_slice().into_vec();
        let capacity = small.capacity();
        assert!(capacity > 0 && capacity <= KEEP_BYTES);
        Policy::Capped.reset(&mut small);
        assert!(small.is_empty());
        assert_eq!(small.capacity(), capacity);
        let mut large = vec![7; KEEP_BYTES + 1];
        Policy::Capped.reset(&mut large);
        assert_eq!(large.capacity(), 0);
    }

    #[test]
    fn retention_limit_applies_after_each_frame() {
        let frames = Case::Spike.inputs();
        let mut index = 0;
        let mut maximum = 0_usize;
        let retained = batch(&frames, Policy::Capped, |bytes, capacity| {
            if index == 16 {
                assert_eq!(bytes.len(), MAX_BYTES);
            }
            maximum = maximum.max(capacity);
            index += 1;
        })
        .unwrap();
        assert_eq!(index, FRAMES);
        assert!(maximum >= MAX_BYTES);
        assert!(retained <= KEEP_BYTES);
        assert_eq!(batch(&frames[..17], Policy::Capped, |_, _| {}).unwrap(), 0);
        assert!(batch(&frames, Policy::Keep, |_, _| {}).unwrap() >= MAX_BYTES);
    }

    #[test]
    fn output_just_above_limit_is_discarded() {
        let inputs = Case::Above.inputs();
        let retained = batch(&inputs, Policy::Capped, |bytes, _| {
            assert_eq!(bytes.len(), KEEP_BYTES + 4);
        })
        .unwrap();
        assert_eq!(retained, 0);
    }

    #[test]
    fn empty_batch_and_partial_failure() {
        assert_eq!(batch(&[], Policy::Keep, |_, _| {}).unwrap(), 0);
        let inputs = [vec![2; 3], vec![0; 65_537], vec![5]];
        let mut seen = 0;
        let result = batch(&inputs, Policy::Fresh, |_, _| seen += 1);
        assert!(matches!(result, Err(EncodeError::OverLimit)));
        assert_eq!(seen, 1);
    }

    #[test]
    fn capacity_is_measured_in_elements() {
        let v = Vec::<u32>::with_capacity(7);
        assert!(v.capacity() >= 7);
        assert_eq!(v.len(), 0);
        let z = Vec::<()>::new();
        assert_eq!(z.capacity(), usize::MAX);
        assert_eq!(z.capacity().checked_mul(size_of::<()>()), Some(0));
    }
}
