/* Replace only the kernel input with a fixed native stream. Exercise the
 * production record callback, batching, asynchronous pipe and close path. */
#define _POSIX_C_SOURCE 200809L
#ifdef __APPLE__
#define _DARWIN_C_SOURCE 1
#endif
#define main collector_main
#include "filesystem/filesystem_collector_v01.c"
#undef main

static unsigned int simulated_ring_failures;

enum ambit_filesystem_runtime_status_v01 ambit_filesystem_runtime_start_v01(
    const struct ambit_filesystem_runtime_config_v01 *config, struct ambit_filesystem_runtime_v01 *state)
{
    memset(state, 0, sizeof(*state));
    state->record = config->record;
    state->record_context = config->record_context;
    state->active = 1;
    return AMBIT_FILESYSTEM_RUNTIME_OK;
}

enum ambit_filesystem_runtime_status_v01 ambit_filesystem_runtime_poll_v01(
    struct ambit_filesystem_runtime_v01 *state, int timeout)
{
    struct ambit_filesystem_open_record_v01 record;
    size_t n = fread(&record, 1, sizeof(record), stdin);
    (void)timeout;
    if (n == 0 && feof(stdin)) {
        stopping = 1;
        return AMBIT_FILESYSTEM_RUNTIME_OK;
    }
    if (n != sizeof(record) || state->record(state->record_context, &record, n) != 0)
        return AMBIT_FILESYSTEM_RUNTIME_CALLBACK;
    ++state->userspace_events_received;
    return AMBIT_FILESYSTEM_RUNTIME_OK;
}

enum ambit_filesystem_runtime_status_v01 ambit_filesystem_runtime_stop_v01(
    struct ambit_filesystem_runtime_v01 *state, struct ambit_filesystem_runtime_result_v01 *result)
{
    uint64_t count = state->userspace_events_received;
    result->userspace_events_received = count;
    result->kernel.ring_events_submitted = count;
    result->kernel.ring_reservation_failures = simulated_ring_failures;
    result->kernel.kernel_operations_observed = count + simulated_ring_failures;
    result->kernel.syscall_entries_observed = count + simulated_ring_failures;
    result->kernel.syscall_exits_observed = count + simulated_ring_failures;
    return AMBIT_FILESYSTEM_RUNTIME_OK;
}

int main(int argc, char **argv)
{
    char output_fd[24], ready_fd[24];
    int ready[2], output = dup(STDOUT_FILENO);
    if (argc != 3 || output < 0 || pipe(ready) != 0 || dup2(STDERR_FILENO, STDOUT_FILENO) < 0)
        return 2;
    simulated_ring_failures = strcmp(argv[2], "ring-loss") == 0;
    snprintf(ready_fd, sizeof(ready_fd), "%d", ready[1]);
    snprintf(output_fd, sizeof(output_fd), "%d", output);
    char *args[] = {"replay", "/fixture/bpf", "/fixture/cgroup", "1", "exact", "134217728",
                    "1000", "/fixture/raw", argv[1], ready_fd, "--record-output-fd", output_fd, NULL};
    return collector_main(12, args);
}
