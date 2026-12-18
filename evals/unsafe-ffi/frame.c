#include "frame.h"

int rcs_decode(const uint8_t *data, size_t len, RcsHeader *out) {
    if (out == NULL || (data == NULL && len != 0)) {
        return RCS_INVALID;
    }
    if (len < 7) {
        return RCS_SHORT;
    }
    out->kind = data[0];
    out->units = (uint32_t)data[1] | ((uint32_t)data[2] << 8)
               | ((uint32_t)data[3] << 16) | ((uint32_t)data[4] << 24);
    out->flags = (uint16_t)((uint32_t)data[5] | ((uint32_t)data[6] << 8));
    return RCS_OK;
}

size_t rcs_layout(uint32_t selector) {
    switch (selector) {
    case 0: return sizeof(RcsHeader);
    case 1: return _Alignof(RcsHeader);
    case 2: return offsetof(RcsHeader, kind);
    case 3: return offsetof(RcsHeader, units);
    case 4: return offsetof(RcsHeader, flags);
    default: return SIZE_MAX;
    }
}

int rcs_visit(const uint8_t *data, size_t len, RcsVisit visit, void *ctx) {
    if (visit == NULL || (data == NULL && len != 0)) {
        return RCS_INVALID;
    }
    for (size_t i = 0; i < len; ++i) {
        if (visit(data[i], ctx) != 0) {
            return RCS_STOP;
        }
    }
    return RCS_OK;
}
