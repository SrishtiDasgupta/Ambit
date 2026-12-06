#define _GNU_SOURCE
#include <inttypes.h>
#include <pthread.h>
#include <sched.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>

struct lane {
    int cpu;
    uint64_t count, checksum, start, end;
};

static atomic_uint ready, go, done;

static uint64_t now(void)
{
    struct timespec value;
    if (clock_gettime(CLOCK_MONOTONIC, &value) != 0)
        abort();
    return (uint64_t)value.tv_sec * UINT64_C(1000000000) + (uint64_t)value.tv_nsec;
}

/* The supervisor calibrates a fixed iteration count before assigning arms. */
__attribute__((noinline))
static uint64_t spin(uint64_t count, uint64_t state)
{
    for (uint64_t i = 0; i < count; ++i) {
        state ^= state << 13;
        state ^= state >> 7;
        state ^= state << 17;
    }
    return state;
}

static void pin(struct lane *lane)
{
    cpu_set_t cpu;
    CPU_ZERO(&cpu);
    CPU_SET(lane->cpu, &cpu);
    if (pthread_setaffinity_np(pthread_self(), sizeof(cpu), &cpu) != 0)
        abort();
}

static void execute(struct lane *lane)
{
    lane->start = now();
    lane->checksum = spin(lane->count, (uint64_t)lane->cpu + 1U);
    lane->end = now();
    atomic_fetch_add_explicit(&done, 1, memory_order_release);
}

static void *run(void *arg)
{
    struct lane *lane = arg;
    pin(lane);
    atomic_fetch_add_explicit(&ready, 1, memory_order_release);
    while (!atomic_load_explicit(&go, memory_order_acquire))
        __asm__ volatile ("pause" ::: "memory");
    execute(lane);
    while (atomic_load_explicit(&go, memory_order_acquire) != 2)
        __asm__ volatile ("pause" ::: "memory");
    return NULL;
}

int main(int argc, char **argv)
{
    if (argc != 3)
        return 2;
    unsigned n = (unsigned)strtoul(argv[1], NULL, 10);
    uint64_t count = strtoull(argv[2], NULL, 10);
    if ((n != 1 && n != 8) || count == 0)
        return 2;
    struct lane lanes[8] = {0};
    pthread_t workers[8];
    for (unsigned i = 0; i < n; ++i) {
        lanes[i].cpu = (int)i;
        lanes[i].count = count;
        if (i && pthread_create(&workers[i], NULL, run, &lanes[i]) != 0)
            abort();
    }
    pin(&lanes[0]);
    while (atomic_load_explicit(&ready, memory_order_acquire) != n - 1)
        sched_yield();
    puts("ready");
    fflush(stdout);
    if (getchar() != '\n')
        abort();
    atomic_store_explicit(&go, 1, memory_order_release);
    execute(&lanes[0]);
    while (atomic_load_explicit(&done, memory_order_acquire) != n)
        __asm__ volatile ("pause" ::: "memory");
    atomic_store_explicit(&go, 2, memory_order_release);
    for (unsigned i = 0; i < n; ++i) {
        if (i && pthread_join(workers[i], NULL) != 0)
            abort();
        printf("%d %" PRIu64 " %" PRIu64 " %" PRIu64 "\n",
               lanes[i].cpu, lanes[i].start, lanes[i].end, lanes[i].checksum);
    }
    return 0;
}
