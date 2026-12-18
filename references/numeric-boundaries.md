# Numeric boundaries and slices

Trace a value from representation through arithmetic to its final use. Test the first rejected input at each step.

## Identify the contract

1. Name the unit and range. A count of records differs from a byte length. Keep persistent formats fixed-width with explicit byte order. Decode with e.g. `u32::from_be_bytes`. Use `usize` for local indexing, with a checked conversion when widths differ.
2. Choose a conversion. Use `From` for lossless widening and `TryFrom` to reject values outside the destination range. A negative signed value cast to an unsigned integer can become a large positive one. Reserve truncating casts for documented bit extraction. Test both sides of any signed boundary.
3. Choose arithmetic by consequence. For ordinary integer addition, subtraction and multiplication, overflow checks depend on build settings. Never use a debug panic as input validation.

| Contract | Operation | Failure to catch |
| --- | --- | --- |
| Length, allocation, quota, unique ID | Checked arithmetic and an explicit failure path | A wrapped size may look valid |
| Window extending left of the first item | `saturating_sub` if clipping is intended | Clipping a corrupt input can silently accept it |
| Modular sequence or checksum | `wrapping_add` with a stated modulus of 2 to the type width | Rollover can repeat a live ID |
| Multiword arithmetic | `overflowing_add` and propagate carry | Dropping the flag changes the result |

Check division by zero and signed minimum divided by −1 separately. A wrapping division still panics for zero. `checked_shl` checks the shift count, so also check for discarded high bits when scaling must be lossless. An atomic `fetch_add` wraps even with overflow checks enabled. For bounded atomic allocation see `references/atomic-protocols.md`.

## Worked example — borrowed records

The decoder accepts a byte offset and a wire count of four-byte records. The format permits trailing bytes. Return a view into the original input. Reject arithmetic overflow and truncation before indexing.

```rust
pub fn records(input: &[u8], start: usize, count: u64) -> Option<&[u8]> {
    let bytes = usize::try_from(count).ok()?.checked_mul(4)?;
    let end = start.checked_add(bytes)?;
    input.get(start..end)
}
```

Here all invalid spans mean absence. Use a typed error when callers need to distinguish an invalid length from a short read. For streaming input impose the format's size limit before reserving memory. An in-bounds range alone cannot authorize an arbitrary allocation.

| Input length, start, count | Expected |
| --- | --- |
| 8, 4, 1 | Last four bytes |
| 8, 8, 0 | Empty slice |
| 8, 9, 0 | Reject invalid start |
| 7, 4, 1 | Reject short input |
| 8, usize::MAX, 1 | Reject addition overflow |
| 8, 0, (usize::MAX / 4) + 1 as a wire count | Reject the first multiplication that would wrap to zero |
| 8, 0, u64::MAX | Reject conversion or multiplication overflow |

For text, `str::get` checks UTF-8 boundaries too. In “aé”, bytes 1..3 cover é and 1..2 splits it. A Rust `char` is one Unicode scalar. A grapheme may span several scalars. Keep arbitrary bytes as `&[u8]` until decoding succeeds. A byte string literal is a reference to a byte array and can coerce to a byte slice.

## Scalars and layout

- Validate numeric Unicode input with `char::from_u32`. Reject surrogates and values above U+10FFFF. Decode booleans according to the format, for example accepting only 0 and 1. Never reinterpret arbitrary bits as a Rust `bool`, `char`, reference or enum.
- A tuple, an array and a slice encode different promises. Use a tuple for fixed positions with distinct roles, `[T; N]` for exactly N homogeneous values and `&[T]` for a borrowed run. Convert a slice to an array reference with `try_into()` when an operation requires exactly N elements. Vec capacity describes storage, while length bounds initialized elements.
- For floats, decide whether NaN, infinity and negative zero carry meaning. Reject nonfinite input before range checks when finite values are required. For finite approximate measurements combine absolute tolerance near zero with relative tolerance at scale. Exact equality suits exact domain values. Use `total_cmp` when sorting requires a total order and its treatment of NaNs and signed zero fits. A float-to-integer cast truncates toward zero, saturates out of range and maps NaN to zero. Validate the rounding policy and range first. For example, an integral f64 intended for u32 must lie in [0, 4294967296).
