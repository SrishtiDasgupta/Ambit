#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>

#define NS UINT64_C(1000000000)
static uint64_t now(void)
{
    struct timespec value;
    if (clock_gettime(CLOCK_MONOTONIC, &value) != 0) exit(1);
    return (uint64_t)value.tv_sec * NS + (uint64_t)value.tv_nsec;
}

int main(int argc, char **argv)
{
    if (argc != 3) return 2;
    char *end;
    unsigned long rate = strtoul(argv[1], &end, 10);
    if (!*argv[1] || *end || rate > 1000000) return 2;
    unsigned long ms = strtoul(argv[2], &end, 10);
    if (!*argv[2] || *end || !ms || ms > 60000) return 2;
    uint64_t total = 0;
    for (unsigned int bin = 0; bin < 3; ++bin) {
        uint64_t start = now(), current = start, counts[2] = {0, 0};
        while (current - start < ms * UINT64_C(1000000)) {
            unsigned int missing = (unsigned int)(total++ % 2);
            int fd = open(missing ? "p3b-missing" : "p3b-present", O_RDONLY);
            if ((missing && (fd >= 0 || errno != ENOENT)) ||
                (!missing && (fd < 0 || close(fd) != 0))) return 1;
            counts[missing]++;
            /* Pace batches of 32; a separate sleep per open caps Linux's
             * generator rate well below the higher offered settings. */
            if (rate && (counts[0] + counts[1]) % 32 == 0) {
                uint64_t deadline = start + (counts[0] + counts[1]) * NS / rate;
                uint64_t t = now();
                if (deadline > t) {
                    uint64_t wait = deadline - t;
                    struct timespec delay = {(time_t)(wait / NS), (long)(wait % NS)};
                    while (nanosleep(&delay, &delay) != 0) if (errno != EINTR) return 1;
                }
            }
            current = now();
        }
        printf("{\"pid\":%ld,\"present\":%" PRIu64 ",\"missing\":%" PRIu64 ",\"elapsed_ns\":%" PRIu64 "}\n",
               (long)getpid(), counts[0], counts[1], current-start);
    }
    return 0;
}
