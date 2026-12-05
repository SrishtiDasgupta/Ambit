#ifndef AMBIT_COLLECTOR_DELIVERY_BATCH_V01_H
#define AMBIT_COLLECTOR_DELIVERY_BATCH_V01_H

#include <errno.h>
#include <stdio.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

/* One owner per stream. The producer's existing poll loop drives the idle
 * deadline. The sink may also be the existing bounded filesystem writer. */
#define AMBIT_DELIVERY_CAPACITY 65536U
#define AMBIT_DELIVERY_INTERVAL_NS UINT64_C(100000000)
struct ambit_delivery_batch_v01 {
    unsigned char data[AMBIT_DELIVERY_CAPACITY];
    size_t used;
    uint64_t deadline, written, short_writes;
    int error;
};
typedef ssize_t (*ambit_delivery_sink)(void *, const void *, size_t);

static inline ssize_t ambit_delivery_fd(void *opaque, const void *data, size_t size)
{
    return write(*(int *)opaque, data, size);
}

static inline uint64_t ambit_delivery_now(void)
{
    struct timespec now;
    if (clock_gettime(CLOCK_MONOTONIC, &now) != 0)
        return 0;
    return (uint64_t)now.tv_sec * UINT64_C(1000000000) + (uint64_t)now.tv_nsec;
}

static inline int ambit_delivery_flush(struct ambit_delivery_batch_v01 *b,
                                      ambit_delivery_sink sink, void *target)
{
    size_t offset = 0;
    if (b->error)
        return -1;
    while (offset < b->used) {
        size_t remain = b->used - offset;
        ssize_t n = sink(target, b->data + offset, remain);
        if (n < 0 && errno == EINTR)
            continue;
        if (n <= 0 || (size_t)n > remain) {
            b->error = n < 0 && errno ? errno : EIO;
            return -1;
        }
        if ((size_t)n < remain)
            ++b->short_writes;
        offset += (size_t)n;
        b->written += (size_t)n;
    }
    b->used = 0;
    b->deadline = 0;
    return 0;
}

static inline int ambit_delivery_wait(const struct ambit_delivery_batch_v01 *b, int maximum)
{
    uint64_t now, remaining_ms;
    if (!b->used)
        return maximum;
    now = ambit_delivery_now();
    if (!now || now >= b->deadline || b->error)
        return 0;
    remaining_ms = (b->deadline - now) / UINT64_C(1000000);
    return remaining_ms < (uint64_t)maximum ? (int)remaining_ms : maximum;
}

static inline int ambit_delivery_tick(struct ambit_delivery_batch_v01 *b,
                                     ambit_delivery_sink sink, void *target)
{
    if (b->error)
        return -1;
    if (b->used && ambit_delivery_wait(b, 100) == 0)
        return ambit_delivery_flush(b, sink, target);
    return 0;
}

static inline int ambit_delivery_append(struct ambit_delivery_batch_v01 *b,
                                        const void *data, size_t size,
                                        ambit_delivery_sink sink, void *target)
{
    const unsigned char *cursor = data;
    if (ambit_delivery_tick(b, sink, target) < 0)
        return -1;
    /* Keep fitting records whole at batch boundaries, including async filesystem
     * admissions whose accepted-byte counter must be a whole number of records. */
    if (size <= sizeof(b->data) && size > sizeof(b->data) - b->used
            && ambit_delivery_flush(b, sink, target) < 0)
        return -1;
    while (size) {
        size_t room = sizeof(b->data) - b->used;
        size_t part = size < room ? size : room;
        if (!b->used) {
            uint64_t now = ambit_delivery_now();
            if (!now) {
                b->error = EIO;
                return -1;
            }
            b->deadline = now + AMBIT_DELIVERY_INTERVAL_NS;
        }
        memcpy(b->data + b->used, cursor, part);
        b->used += part;
        cursor += part;
        size -= part;
        if (b->used == sizeof(b->data) && ambit_delivery_flush(b, sink, target) < 0)
            return -1;
    }
    return 0;
}
static inline void ambit_delivery_report(const struct ambit_delivery_batch_v01 *b)
{
    (void)fprintf(stderr, "ambit-delivery written=%" PRIu64 " short_writes=%" PRIu64
                  " storage_errno=%d\n", b->written, b->short_writes, b->error);
}
#endif
