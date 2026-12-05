#define _POSIX_C_SOURCE 200809L

#include "../collector_record_output_v01.h"
#ifdef AMBIT_DELIVERY_BATCH_V01
#include "../collector_delivery_batch_v01.h"
#endif

#if defined(AMBIT_FILESYSTEM_ASYNC_OUTPUT_V01)
#include "../collector_async_output_v01.h"
#endif

#include "filesystem_runtime_v01.h"

#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

/* Bounded userspace transport only: the native record ABI remains unchanged. */
#define AMBIT_FILESYSTEM_OUTPUT_BATCH_RECORDS_V01 64U

struct output_state {
    int descriptor;
    ambit_fs_u64 records_written;
    ambit_fs_u64 abi_records_rejected;
    ambit_fs_u64 write_failures;
#ifdef AMBIT_DELIVERY_BATCH_V01
    struct ambit_delivery_batch_v01 delivery;
    uint64_t async_short_writes;
    int async_storage_errno;
#else
    size_t buffered_bytes;
    unsigned char batch[AMBIT_FILESYSTEM_OUTPUT_BATCH_RECORDS_V01
        * sizeof(struct ambit_filesystem_open_record_v01)];
#endif
#if defined(AMBIT_FILESYSTEM_ASYNC_OUTPUT_V01)
    struct ambit_async_output_v01 *queue;
#endif
#if defined(AMBIT_FILESYSTEM_WRITE_TIMING_V01)
    ambit_fs_u64 write_calls;
    ambit_fs_u64 timed_calls;
    ambit_fs_u64 clock_errors;
    ambit_fs_u64 completed_bytes;
    ambit_fs_u64 write_wall_ns;
    ambit_fs_u64 write_cpu_ns;
    ambit_fs_u64 maximum_write_wall_ns;
    ambit_fs_u64 maximum_write_cpu_ns;
    ambit_fs_u64 slow_write_calls;
    ambit_fs_u64 wall_resolution_ns;
    ambit_fs_u64 cpu_resolution_ns;
    ambit_fs_u64 resolution_limited_calls;
    int resolution_available;
#endif
};

static volatile sig_atomic_t stopping = 0;

static void request_stop(int signal_number)
{
    (void)signal_number;
    stopping = 1;
}

static int canonical_absolute_path(const char *value)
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
            || (cursor - component == 2 && component[0] == '.' && component[1] == '.')
        )
            return 0;
        if (*cursor == '\0')
            return 1;
        component = cursor + 1;
    }
}

static int parse_u64(const char *text, ambit_fs_u64 *result)
{
    char *end = NULL;
    unsigned long long value;

    if (text == NULL || text[0] == '\0' || text[0] == '-')
        return -1;
    errno = 0;
    value = strtoull(text, &end, 10);
    if (errno != 0 || end == text || *end != '\0' || value == 0U)
        return -1;
    *result = (ambit_fs_u64)value;
    return 0;
}

static int parse_u32(const char *text, ambit_fs_u32 *result)
{
    ambit_fs_u64 value;

    if (parse_u64(text, &value) != 0 || value > UINT32_MAX)
        return -1;
    *result = (ambit_fs_u32)value;
    return 0;
}

static int parse_fd(const char *text, int *result)
{
    ambit_fs_u64 value;

    if (parse_u64(text, &value) != 0 || value > INT_MAX)
        return -1;
    *result = (int)value;
    return 0;
}

static int zero_tail(const ambit_fs_u8 *value, size_t length, size_t capacity)
{
    size_t index;

    for (index = length; index < capacity; ++index) {
        if (value[index] != 0U)
            return 0;
    }
    return 1;
}

static int valid_record(
    const struct ambit_filesystem_open_record_v01 *record,
    size_t size
)
{
    int input_consistent;
    int result_consistent;
    int object_consistent;
    int resolved_path_consistent;

    input_consistent = record->input_path_status > 0
        ? record->input_path_status
            == (record->input_path_truncated
                ? (ambit_fs_i32)AMBIT_FILESYSTEM_PATH_CAPACITY_V01
                : (ambit_fs_i32)record->input_path_length + 1)
        : record->input_path_length == 0U && record->input_path_truncated == 0U;
    result_consistent = record->result >= 0
        ? record->result_errno == 0
        : record->result >= -4095 && record->result_errno == -record->result;
    resolved_path_consistent = record->dpath_status > 0
        ? record->resolved_path_length > 0U
            && record->dpath_status
                == (ambit_fs_i32)record->resolved_path_length + 1
            && record->resolved_path_truncated == 0U
        : record->dpath_status >= -4095
            && record->resolved_path_length == 0U
            && record->resolved_path_truncated == 0U;
    object_consistent = record->object_enriched
        ? record->object_boot_ns >= record->entry_boot_ns
            && record->object_boot_ns <= record->exit_boot_ns
            && record->mount_namespace_inode != 0U && record->inode != 0U
            && record->mount_id != 0U && record->dpath_status != 0
            && resolved_path_consistent
        : record->object_boot_ns == 0U && record->mount_namespace_inode == 0U
            && record->inode == 0U && record->object_cpu == 0U
            && record->mount_id == 0U && record->device_major == 0U
            && record->device_minor == 0U && record->dpath_status == 0
            && record->resolved_path_length == 0U
            && record->resolved_path_truncated == 0U;
    return size == sizeof(*record)
        && record->abi_version == AMBIT_FILESYSTEM_ABI_VERSION_V01
        && record->record_type == AMBIT_FILESYSTEM_RECORD_OPEN_V01
        && record->record_size == sizeof(*record)
        && record->pid != 0U && record->tgid != 0U
        && record->entry_boot_ns <= record->exit_boot_ns
        && record->comm_length > 0U
        && record->comm_length <= AMBIT_FILESYSTEM_COMM_CAPACITY_V01
        && record->input_path_length < AMBIT_FILESYSTEM_PATH_CAPACITY_V01
        && record->resolved_path_length < AMBIT_FILESYSTEM_PATH_CAPACITY_V01
        && record->input_path_truncated <= 1U
        && record->resolved_path_truncated <= 1U
        && record->object_enriched <= 1U
        && input_consistent && result_consistent && object_consistent
        && record->reserved_tail[0] == 0U && record->reserved_tail[1] == 0U
        && zero_tail(record->comm, record->comm_length,
            AMBIT_FILESYSTEM_COMM_CAPACITY_V01)
        && zero_tail(record->input_path, record->input_path_length,
            AMBIT_FILESYSTEM_PATH_CAPACITY_V01)
        && zero_tail(record->resolved_path, record->resolved_path_length,
            AMBIT_FILESYSTEM_PATH_CAPACITY_V01);
}

static int write_all(int descriptor, const void *data, size_t size)
{
    const unsigned char *cursor = data;
    size_t remaining = size;

    while (remaining > 0U) {
        ssize_t written = write(descriptor, cursor, remaining);
        if (written < 0 && errno == EINTR)
            continue;
        if (written <= 0)
            return -1;
        cursor += (size_t)written;
        remaining -= (size_t)written;
    }
    return 0;
}

#if defined(AMBIT_FILESYSTEM_WRITE_TIMING_V01)
static ambit_fs_u64 clock_nanoseconds(const struct timespec *value)
{
    return (ambit_fs_u64)value->tv_sec * 1000000000U + (ambit_fs_u64)value->tv_nsec;
}

static void initialize_write_timing(struct output_state *output)
{
    struct timespec wall = {0, 0}, cpu = {0, 0};

    if (clock_getres(CLOCK_MONOTONIC, &wall) == 0
        && clock_getres(CLOCK_THREAD_CPUTIME_ID, &cpu) == 0) {
        output->wall_resolution_ns = clock_nanoseconds(&wall);
        output->cpu_resolution_ns = clock_nanoseconds(&cpu);
        output->resolution_available = 1;
    }
}

static ssize_t timed_record_write(struct output_state *output, const void *data, size_t size)
{
    struct timespec wall_before = {0, 0}, cpu_before = {0, 0};
    struct timespec cpu_after = {0, 0}, wall_after = {0, 0};
    int clocks_ok;
    int saved_errno;
    ssize_t result;
    ambit_fs_u64 wall, cpu;

    clocks_ok = clock_gettime(CLOCK_MONOTONIC, &wall_before) == 0
        && clock_gettime(CLOCK_THREAD_CPUTIME_ID, &cpu_before) == 0;
    result = write(output->descriptor, data, size);
    saved_errno = errno;
    if (clock_gettime(CLOCK_THREAD_CPUTIME_ID, &cpu_after) != 0
        || clock_gettime(CLOCK_MONOTONIC, &wall_after) != 0)
        clocks_ok = 0;
    output->write_calls++;
    if (result > 0)
        output->completed_bytes += (ambit_fs_u64)result;
    if (!clocks_ok || clock_nanoseconds(&wall_after) < clock_nanoseconds(&wall_before)
        || clock_nanoseconds(&cpu_after) < clock_nanoseconds(&cpu_before)) {
        output->clock_errors++;
    } else {
        wall = clock_nanoseconds(&wall_after) - clock_nanoseconds(&wall_before);
        cpu = clock_nanoseconds(&cpu_after) - clock_nanoseconds(&cpu_before);
        if (cpu > wall && cpu - wall > output->wall_resolution_ns + output->cpu_resolution_ns) {
            output->clock_errors++;
        } else {
            output->timed_calls++;
            output->write_wall_ns += wall;
            output->write_cpu_ns += cpu;
            if (cpu > wall)
                output->resolution_limited_calls++;
            if (wall > output->maximum_write_wall_ns) {
                output->maximum_write_wall_ns = wall;
                output->maximum_write_cpu_ns = cpu;
            }
            if (wall > 1000000U)
                output->slow_write_calls++;
        }
    }
    /* Timing must not alter EINTR/EPIPE/ENOSPC handling in the actual writer. */
    errno = saved_errno;
    return result;
}

static void report_write_timing(const struct output_state *output)
{
    /* Separate diagnostic output, emitted once after raw closure. No raw ABI or
     * terminal semantics change; clock reads can perturb the profiled schedule. */
    (void)dprintf(STDOUT_FILENO,
        "AMBIT_FILESYSTEM_WRITE_TIMING_V01 {"
        "\"schema_version\":\"ambit.filesystem-write-timing/v0.1\","
        "\"scope\":\"all-native-record-output-write-calls\","
        "\"timing_may_perturb_scheduling\":true,"
        "\"clock_resolution_available\":%s,"
        "\"wall_clock_resolution_nanoseconds\":%llu,\"cpu_clock_resolution_nanoseconds\":%llu,"
        "\"resolution_limited_calls\":%llu,"
        "\"write_calls\":%llu,\"timed_calls\":%llu,\"clock_errors\":%llu,"
        "\"completed_bytes\":%llu,\"wall_nanoseconds\":%llu,\"cpu_nanoseconds\":%llu,"
        "\"maximum_write_wall_nanoseconds\":%llu,\"cpu_nanoseconds_of_longest_write\":%llu,"
        "\"calls_over_one_millisecond\":%llu}\n",
        output->resolution_available ? "true" : "false",
        (unsigned long long)output->wall_resolution_ns,
        (unsigned long long)output->cpu_resolution_ns,
        (unsigned long long)output->resolution_limited_calls,
        (unsigned long long)output->write_calls,
        (unsigned long long)output->timed_calls,
        (unsigned long long)output->clock_errors,
        (unsigned long long)output->completed_bytes,
        (unsigned long long)output->write_wall_ns,
        (unsigned long long)output->write_cpu_ns,
        (unsigned long long)output->maximum_write_wall_ns,
        (unsigned long long)output->maximum_write_cpu_ns,
        (unsigned long long)output->slow_write_calls);
}
#endif

#if defined(AMBIT_FILESYSTEM_ASYNC_OUTPUT_V01)
static ssize_t asynchronous_record_write(void *opaque, const void *data, size_t size)
{
    struct output_state *output = opaque;
    ssize_t n;
#if defined(AMBIT_FILESYSTEM_WRITE_TIMING_V01)
    n = timed_record_write(output, data, size);
#else
    n = write(output->descriptor, data, size);
#endif
#ifdef AMBIT_DELIVERY_BATCH_V01
    if (n > 0 && (size_t)n < size)
        ++output->async_short_writes;
    if (n == 0 || (n < 0 && errno != EINTR && errno != EAGAIN && errno != EWOULDBLOCK))
        output->async_storage_errno = n < 0 ? errno : EIO;
#endif
    return n;
}

static void report_async_output(const struct ambit_async_output_v01 *queue)
{
    (void)dprintf(STDOUT_FILENO,
        "AMBIT_FILESYSTEM_ASYNC_OUTPUT_V01 {"
        "\"schema_version\":\"ambit.filesystem-async-output/v0.1\","
        "\"capacity_bytes\":%llu,\"accepted_bytes\":%llu,\"written_bytes\":%llu,"
        "\"maximum_queued_bytes\":%llu,\"overflow_failures\":%llu,"
        "\"write_failed\":%d,\"shutdown_timeouts\":%llu,"
        "\"poll_wait_calls\":%llu,\"poll_wait_nanoseconds\":%llu,\"poll_clock_errors\":%llu,"
        "\"shutdown_milliseconds\":%u,\"memory_bytes_are_durable\":false}\n",
        (unsigned long long)queue->capacity_bytes,
        (unsigned long long)queue->accepted_bytes, (unsigned long long)queue->bytes_written,
        (unsigned long long)queue->high_water_bytes, (unsigned long long)queue->overflow_failures,
        queue->write_failed, (unsigned long long)queue->shutdown_timeouts,
        (unsigned long long)queue->poll_wait_calls, (unsigned long long)queue->poll_wait_nanoseconds,
        (unsigned long long)queue->poll_clock_errors, queue->shutdown_ms);
}
#endif

#ifdef AMBIT_DELIVERY_BATCH_V01
static ssize_t delivery_sink(void *opaque, const void *data, size_t size)
{
    struct output_state *output = opaque;
#if defined(AMBIT_FILESYSTEM_ASYNC_OUTPUT_V01)
    if (output->queue != NULL) {
        if (ambit_async_append_v01(output->queue, data, size) != 0) {
            errno = output->queue->stop_requested ? EIO : ENOBUFS;
            return -1;
        }
        return (ssize_t)size;
    }
#endif
#if defined(AMBIT_FILESYSTEM_WRITE_TIMING_V01)
    return timed_record_write(output, data, size);
#else
    return write(output->descriptor, data, size);
#endif
}
static int flush_records(struct output_state *output)
{
    int rc = ambit_delivery_flush(&output->delivery, delivery_sink, output);
    output->records_written = output->delivery.written / sizeof(struct ambit_filesystem_open_record_v01);
    if (rc < 0 && !output->write_failures)
        ++output->write_failures;
    return rc;
}
#else
static int flush_records(struct output_state *output)
{
    size_t offset = 0U;

    /* Never retry an uncertain suffix after a previous transport failure. */
    if (output->write_failures != 0U)
        return -1;
#if defined(AMBIT_FILESYSTEM_ASYNC_OUTPUT_V01)
    if (output->queue != NULL) {
        if (output->buffered_bytes != 0U && ambit_async_append_v01(output->queue,
                output->batch, output->buffered_bytes) != 0) {
            output->write_failures++;
            return -1;
        }
        output->buffered_bytes = 0U;
        return 0;
    }
#endif
    while (offset < output->buffered_bytes) {
        ssize_t written =
#if defined(AMBIT_FILESYSTEM_WRITE_TIMING_V01)
            timed_record_write(output, output->batch + offset,
#else
            write(output->descriptor, output->batch + offset,
#endif
            output->buffered_bytes - offset);
        if (written < 0 && errno == EINTR)
            continue;
        if (written <= 0) {
            output->records_written += offset
                / sizeof(struct ambit_filesystem_open_record_v01);
            output->write_failures++;
            return -1;
        }
        offset += (size_t)written;
    }
    output->records_written += offset
        / sizeof(struct ambit_filesystem_open_record_v01);
    output->buffered_bytes = 0U;
    return 0;
}

#endif

static int receive_record(void *opaque, const void *data, size_t size)
{
    struct output_state *output = opaque;
    const struct ambit_filesystem_open_record_v01 *record = data;

    if (output->write_failures != 0U)
        return -1;
    /* Check size before reading ABI fields from a potentially short record. */
    if (size != sizeof(*record) || !valid_record(record, size)) {
        output->abi_records_rejected++;
        return -1;
    }
#ifdef AMBIT_DELIVERY_BATCH_V01
    return ambit_delivery_append(&output->delivery, record, size, delivery_sink, output);
#else
    memcpy(output->batch + output->buffered_bytes, record, size);
    output->buffered_bytes += size;
    return output->buffered_bytes == sizeof(output->batch)
        ? flush_records(output) : 0;
#endif
}

static int install_signals(void)
{
    struct sigaction action;

    memset(&action, 0, sizeof(action));
    action.sa_handler = request_stop;
    sigemptyset(&action.sa_mask);
    return sigaction(SIGTERM, &action, NULL) == 0
        && sigaction(SIGINT, &action, NULL) == 0 ? 0 : -1;
}

static int clean_result(
    enum ambit_filesystem_runtime_status_v01 runtime_status,
    const struct ambit_filesystem_runtime_result_v01 *runtime,
    const struct output_state *output
)
{
    const struct ambit_filesystem_kernel_counters_v01 *kernel = &runtime->kernel;

    return runtime_status == AMBIT_FILESYSTEM_RUNTIME_OK
        && kernel->unadmitted_exits <= kernel->syscall_exits_observed
        && kernel->syscall_entries_observed == kernel->kernel_operations_observed
        && kernel->syscall_entries_observed
            == kernel->syscall_exits_observed - kernel->unadmitted_exits
        && kernel->ring_events_submitted == kernel->kernel_operations_observed
        && kernel->ring_reservation_failures == 0U
        && kernel->pending_misses == 0U
        && kernel->pending_update_failures == 0U
        && runtime->userspace_events_received == kernel->ring_events_submitted
        && output->records_written == runtime->userspace_events_received
        && output->abi_records_rejected == 0U
        && output->write_failures == 0U;
}

static int write_terminal(
    const char *path,
    enum ambit_filesystem_runtime_status_v01 runtime_status,
    const struct ambit_filesystem_runtime_result_v01 *runtime,
    const struct output_state *output,
    int clean
)
{
    const struct ambit_filesystem_kernel_counters_v01 *kernel = &runtime->kernel;
    int descriptor = open(
        path, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, 0600
    );
    int status;

    if (descriptor < 0)
        return -1;
    status = dprintf(descriptor,
        "{\"abi_records_rejected\":%llu,\"disposition\":\"%s\","
        "\"events_written\":%llu,\"kernel_operations_observed\":%llu,"
        "\"objects_enriched\":%llu,\"pending_misses\":%llu,"
        "\"pending_update_failures\":%llu,\"ring_events_submitted\":%llu,"
        "\"ring_reservation_failures\":%llu,\"runtime_status\":%u,"
        "\"schema_version\":\"ambit.filesystem-collector-terminal/v0.2\","
        "\"operation_boundary\":\"entry-admitted-openat\","
        "\"syscall_entries_observed\":%llu,\"syscall_exits_observed\":%llu,"
        "\"unadmitted_exits\":%llu,"
        "\"userspace_events_received\":%llu,\"userspace_write_failures\":%llu}\n",
        (unsigned long long)output->abi_records_rejected,
        clean ? "clean" : "detected-incomplete",
        (unsigned long long)output->records_written,
        (unsigned long long)kernel->kernel_operations_observed,
        (unsigned long long)kernel->objects_enriched,
        (unsigned long long)kernel->pending_misses,
        (unsigned long long)kernel->pending_update_failures,
        (unsigned long long)kernel->ring_events_submitted,
        (unsigned long long)kernel->ring_reservation_failures,
        (unsigned int)runtime_status,
        (unsigned long long)kernel->syscall_entries_observed,
        (unsigned long long)kernel->syscall_exits_observed,
        (unsigned long long)kernel->unadmitted_exits,
        (unsigned long long)runtime->userspace_events_received,
        (unsigned long long)output->write_failures
    );
    if (status < 0 || fsync(descriptor) != 0 || close(descriptor) != 0)
        return -1;
    return 0;
}

static void usage(FILE *stream)
{
    fprintf(stream,
        "usage: ambit-filesystem-collector-v01 BPF_OBJECT TARGET_CGROUP_PATH "
        "TARGET_CGROUP_ID exact|target-and-descendants RING_BYTES DRAIN_US "
        "RAW_OUTPUT TERMINAL_OUTPUT READY_FD [--record-output-fd FD]\n"
    );
}

int main(int argc, char **argv)
{
    struct ambit_filesystem_runtime_config_v01 config;
    struct ambit_filesystem_runtime_v01 runtime;
    struct ambit_filesystem_runtime_result_v01 result;
    struct output_state output;
#if defined(AMBIT_FILESYSTEM_ASYNC_OUTPUT_V01)
    struct ambit_async_output_v01 queue;
#endif
    ambit_fs_u64 target_id;
    ambit_fs_u32 ring_bytes;
    ambit_fs_u32 drain_us;
    int ready_fd;
    int poll_ms;
    int clean;
    int record_output_fd;
    enum ambit_filesystem_runtime_status_v01 runtime_status;

    if (ambit_record_output_option_v01(&argc, argv, &record_output_fd) != 0)
        return 64;
    if (argc == 2 && strcmp(argv[1], "--help") == 0) {
        usage(stdout);
        return 0;
    }
    if (
        argc != 10 || !canonical_absolute_path(argv[1])
        || !canonical_absolute_path(argv[2])
        || parse_u64(argv[3], &target_id) != 0
        || parse_u32(argv[5], &ring_bytes) != 0
        || parse_u32(argv[6], &drain_us) != 0
        || !canonical_absolute_path(argv[7])
        || !canonical_absolute_path(argv[8])
        || parse_fd(argv[9], &ready_fd) != 0 || ready_fd <= STDERR_FILENO
        || drain_us > 1000000U || strcmp(argv[7], argv[8]) == 0
        || (strcmp(argv[4], "exact") != 0
            && strcmp(argv[4], "target-and-descendants") != 0)
    ) {
        usage(stderr);
        return 64;
    }
    memset(&output, 0, sizeof(output));
#if defined(AMBIT_FILESYSTEM_WRITE_TIMING_V01)
    initialize_write_timing(&output);
#endif
    output.descriptor = record_output_fd != 0
        ? ambit_record_output_pipe_v01(record_output_fd, ready_fd) : open(
        argv[7], O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, 0600
    );
    if (output.descriptor < 0 || install_signals() != 0)
        return 74;
#if defined(AMBIT_FILESYSTEM_ASYNC_OUTPUT_V01)
    if (record_output_fd != 0) {
        /* Keep the same writer budget for both large-ring operating points. */
        size_t queue_bytes = (ring_bytes == (64U << 20) || ring_bytes == (128U << 20))
            ? (64U << 20) : (16U << 20);
        if (ambit_async_start_v01(&queue, output.descriptor,
#ifdef AMBIT_DELIVERY_BATCH_V01
                sizeof(output.delivery.data),
#else
                sizeof(output.batch),
#endif
                queue_bytes, 5000U, asynchronous_record_write, &output) != 0) {
            (void)close(output.descriptor);
            return 74;
        }
        output.queue = &queue;
        if (ring_bytes == (128U << 20))
            queue.stop_requested = &stopping;
    }
#endif
    memset(&config, 0, sizeof(config));
    config.object_path = argv[1];
    config.target_cgroup_path = argv[2];
    config.target_cgroup_id = target_id;
    config.scope_match = strcmp(argv[4], "exact") == 0
        ? AMBIT_FILESYSTEM_SCOPE_EXACT_V01
        : AMBIT_FILESYSTEM_SCOPE_TARGET_AND_DESCENDANTS_V01;
    config.ring_buffer_capacity_bytes = ring_bytes;
    config.record = receive_record;
    config.record_context = &output;
    runtime_status = ambit_filesystem_runtime_start_v01(&config, &runtime);
    if (runtime_status == AMBIT_FILESYSTEM_RUNTIME_OK) {
        if (write_all(ready_fd, "1", 1U) != 0)
            runtime_status = AMBIT_FILESYSTEM_RUNTIME_CALLBACK;
        close(ready_fd);
    } else {
        close(ready_fd);
    }
    poll_ms = (int)((drain_us + 999U) / 1000U);
    while (runtime_status == AMBIT_FILESYSTEM_RUNTIME_OK && !stopping) {
#ifdef AMBIT_DELIVERY_BATCH_V01
        runtime_status = ambit_filesystem_runtime_poll_v01(&runtime, ambit_delivery_wait(&output.delivery, poll_ms));
        if (ambit_delivery_tick(&output.delivery, delivery_sink, &output) < 0)
            runtime_status = AMBIT_FILESYSTEM_RUNTIME_CALLBACK;
#else
        runtime_status = ambit_filesystem_runtime_poll_v01(&runtime, poll_ms);
        /* Flush a partial batch after each poll; no extra batching timer. */
        if (flush_records(&output) != 0
            && runtime_status == AMBIT_FILESYSTEM_RUNTIME_OK)
            runtime_status = AMBIT_FILESYSTEM_RUNTIME_CALLBACK;
#endif
    }
    memset(&result, 0, sizeof(result));
    if (runtime.active) {
        enum ambit_filesystem_runtime_status_v01 stop_status =
            ambit_filesystem_runtime_stop_v01(&runtime, &result);
        if (runtime_status == AMBIT_FILESYSTEM_RUNTIME_OK)
            runtime_status = stop_status;
    }
    /* Stop can deliver final admitted events while detaching/draining. */
    if (flush_records(&output) != 0
        && runtime_status == AMBIT_FILESYSTEM_RUNTIME_OK)
        runtime_status = AMBIT_FILESYSTEM_RUNTIME_CALLBACK;
#if defined(AMBIT_FILESYSTEM_ASYNC_OUTPUT_V01)
    if (output.queue != NULL) {
        if (ambit_async_finish_v01(output.queue) != 0)
            return 74; /* Never free or publish complete state around a live writer. */
        output.records_written = queue.bytes_written
            / sizeof(struct ambit_filesystem_open_record_v01);
        if ((queue.write_failed || queue.overflow_failures != 0U)
            && output.write_failures == 0U)
            output.write_failures++;
        if (output.write_failures != 0U && runtime_status == AMBIT_FILESYSTEM_RUNTIME_OK)
            runtime_status = AMBIT_FILESYSTEM_RUNTIME_CALLBACK;
    }
#endif
    if (ambit_record_output_sync_v01(output.descriptor, record_output_fd != 0) != 0
        || close(output.descriptor) != 0)
        output.write_failures++;
#ifdef AMBIT_DELIVERY_BATCH_V01
#if defined(AMBIT_FILESYSTEM_ASYNC_OUTPUT_V01)
    if (output.queue != NULL) {
        output.delivery.written = queue.bytes_written;
        if (queue.write_failed)
            output.delivery.error = output.async_storage_errno ? output.async_storage_errno : EIO;
    }
#endif
    output.delivery.short_writes += output.async_short_writes;
    ambit_delivery_report(&output.delivery);
#endif
    clean = clean_result(runtime_status, &result, &output);
    if (write_terminal(argv[8], runtime_status, &result, &output, clean) != 0)
        return 74;
#if defined(AMBIT_FILESYSTEM_WRITE_TIMING_V01)
    report_write_timing(&output);
#endif
#if defined(AMBIT_FILESYSTEM_ASYNC_OUTPUT_V01)
    if (output.queue != NULL) {
        report_async_output(output.queue);
        if (queue.stop_requested)
            (void)dprintf(STDERR_FILENO, "ambit-filesystem-backpressure waits=%llu\n",
                (unsigned long long)queue.pressure_waits);
        ambit_async_destroy_v01(output.queue);
    }
#endif
    return clean ? 0 : 1;
}
