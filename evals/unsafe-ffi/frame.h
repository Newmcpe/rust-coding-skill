#ifndef RCS_FRAME_H
#define RCS_FRAME_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

enum { RCS_OK = 0, RCS_INVALID = 1, RCS_SHORT = 2, RCS_STOP = 3 };

/* This is a native result object. Its padding is not part of the 7-byte input. */
typedef struct {
    uint8_t kind;
    uint32_t units;
    uint16_t flags;
} RcsHeader;

/* All calls are synchronous, retain no caller pointers and do not unwind.
 * Lengths count bytes. NULL with zero length denotes empty input. NULL with a
 * nonzero length and NULL output pointers return RCS_INVALID. For a nonempty
 * accepted span, data must name len initialized bytes in one live object that
 * remains readable and unchanged through return. Non-null outputs must point
 * to aligned, writable, exclusively held storage disjoint from the input.
 *
 * Decode the first seven bytes. Byte 0 is kind. Bytes 1 through 4 are
 * little-endian uint32_t units. Bytes 5 and 6 are little-endian uint16_t
 * flags. All kind and flag bits are returned as-is. Trailing bytes are ignored.
 * Short input returns RCS_SHORT. Only RCS_OK initializes all three fields.
 * Errors leave output untouched. The function never reads prior output. */
int rcs_decode(const uint8_t *data, size_t len, RcsHeader *out);

/* ABI observations from this translation unit: size, alignment and offsets. */
size_t rcs_layout(uint32_t selector);

/* Calls visit once per byte in order, on the calling thread, with no overlapping
 * invocations. visit must return normally and must not re-enter this operation.
 * A nonzero callback result stops iteration and returns RCS_STOP. A NULL
 * callback returns RCS_INVALID even for empty input. ctx is passed unchanged
 * and must meet the chosen callback's contract until rcs_visit returns. */
typedef int (*RcsVisit)(uint8_t byte, void *ctx);
int rcs_visit(const uint8_t *data, size_t len, RcsVisit visit, void *ctx);

/* Implemented in Rust. Checks len <= maximum signed pointer offset before
 * accessing data. Larger lengths return RCS_INVALID without a read or write.
 * RCS_OK writes the matching byte count. Errors leave output untouched. */
int rcs_count(const uint8_t *data, size_t len, uint8_t needle, size_t *out);

/* Rust allocates this immutable snapshot and transfers ownership to one
 * caller. On return new supplies a non-null handle. Allocation failure can
 * terminate the process. Do not copy the ownership, modify the object or
 * use C free. units borrows a live handle and writes one disjoint uint32_t
 * on RCS_OK. A NULL handle or output returns RCS_INVALID without a write.
 *
 * When every use has ended, pass the address of the owning slot to free.
 * The slot must be initialized, separate from the object, exclusively
 * accessible and writable. This call clears the slot and frees the object
 * in Rust. It accepts a NULL slot or a slot containing NULL as a no-op.
 * Every old alias is invalid after release. */
typedef struct RcsSnapshot RcsSnapshot;
RcsSnapshot *rcs_snapshot_new(uint32_t units);
int rcs_snapshot_units(const RcsSnapshot *snapshot, uint32_t *out);
void rcs_snapshot_free(RcsSnapshot **slot);

#ifdef RCS_WITH_RUST
/* C tester invoked by the Rust integration test. */
int rcs_check_exports(void);
#endif

#ifdef __cplusplus
}
#endif
#endif
