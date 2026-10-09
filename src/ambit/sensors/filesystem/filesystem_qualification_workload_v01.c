#define _GNU_SOURCE
#define _POSIX_C_SOURCE 200809L

#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

#define MAX_ATTEMPTS 20000U

struct counters {
    atomic_uint completed;
    atomic_uint succeeded;
    atomic_uint denied;
    atomic_uint failed;
    atomic_uint mismatched;
};

struct worker_input {
    const char *target;
    int expected_errno;
    struct counters *counts;
};

static int write_all(int descriptor, const char *value, size_t length);

static int canonical_absolute_path(const char *value)
{
    return value != NULL && value[0] == '/' && value[1] != '\0';
}

static int parse_u32(const char *text, uint32_t *result, int allow_zero)
{
    char *end = NULL;
    unsigned long value;

    if (text == NULL || text[0] == '\0' || text[0] == '-')
        return -1;
    errno = 0;
    value = strtoul(text, &end, 10);
    if (
        errno != 0 || end == text || *end != '\0' || value > UINT32_MAX
        || (!allow_zero && value == 0U)
    )
        return -1;
    *result = (uint32_t)value;
    return 0;
}

static int move_to_cgroup(const char *cgroup_path)
{
    char path[4096];
    char pid_text[32];
    int path_length;
    int pid_length;
    int descriptor;

    path_length = snprintf(path, sizeof(path), "%s/cgroup.procs", cgroup_path);
    pid_length = snprintf(pid_text, sizeof(pid_text), "%ld", (long)getpid());
    if (
        path_length < 0 || (size_t)path_length >= sizeof(path)
        || pid_length < 0 || (size_t)pid_length >= sizeof(pid_text)
    )
        return -1;
    descriptor = open(path, O_WRONLY | O_CLOEXEC | O_NOFOLLOW);
    if (descriptor < 0)
        return -1;
    if (write_all(descriptor, pid_text, (size_t)pid_length) != 0) {
        close(descriptor);
        return -1;
    }
    return close(descriptor);
}

static uint64_t monotonic_ns(void)
{
    struct timespec value;

    if (clock_gettime(CLOCK_MONOTONIC, &value) != 0)
        return 0U;
    return (uint64_t)value.tv_sec * 1000000000ULL + (uint64_t)value.tv_nsec;
}

static void observe_open(const char *target, int expected_errno, struct counters *counts)
{
    long descriptor;
    int observed_errno = 0;

    errno = 0;
    descriptor = syscall(SYS_openat, AT_FDCWD, target, O_RDONLY | O_CLOEXEC, 0);
    if (descriptor >= 0) {
        if (close((int)descriptor) != 0)
            observed_errno = errno == 0 ? EIO : errno;
    } else {
        observed_errno = errno;
    }
    if (observed_errno == 0)
        atomic_fetch_add(&counts->succeeded, 1U);
    else if (observed_errno == EACCES || observed_errno == EPERM)
        atomic_fetch_add(&counts->denied, 1U);
    else
        atomic_fetch_add(&counts->failed, 1U);
    if (observed_errno != expected_errno)
        atomic_fetch_add(&counts->mismatched, 1U);
    atomic_fetch_add(&counts->completed, 1U);
}

static void *thread_open(void *opaque)
{
    struct worker_input *input = opaque;

    observe_open(input->target, input->expected_errno, input->counts);
    return NULL;
}

static int run_concurrent(
    const char *target,
    uint32_t attempts,
    int expected_errno,
    struct counters *counts
)
{
    pthread_t *threads;
    struct worker_input input;
    uint32_t created = 0U;
    uint32_t index;
    int status = 0;

    threads = calloc(attempts, sizeof(*threads));
    if (threads == NULL)
        return -1;
    input.target = target;
    input.expected_errno = expected_errno;
    input.counts = counts;
    for (index = 0U; index < attempts; ++index) {
        if (pthread_create(&threads[index], NULL, thread_open, &input) != 0) {
            status = -1;
            break;
        }
        created++;
    }
    for (index = 0U; index < created; ++index) {
        if (pthread_join(threads[index], NULL) != 0)
            status = -1;
    }
    free(threads);
    return status;
}

static int run_churn(
    const char *target,
    uint32_t attempts,
    int expected_errno,
    struct counters *counts
)
{
    struct worker_input input;
    uint32_t index;

    input.target = target;
    input.expected_errno = expected_errno;
    input.counts = counts;
    for (index = 0U; index < attempts; ++index) {
        pthread_t thread;
        if (pthread_create(&thread, NULL, thread_open, &input) != 0)
            return -1;
        if (pthread_join(thread, NULL) != 0)
            return -1;
    }
    return 0;
}

static int write_all(int descriptor, const char *value, size_t length)
{
    while (length > 0U) {
        ssize_t written = write(descriptor, value, length);
        if (written < 0 && errno == EINTR)
            continue;
        if (written <= 0)
            return -1;
        value += (size_t)written;
        length -= (size_t)written;
    }
    return 0;
}

static int publish_result(
    int descriptor,
    const char *profile,
    uint32_t attempts,
    const struct counters *counts,
    uint64_t started_ns,
    uint64_t finished_ns
)
{
    char payload[1024];
    int length;

    length = snprintf(
        payload,
        sizeof(payload),
        "{\"attempts\":%u,\"completed\":%u,\"denied\":%u,"
        "\"failed\":%u,\"finished_monotonic_ns\":%llu,\"mismatched\":%u,"
        "\"pid\":%lu,\"profile\":\"%s\","
        "\"schema_version\":\"ambit.filesystem-qualification-workload/v0.1\","
        "\"started_monotonic_ns\":%llu,\"succeeded\":%u}\n",
        attempts,
        atomic_load(&counts->completed),
        atomic_load(&counts->denied),
        atomic_load(&counts->failed),
        (unsigned long long)finished_ns,
        atomic_load(&counts->mismatched),
        (unsigned long)getpid(),
        profile,
        (unsigned long long)started_ns,
        atomic_load(&counts->succeeded)
    );
    if (length < 0 || (size_t)length >= sizeof(payload))
        return -1;
    if (
        write_all(descriptor, payload, (size_t)length) != 0
        || fsync(descriptor) != 0
        || close(descriptor) != 0
    )
        return -1;
    return 0;
}

static int supported_profile(const char *profile)
{
    static const char *const values[] = {
        "existing-success",
        "missing-failure",
        "permission-denied",
        "long-path-truncation",
        "repeated-open",
        "concurrent-open",
        "rapid-thread-churn",
        "descendant-scope",
        "outside-scope",
        "loss-sentinel",
        "interrupted-inflight",
    };
    size_t index;

    for (index = 0U; index < sizeof(values) / sizeof(values[0]); ++index) {
        if (strcmp(profile, values[index]) == 0)
            return 1;
    }
    return 0;
}

static void usage(FILE *stream)
{
    fputs(
        "usage: filesystem-qualification-workload-v01 PROFILE ABSOLUTE_TARGET "
        "ABSOLUTE_CGROUP "
        "ATTEMPTS EXPECTED_ERRNO DROP_UID DROP_GID READY_FD ABSOLUTE_RESULT\n",
        stream
    );
}

int main(int argc, char **argv)
{
    struct counters counts;
    uint32_t attempts;
    uint32_t expected_errno;
    uint32_t drop_uid;
    uint32_t drop_gid;
    uint32_t ready_fd;
    uint32_t index;
    uint64_t started_ns;
    uint64_t finished_ns;
    int execution_status = 0;
    int result_descriptor;

    if (argc == 2 && strcmp(argv[1], "--help") == 0) {
        usage(stdout);
        return 0;
    }
    if (
        argc != 10 || !supported_profile(argv[1])
        || !canonical_absolute_path(argv[2])
        || !canonical_absolute_path(argv[3])
        || parse_u32(argv[4], &attempts, 0) != 0 || attempts > MAX_ATTEMPTS
        || parse_u32(argv[5], &expected_errno, 1) != 0 || expected_errno > 4095U
        || parse_u32(argv[6], &drop_uid, 1) != 0
        || parse_u32(argv[7], &drop_gid, 1) != 0
        || parse_u32(argv[8], &ready_fd, 0) != 0 || ready_fd <= STDERR_FILENO
        || !canonical_absolute_path(argv[9])
    ) {
        usage(stderr);
        return 64;
    }
    result_descriptor = open(
        argv[9], O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, 0600
    );
    if (result_descriptor < 0)
        return 74;
    if (move_to_cgroup(argv[3]) != 0)
        return 74;
    if (drop_gid != 0U && setresgid(drop_gid, drop_gid, drop_gid) != 0)
        return 77;
    if (drop_uid != 0U && setresuid(drop_uid, drop_uid, drop_uid) != 0)
        return 77;
    atomic_init(&counts.completed, 0U);
    atomic_init(&counts.succeeded, 0U);
    atomic_init(&counts.denied, 0U);
    atomic_init(&counts.failed, 0U);
    atomic_init(&counts.mismatched, 0U);
    started_ns = monotonic_ns();
    if (started_ns == 0U || write_all((int)ready_fd, "1", 1U) != 0)
        return 74;
    if (close((int)ready_fd) != 0)
        return 74;
    if (strcmp(argv[1], "concurrent-open") == 0)
        execution_status = run_concurrent(
            argv[2], attempts, (int)expected_errno, &counts
        );
    else if (strcmp(argv[1], "rapid-thread-churn") == 0)
        execution_status = run_churn(
            argv[2], attempts, (int)expected_errno, &counts
        );
    else {
        for (index = 0U; index < attempts; ++index)
            observe_open(argv[2], (int)expected_errno, &counts);
    }
    finished_ns = monotonic_ns();
    if (
        execution_status != 0 || finished_ns < started_ns
        || atomic_load(&counts.completed) != attempts
        || atomic_load(&counts.mismatched) != 0U
    )
        return 1;
    if (publish_result(
        result_descriptor, argv[1], attempts, &counts, started_ns, finished_ns
    ) != 0)
        return 74;
    return 0;
}
