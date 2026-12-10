/* One worker in the E3 shared-start open-rate fixture. */
#define _GNU_SOURCE
#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>
#ifdef __linux__
#include <sys/timex.h>
#define EVENT_CLOCK CLOCK_BOOTTIME
#else
#define EVENT_CLOCK CLOCK_MONOTONIC
#endif

#define NS UINT64_C(1000000000)
#define BIN_NS UINT64_C(100000000)
#define BINS 300U
#define RATE UINT64_C(64000)

struct sample {
    uint64_t start;
    uint64_t end;
    uint64_t present;
    uint64_t missing;
};

static uint64_t now(clockid_t clock)
{
    struct timespec value;
    if (clock_gettime(clock, &value) != 0) {
        perror("clock_gettime");
        exit(1);
    }
    return (uint64_t)value.tv_sec * NS + (uint64_t)value.tv_nsec;
}

static void wait_until(uint64_t deadline)
{
    uint64_t current;
    while ((current = now(EVENT_CLOCK)) < deadline) {
        uint64_t remaining = deadline - current;
        struct timespec nap = {(time_t)(remaining / NS), (long)(remaining % NS)};
        if (nanosleep(&nap, NULL) != 0 && errno != EINTR) {
            perror("nanosleep");
            exit(1);
        }
    }
}

static void checked_open(int missing)
{
    int descriptor = open(missing ? "p3b-missing" : "p3b-present", O_RDONLY);
    if (missing ? (descriptor >= 0 || errno != ENOENT) : (descriptor < 0 || close(descriptor) != 0)) {
        fputs("open fixture returned an unexpected outcome\n", stderr);
        exit(1);
    }
}

int main(int argc, char **argv)
{
    if (argc != 2 || argv[1][0] < '0' || argv[1][0] > '9') return 2;
    char *end;
    errno = 0;
    uint64_t release_realtime = strtoull(argv[1], &end, 10);
    if (errno || *end) return 2;
    uint64_t lower = now(EVENT_CLOCK);
    uint64_t realtime = now(CLOCK_REALTIME);
    uint64_t upper = now(EVENT_CLOCK);
    long clock_max_error_us = -1;
    int clock_state = -1;
#ifdef __linux__
    struct timex discipline = {0};
    clock_state = adjtimex(&discipline);
    clock_max_error_us = discipline.maxerror;
#endif
    if (release_realtime <= realtime || release_realtime - realtime > 60 * NS) return 2;
    uint64_t release = lower + (upper - lower) / 2 + release_realtime - realtime;
    struct sample bins[BINS] = {{0}};
    uint64_t total = 0;
    wait_until(release);
    uint64_t observed_start = now(EVENT_CLOCK);
    for (unsigned int bin = 0; bin < BINS; ++bin) {
        uint64_t scheduled = release + bin * BIN_NS;
        uint64_t end_ns = scheduled + BIN_NS;
        struct sample *sample = &bins[bin];
        sample->start = now(EVENT_CLOCK);
        uint64_t current = sample->start;
        while (current < end_ns) {
            int missing = (int)(total++ % 2);
            checked_open(missing);
            if (missing) ++sample->missing;
            else ++sample->present;
            if ((sample->present + sample->missing) % 32 == 0) {
                uint64_t due = scheduled + (sample->present + sample->missing) * NS / RATE;
                wait_until(due < end_ns ? due : end_ns);
            }
            current = now(EVENT_CLOCK);
        }
        sample->end = current;
    }
    printf("{\"pid\":%ld,\"release_realtime_ns\":%" PRIu64 ",\"clock_sample\":[%" PRIu64 ",%" PRIu64 ",%" PRIu64
           "],\"clock_state\":%d,\"clock_max_error_us\":%ld,\"start_boottime_ns\":%" PRIu64 ",\"bins\":[",
           (long)getpid(), release_realtime, lower, realtime, upper, clock_state, clock_max_error_us, observed_start);
    for (unsigned int i = 0; i < BINS; ++i) {
        const struct sample *sample = &bins[i];
        printf("%s{\"start_ns\":%" PRIu64 ",\"end_ns\":%" PRIu64 ",\"present\":%" PRIu64 ",\"missing\":%" PRIu64 "}",
               i == 0 ? "" : ",", sample->start, sample->end, sample->present, sample->missing);
    }
    puts("]}");
    return 0;
}
