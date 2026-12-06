/* Operator-scoped compatibility shim for the pinned E2 DNS collector. */
#define _GNU_SOURCE
#include <bpf/libbpf.h>
#include <dlfcn.h>
#include <stdint.h>
#include <stdlib.h>
#include <time.h>

static int64_t monotonic_ns(void)
{
    struct timespec value;
    if (clock_gettime(CLOCK_MONOTONIC, &value) != 0)
        abort();
    return (int64_t)value.tv_sec * INT64_C(1000000000) + value.tv_nsec;
}

int ring_buffer__poll(struct ring_buffer *ring, int timeout)
{
    static int (*real_poll)(struct ring_buffer *, int);
    static int64_t last_records;
    if (!real_poll) {
        real_poll = (int (*)(struct ring_buffer *, int))dlsym(RTLD_NEXT, "ring_buffer__poll");
        if (!real_poll)
            abort();
    }
    /* The DNS binary caps its idle wait at 25 ms. Preserve near-term batch
       flush deadlines after any records were drained. Preserve shutdown polls. */
    if (timeout == 25 && monotonic_ns() - last_records >= INT64_C(100000000))
        timeout = 100;
    int result = real_poll(ring, timeout);
    if (result > 0)
        last_records = monotonic_ns();
    return result;
}
