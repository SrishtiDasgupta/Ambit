#define _POSIX_C_SOURCE 200809L

#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#ifndef AMBIT_STRESS_TRUE_PATH
#define AMBIT_STRESS_TRUE_PATH "/bin/true"
#endif

#define AMBIT_STRESS_MAX_LIVE_CHILDREN 4096U
#define AMBIT_STRESS_MAX_EXPECTED_EVENTS 10000000ULL
#define AMBIT_STRESS_CGROUP_PATH_CAPACITY 4096U

#define OPTION_CGROUP (1U << 0)
#define OPTION_PROFILE (1U << 1)
#define OPTION_OPERATIONS (1U << 2)
#define OPTION_BURST_SIZE (1U << 3)
#define OPTION_WORKERS (1U << 4)
#define OPTION_EXECS_PER_WORKER (1U << 5)

enum stress_profile_v01 {
    STRESS_PROFILE_NONE = 0,
    STRESS_PROFILE_SEQUENTIAL = 1,
    STRESS_PROFILE_BURST = 2,
    STRESS_PROFILE_EXEC_HEAVY = 3
};

struct stress_options_v01 {
    const char *cgroup_path;
    enum stress_profile_v01 profile;
    uint64_t operations;
    uint64_t burst_size;
    uint64_t workers;
    uint64_t execs_per_worker;
    uint64_t expected_forks;
    uint64_t expected_execs;
    uint64_t expected_exits;
    uint64_t expected_total;
};


static void usage(FILE *stream, const char *program)
{
    fprintf(
        stream,
        "usage: %s --cgroup ABSOLUTE_PATH --profile sequential|burst|exec-heavy "
        "[--operations COUNT] [--burst-size COUNT] [--workers COUNT] "
        "[--execs-per-worker COUNT]\n",
        program
    );
}


static int canonical_absolute_nonroot_path(const char *value)
{
    const char *component;
    const char *cursor;

    if (value == NULL || value[0] != '/' || value[1] == '\0')
        return 0;
    component = value + 1;
    for (cursor = component; ; ++cursor) {
        if (*cursor != '/' && *cursor != '\0')
            continue;
        if (
            cursor == component
            || (cursor - component == 1 && component[0] == '.')
            || (
                cursor - component == 2
                && component[0] == '.' && component[1] == '.'
            )
        )
            return 0;
        if (*cursor == '\0')
            return 1;
        component = cursor + 1;
    }
}


static int positive_u64(const char *value, uint64_t *result)
{
    char *end = NULL;
    unsigned long long parsed;

    if (
        value == NULL || value[0] == '\0'
        || value[0] == '+' || value[0] == '-'
    )
        return -1;
    errno = 0;
    parsed = strtoull(value, &end, 10);
    if (
        errno != 0 || end == value || *end != '\0'
        || parsed == 0ULL
    )
        return -1;
    *result = (uint64_t)parsed;
    return 0;
}


static int claim(unsigned int *seen, unsigned int option)
{
    if ((*seen & option) != 0U)
        return -1;
    *seen |= option;
    return 0;
}


static int set_profile(
    const char *value,
    enum stress_profile_v01 *profile
)
{
    if (strcmp(value, "sequential") == 0)
        *profile = STRESS_PROFILE_SEQUENTIAL;
    else if (strcmp(value, "burst") == 0)
        *profile = STRESS_PROFILE_BURST;
    else if (strcmp(value, "exec-heavy") == 0)
        *profile = STRESS_PROFILE_EXEC_HEAVY;
    else
        return -1;
    return 0;
}


static int calculate_expected(struct stress_options_v01 *options)
{
    uint64_t total;

    if (
        options->profile == STRESS_PROFILE_SEQUENTIAL
        || options->profile == STRESS_PROFILE_BURST
    ) {
        if (
            options->operations
                > (AMBIT_STRESS_MAX_EXPECTED_EVENTS - 1ULL) / 3ULL
        )
            return -1;
        options->expected_forks = options->operations;
        options->expected_execs = options->operations;
        options->expected_exits = options->operations + 1ULL;
        total = options->operations * 3ULL + 1ULL;
    } else {
        if (
            options->execs_per_worker
                > (AMBIT_STRESS_MAX_EXPECTED_EVENTS - 1ULL)
                    / options->workers
            || options->execs_per_worker + 2ULL
                > (AMBIT_STRESS_MAX_EXPECTED_EVENTS - 1ULL)
                    / options->workers
        )
            return -1;
        options->expected_forks = options->workers;
        options->expected_execs =
            options->workers * options->execs_per_worker;
        options->expected_exits = options->workers + 1ULL;
        total = options->workers * (options->execs_per_worker + 2ULL) + 1ULL;
    }
    if (total > AMBIT_STRESS_MAX_EXPECTED_EVENTS)
        return -1;
    options->expected_total = total;
    return 0;
}


static int parse_options(
    int argc,
    char **argv,
    struct stress_options_v01 *options
)
{
    unsigned int seen = 0U;
    int index;

    memset(options, 0, sizeof(*options));
    if (argc < 2 || (argc - 1) % 2 != 0)
        return -1;
    for (index = 1; index < argc; index += 2) {
        const char *option = argv[index];
        const char *value = argv[index + 1];

        if (strcmp(option, "--cgroup") == 0) {
            if (claim(&seen, OPTION_CGROUP) != 0)
                return -1;
            options->cgroup_path = value;
        } else if (strcmp(option, "--profile") == 0) {
            if (
                claim(&seen, OPTION_PROFILE) != 0
                || set_profile(value, &options->profile) != 0
            )
                return -1;
        } else if (strcmp(option, "--operations") == 0) {
            if (
                claim(&seen, OPTION_OPERATIONS) != 0
                || positive_u64(value, &options->operations) != 0
            )
                return -1;
        } else if (strcmp(option, "--burst-size") == 0) {
            if (
                claim(&seen, OPTION_BURST_SIZE) != 0
                || positive_u64(value, &options->burst_size) != 0
            )
                return -1;
        } else if (strcmp(option, "--workers") == 0) {
            if (
                claim(&seen, OPTION_WORKERS) != 0
                || positive_u64(value, &options->workers) != 0
            )
                return -1;
        } else if (strcmp(option, "--execs-per-worker") == 0) {
            if (
                claim(&seen, OPTION_EXECS_PER_WORKER) != 0
                || positive_u64(value, &options->execs_per_worker) != 0
            )
                return -1;
        } else {
            return -1;
        }
    }
    if (
        (seen & (OPTION_CGROUP | OPTION_PROFILE))
            != (OPTION_CGROUP | OPTION_PROFILE)
        || !canonical_absolute_nonroot_path(options->cgroup_path)
    )
        return -1;
    if (options->profile == STRESS_PROFILE_SEQUENTIAL) {
        if (seen != (OPTION_CGROUP | OPTION_PROFILE | OPTION_OPERATIONS))
            return -1;
    } else if (options->profile == STRESS_PROFILE_BURST) {
        if (
            seen != (
                OPTION_CGROUP | OPTION_PROFILE
                | OPTION_OPERATIONS | OPTION_BURST_SIZE
            )
            || options->burst_size > AMBIT_STRESS_MAX_LIVE_CHILDREN
            || options->burst_size > options->operations
        )
            return -1;
    } else if (options->profile == STRESS_PROFILE_EXEC_HEAVY) {
        if (
            seen != (
                OPTION_CGROUP | OPTION_PROFILE
                | OPTION_WORKERS | OPTION_EXECS_PER_WORKER
            )
            || options->workers > AMBIT_STRESS_MAX_LIVE_CHILDREN
        )
            return -1;
    } else {
        return -1;
    }
    return calculate_expected(options);
}


static int move_to_cgroup(const char *cgroup_path)
{
    char path[AMBIT_STRESS_CGROUP_PATH_CAPACITY];
    char pid_text[32];
    int path_length;
    int pid_length;
    int descriptor;
    ssize_t written;

    path_length = snprintf(path, sizeof(path), "%s/cgroup.procs", cgroup_path);
    pid_length = snprintf(pid_text, sizeof(pid_text), "%ld", (long)getpid());
    if (
        path_length < 0 || (size_t)path_length >= sizeof(path)
        || pid_length < 0 || (size_t)pid_length >= sizeof(pid_text)
    )
        return -1;
    descriptor = open(path, O_WRONLY | O_CLOEXEC);
    if (descriptor < 0)
        return -1;
    do {
        written = write(descriptor, pid_text, (size_t)pid_length);
    } while (written < 0 && errno == EINTR);
    if (close(descriptor) != 0)
        return -1;
    return written == pid_length ? 0 : -1;
}


static int monotonic_ns(uint64_t *result)
{
    struct timespec sample;

    if (
        clock_gettime(CLOCK_MONOTONIC, &sample) != 0
        || sample.tv_sec < 0 || sample.tv_nsec < 0
        || sample.tv_nsec >= 1000000000L
        || (uint64_t)sample.tv_sec
            > (UINT64_MAX - (uint64_t)sample.tv_nsec) / 1000000000ULL
    )
        return -1;
    *result = (uint64_t)sample.tv_sec * 1000000000ULL
        + (uint64_t)sample.tv_nsec;
    return 0;
}


static int wait_success(pid_t child)
{
    int status;
    pid_t waited;

    do {
        waited = waitpid(child, &status, 0);
    } while (waited < 0 && errno == EINTR);
    return waited == child && WIFEXITED(status) && WEXITSTATUS(status) == 0
        ? 0 : -1;
}


static pid_t spawn_true(void)
{
    pid_t child = fork();

    if (child == 0) {
        execl(AMBIT_STRESS_TRUE_PATH, "true", (char *)NULL);
        perror("ambit-process-stress: exec true");
        _exit(127);
    }
    return child;
}


static int run_sequential(uint64_t operations, uint64_t *completed)
{
    uint64_t index;

    *completed = 0U;
    for (index = 0U; index < operations; ++index) {
        pid_t child = spawn_true();

        if (child < 0 || wait_success(child) != 0)
            return -1;
        (*completed)++;
    }
    return 0;
}


static int run_burst(
    uint64_t operations,
    uint64_t burst_size,
    uint64_t *completed
)
{
    pid_t *children = calloc((size_t)burst_size, sizeof(*children));
    uint64_t launched_total = 0U;
    int result = 0;

    *completed = 0U;
    if (children == NULL)
        return -1;
    while (launched_total < operations && result == 0) {
        uint64_t in_group = operations - launched_total;
        uint64_t launched = 0U;
        uint64_t index;

        if (in_group > burst_size)
            in_group = burst_size;
        for (index = 0U; index < in_group; ++index) {
            pid_t child = spawn_true();

            if (child < 0) {
                result = -1;
                break;
            }
            children[launched++] = child;
        }
        for (index = 0U; index < launched; ++index) {
            if (wait_success(children[index]) == 0)
                (*completed)++;
            else
                result = -1;
        }
        launched_total += launched;
        if (launched != in_group)
            result = -1;
    }
    free(children);
    return result;
}


static int internal_exec_worker(const char *self, const char *remaining_text)
{
    uint64_t remaining;
    char next[32];

    if (positive_u64(remaining_text, &remaining) != 0)
        return 2;
    if (remaining == 1U)
        return 0;
    if (snprintf(next, sizeof(next), "%" PRIu64, remaining - 1U) < 0)
        return 3;
    execl(self, self, "--internal-exec-worker", next, (char *)NULL);
    perror("ambit-process-stress: self exec");
    return 3;
}


static pid_t spawn_exec_worker(
    const char *self,
    uint64_t execs_per_worker
)
{
    pid_t child = fork();

    if (child == 0) {
        char remaining[32];

        if (
            snprintf(
                remaining, sizeof(remaining), "%" PRIu64, execs_per_worker
            ) < 0
        )
            _exit(126);
        execl(
            self, self, "--internal-exec-worker", remaining, (char *)NULL
        );
        perror("ambit-process-stress: initial self exec");
        _exit(127);
    }
    return child;
}


static int run_exec_heavy(
    const char *self,
    uint64_t workers,
    uint64_t execs_per_worker,
    uint64_t *completed
)
{
    pid_t *children = calloc((size_t)workers, sizeof(*children));
    uint64_t launched = 0U;
    uint64_t index;
    int result = 0;

    *completed = 0U;
    if (children == NULL)
        return -1;
    for (index = 0U; index < workers; ++index) {
        pid_t child = spawn_exec_worker(self, execs_per_worker);

        if (child < 0) {
            result = -1;
            break;
        }
        children[launched++] = child;
    }
    for (index = 0U; index < launched; ++index) {
        if (wait_success(children[index]) == 0)
            (*completed)++;
        else
            result = -1;
    }
    if (launched != workers)
        result = -1;
    free(children);
    return result;
}


static const char *profile_name(enum stress_profile_v01 profile)
{
    if (profile == STRESS_PROFILE_SEQUENTIAL)
        return "sequential";
    if (profile == STRESS_PROFILE_BURST)
        return "burst";
    return "exec-heavy";
}


static int emit_summary(
    const struct stress_options_v01 *options,
    uint64_t completed,
    uint64_t started_ns,
    uint64_t finished_ns,
    int successful
)
{
    int output_result;

    output_result = printf("{\"burst_size\":");
    if (options->profile == STRESS_PROFILE_BURST)
        output_result |= printf("%" PRIu64, options->burst_size);
    else
        output_result |= printf("null");
    output_result |= printf(",\"completed_operations\":");
    if (options->profile == STRESS_PROFILE_EXEC_HEAVY)
        output_result |= printf("null");
    else
        output_result |= printf("%" PRIu64, completed);
    output_result |= printf(",\"completed_workers\":");
    if (options->profile == STRESS_PROFILE_EXEC_HEAVY)
        output_result |= printf("%" PRIu64, completed);
    else
        output_result |= printf("null");
    output_result |= printf(
        ",\"coordinator_pid\":%ld,\"execs_per_worker\":",
        (long)getpid()
    );
    if (options->profile == STRESS_PROFILE_EXEC_HEAVY)
        output_result |= printf("%" PRIu64, options->execs_per_worker);
    else
        output_result |= printf("null");
    output_result |= printf(
        ",\"expected_exec_events\":%" PRIu64
        ",\"expected_exit_events\":%" PRIu64
        ",\"expected_fork_events\":%" PRIu64
        ",\"expected_total_events\":%" PRIu64
        ",\"finished_monotonic_ns\":%" PRIu64
        ",\"operation_count\":",
        options->expected_execs,
        options->expected_exits,
        options->expected_forks,
        options->expected_total,
        finished_ns
    );
    if (options->profile == STRESS_PROFILE_EXEC_HEAVY)
        output_result |= printf("null");
    else
        output_result |= printf("%" PRIu64, options->operations);
    output_result |= printf(
        ",\"profile\":\"%s\""
        ",\"schema_version\":\"ambit.process-stress-workload/v0.1\""
        ",\"started_monotonic_ns\":%" PRIu64
        ",\"status\":\"%s\",\"worker_count\":",
        profile_name(options->profile),
        started_ns,
        successful ? "completed" : "failed"
    );
    if (options->profile == STRESS_PROFILE_EXEC_HEAVY)
        output_result |= printf("%" PRIu64, options->workers);
    else
        output_result |= printf("null");
    output_result |= printf("}\n");
    return output_result < 0 || fflush(stdout) != 0 ? -1 : 0;
}


int main(int argc, char **argv)
{
    struct stress_options_v01 options;
    uint64_t started_ns;
    uint64_t finished_ns;
    uint64_t completed = 0U;
    int result;

    if (
        argc == 3
        && strcmp(argv[1], "--internal-exec-worker") == 0
    )
        return internal_exec_worker(argv[0], argv[2]);
    if (argc == 2 && strcmp(argv[1], "--help") == 0) {
        usage(stdout, argv[0]);
        return 0;
    }
    if (parse_options(argc, argv, &options) != 0) {
        usage(stderr, argv[0]);
        return 2;
    }
    if (
        move_to_cgroup(options.cgroup_path) != 0
        || monotonic_ns(&started_ns) != 0
    ) {
        perror("ambit-process-stress: initialization");
        return 3;
    }
    if (options.profile == STRESS_PROFILE_SEQUENTIAL)
        result = run_sequential(options.operations, &completed);
    else if (options.profile == STRESS_PROFILE_BURST)
        result = run_burst(
            options.operations, options.burst_size, &completed
        );
    else
        result = run_exec_heavy(
            argv[0], options.workers, options.execs_per_worker, &completed
        );
    if (monotonic_ns(&finished_ns) != 0) {
        perror("ambit-process-stress: completion clock");
        return 3;
    }
    if (result != 0)
        fprintf(stderr, "ambit-process-stress: workload failed\n");
    if (
        emit_summary(
            &options,
            completed,
            started_ns,
            finished_ns,
            result == 0
        ) != 0
    ) {
        fprintf(stderr, "ambit-process-stress: summary write failed\n");
        return 3;
    }
    return result == 0 ? 0 : 3;
}
