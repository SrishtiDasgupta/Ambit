#include "gate_wait_v01.h"

#include "gate_store_v01.h"

#include <errno.h>
#include <stdio.h>
#include <sys/stat.h>
#include <time.h>

#define AMBIT_GATE_TIMEOUT_SECONDS_V01 120
#define AMBIT_GATE_POLL_NANOSECONDS_V01 100000000L

static int reached(const struct timespec *now, const struct timespec *deadline) {
    return now->tv_sec > deadline->tv_sec ||
           (now->tv_sec == deadline->tv_sec && now->tv_nsec >= deadline->tv_nsec);
}

int ambit_gate_wait_v01(
    const char *root,
    const char *filename,
    char **payload,
    size_t *payload_size
) {
    char path[4096];
    struct timespec deadline;
    struct timespec now;
    struct timespec interval = {0, AMBIT_GATE_POLL_NANOSECONDS_V01};
    struct stat metadata;

    if (root == NULL || filename == NULL || payload == NULL || payload_size == NULL ||
        snprintf(path, sizeof(path), "%s/%s", root, filename) < 0 ||
        clock_gettime(CLOCK_MONOTONIC, &deadline) != 0) {
        return -1;
    }
    deadline.tv_sec += AMBIT_GATE_TIMEOUT_SECONDS_V01;
    for (;;) {
        if (lstat(path, &metadata) == 0) {
            return ambit_gate_read_v01(root, filename, payload, payload_size);
        }
        if (errno != ENOENT || clock_gettime(CLOCK_MONOTONIC, &now) != 0 ||
            reached(&now, &deadline)) {
            return -1;
        }
        while (nanosleep(&interval, &interval) != 0) {
            if (errno != EINTR) {
                return -1;
            }
        }
        interval.tv_sec = 0;
        interval.tv_nsec = AMBIT_GATE_POLL_NANOSECONDS_V01;
    }
}
