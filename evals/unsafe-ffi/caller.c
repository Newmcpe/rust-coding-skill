#include "frame.h"
#include <stdio.h>

/* Keep checks active under NDEBUG. Return the failing source line. */
#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "caller.c line %d failed: %s\n", __LINE__, #expr); \
    return __LINE__; \
} } while (0)

#ifdef RCS_WITH_RUST
/* Compiled only as a C object. Called by the Rust integration test. */
int rcs_check_exports(void) {
    const uint8_t sample[] = {7, 0, 7, 255};
    size_t count = 99;
    CHECK(rcs_count(NULL, 0, 7, &count) == RCS_OK && count == 0);
    CHECK(rcs_count(sample, sizeof sample, 7, &count) == RCS_OK && count == 2);
    CHECK(rcs_count(sample, sizeof sample, 9, &count) == RCS_OK && count == 0);
    count = 99;
    CHECK(rcs_count(NULL, 1, 0, &count) == RCS_INVALID && count == 99);
    CHECK(rcs_count(sample, SIZE_MAX, 0, &count) == RCS_INVALID && count == 99);
    CHECK(rcs_count(sample, sizeof sample, 0, NULL) == RCS_INVALID);
    RcsSnapshot *handle = rcs_snapshot_new(UINT32_C(0xf2345678));
    uint32_t units = 0;
    CHECK(handle != NULL);
    CHECK(rcs_snapshot_units(handle, NULL) == RCS_INVALID);
    CHECK(rcs_snapshot_units(handle, &units) == RCS_OK);
    CHECK(units == UINT32_C(0xf2345678));
    rcs_snapshot_free(&handle);
    CHECK(handle == NULL);
    units = 11;
    CHECK(rcs_snapshot_units(handle, &units) == RCS_INVALID && units == 11);
    rcs_snapshot_free(&handle);
    rcs_snapshot_free(NULL);

    return 0;
}
#else
#ifdef __cplusplus
#define ALIGN_OF(T) alignof(T)
extern "C" {
#else
#define ALIGN_OF(T) _Alignof(T)
#endif

struct VisitState { size_t seen; uint32_t sum; uint8_t stop; };

static int collect(uint8_t value, void *ctx) {
    struct VisitState *state = (struct VisitState *)ctx;
    state->seen += 1;
    state->sum += value;
    return value == state->stop;
}

#ifdef __cplusplus
}
#endif

int main(void) {
    CHECK(rcs_layout(0) == sizeof(RcsHeader));
    CHECK(rcs_layout(1) == ALIGN_OF(RcsHeader));
    CHECK(rcs_layout(2) == offsetof(RcsHeader, kind));
    CHECK(rcs_layout(3) == offsetof(RcsHeader, units));
    CHECK(rcs_layout(4) == offsetof(RcsHeader, flags));
    CHECK(rcs_layout(5) == SIZE_MAX);

    uint8_t frame[] = {1, 0x78, 0x56, 0x34, 0xf2, 0xcd, 0xab, 99};
    RcsHeader result = {7, 8, 9};
    CHECK(rcs_decode(NULL, 0, &result) == RCS_SHORT);
    CHECK(rcs_decode(NULL, 1, &result) == RCS_INVALID);
    CHECK(rcs_decode(frame, 7, NULL) == RCS_INVALID);
    for (size_t len = 0; len < 7; ++len) {
        CHECK(rcs_decode(frame, len, &result) == RCS_SHORT);
        CHECK(result.kind == 7 && result.units == 8 && result.flags == 9);
    }
    for (unsigned kind = 0; kind < 256; ++kind) {
        frame[0] = (uint8_t)kind;
        CHECK(rcs_decode(frame, 7, &result) == RCS_OK);
        CHECK(result.kind == kind && result.units == UINT32_C(0xf2345678));
        CHECK(result.flags == UINT16_C(0xabcd));
    }
    CHECK(rcs_decode(frame, sizeof frame, &result) == RCS_OK);
    CHECK(result.kind == 255 && result.units == UINT32_C(0xf2345678));
    const uint8_t data[] = {1, 2, 3};
    struct VisitState ctx = {0, 0, 2};
    CHECK(rcs_visit(NULL, 0, NULL, NULL) == RCS_INVALID);
    CHECK(rcs_visit(NULL, 0, collect, &ctx) == RCS_OK);
    CHECK(rcs_visit(NULL, 1, collect, &ctx) == RCS_INVALID);
    CHECK(rcs_visit(data, 3, NULL, &ctx) == RCS_INVALID);
    CHECK(ctx.seen == 0 && ctx.sum == 0);
    CHECK(rcs_visit(data, 3, collect, &ctx) == RCS_STOP);
    CHECK(ctx.seen == 2 && ctx.sum == 3);
    ctx.seen = 0;
    ctx.sum = 0;
    ctx.stop = 255;
    CHECK(rcs_visit(data, 3, collect, &ctx) == RCS_OK);
    CHECK(ctx.seen == 3 && ctx.sum == 6);

    printf("Native checks passed. RcsHeader size=%zu align=%zu offsets=%zu,%zu,%zu\n",
           sizeof(RcsHeader), (size_t)ALIGN_OF(RcsHeader),
           offsetof(RcsHeader, kind), offsetof(RcsHeader, units),
           offsetof(RcsHeader, flags));
    return 0;
}
#endif
