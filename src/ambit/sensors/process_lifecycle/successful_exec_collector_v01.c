#define _GNU_SOURCE

#include "../collector_record_output_v01.h"
#ifdef AMBIT_DELIVERY_BATCH_V01
#include "../collector_delivery_batch_v01.h"
#endif


#include "bpf_load_v01.h"
#include "json_writer_v01.h"
#include "successful_exec_abi_v01.h"

#include <bpf/bpf.h>
#include <bpf/libbpf.h>

#include <errno.h>
#include <fcntl.h>
#include <linux/fs.h>
#include <linux/magic.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/statfs.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

#define AMBIT_SUCCESS_CGROUP_HANDLE_BYTES 8U
#define AMBIT_SUCCESS_HOST_CAPACITY 256U
#define AMBIT_SUCCESS_LINE_CAPACITY 4096U
#ifdef AMBIT_SUCCESSFUL_EXEC_E1
#define AMBIT_SUCCESS_SCHEMA "ambit.trusted-successful-exec/v0.3"
#else
#define AMBIT_SUCCESS_SCHEMA "ambit.trusted-successful-exec/v0.2"
#endif

enum collector_exit {
    COLLECTOR_EXIT_CLEAN = 0,
    COLLECTOR_EXIT_USAGE = 2,
    COLLECTOR_EXIT_STARTUP = 3,
    COLLECTOR_EXIT_FAILED_TRACE = 4,
    COLLECTOR_EXIT_ABORTED_TRACE = 5
};

struct options {
    const char *bpf_object;
    const char *run_id;
    const char *source_host;
    const char *boot_id;
    const char *producer_instance_id;
    const char *target_cgroup;
    ambit_success_u32 scope_match;
    ambit_success_u32 ring_capacity_bytes;
    ambit_success_u32 poll_milliseconds;
    int ready_fd;
    int record_output_fd;
    const char *output_directory;
    const char *partial_name;
    const char *final_name;
};

struct collector {
#ifdef AMBIT_DELIVERY_BATCH_V01
    struct ambit_delivery_batch_v01 delivery;
#endif

    const struct options *options;
    struct ambit_process_bpf_load_v01 load;
    struct bpf_link *link;
    struct ring_buffer *ring;
    int target_cgroup_fd;
    int directory_fd;
    int stream_fd;
    int config_map_fd;
    int counters_map_fd;
    ambit_success_u64 target_cgroup_id;
    ambit_success_u64 next_sequence;
    ambit_success_u64 userspace_events_received;
    ambit_success_u64 observations_written;
    ambit_success_u64 argv_read_failures;
    ambit_success_u64 argv_truncations;
    ambit_success_u64 abi_records_rejected;
    ambit_success_u64 userspace_write_failures;
    ambit_success_u64 runtime_failures;
#ifdef AMBIT_SUCCESSFUL_EXEC_E1
    struct bpf_link *stdout_links[3];
    ambit_success_u64 stdout_written;
    ambit_success_u64 initial_offset_min;
    ambit_success_u64 initial_offset_max;
    ambit_success_u64 initial_boot_high;
#endif
    int callback_failed;
};

static volatile sig_atomic_t stop_requested;


static void usage(FILE *stream, const char *program)
{
    fprintf(
        stream,
        "usage: %s --bpf-object ABSOLUTE_PATH --run-id TOKEN "
        "--source-host TOKEN --boot-id UUID --producer-instance-id TOKEN "
        "--target-cgroup ABSOLUTE_PATH --scope exact|descendants "
        "--ring-capacity-bytes BYTES --poll-ms MILLISECONDS --ready-fd FD "
        "--output-directory ABSOLUTE_PATH --partial-name NAME "
        "--final-name NAME [--record-output-fd FD]\n",
        program
    );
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


static int safe_text(const char *value, int path)
{
    const unsigned char *cursor = (const unsigned char *)value;

    if (value == NULL || value[0] == '\0' || strlen(value) > 1024U)
        return 0;
    while (*cursor != '\0') {
        if (
            (*cursor >= 'a' && *cursor <= 'z')
            || (*cursor >= 'A' && *cursor <= 'Z')
            || (*cursor >= '0' && *cursor <= '9')
            || *cursor == '.' || *cursor == '_' || *cursor == '-'
            || *cursor == ':' || (path && *cursor == '/')
        ) {
            ++cursor;
            continue;
        }
        return 0;
    }
    return 1;
}


static int safe_name(const char *value)
{
    return safe_text(value, 0)
        && strcmp(value, ".") != 0
        && strcmp(value, "..") != 0;
}


static int canonical_uuid(const char *value)
{
    size_t index;

    if (value == NULL || strlen(value) != 36U)
        return 0;
    for (index = 0U; index < 36U; ++index) {
        if (index == 8U || index == 13U || index == 18U || index == 23U) {
            if (value[index] != '-')
                return 0;
        } else if (!(
            (value[index] >= '0' && value[index] <= '9')
            || (value[index] >= 'a' && value[index] <= 'f')
        )) {
            return 0;
        }
    }
    return 1;
}


static int parse_u32(
    const char *value,
    ambit_success_u32 minimum,
    ambit_success_u32 maximum,
    ambit_success_u32 *result
)
{
    char *end = NULL;
    unsigned long parsed;

    if (
        value == NULL || value[0] == '\0'
        || value[0] == '+' || value[0] == '-'
    )
        return -1;
    errno = 0;
    parsed = strtoul(value, &end, 10);
    if (
        errno != 0 || end == value || *end != '\0'
        || parsed < minimum || parsed > maximum
    )
        return -1;
    *result = (ambit_success_u32)parsed;
    return 0;
}


static int parse_ready_fd(const char *value, int *result)
{
    ambit_success_u32 parsed = 0U;

    if (parse_u32(value, 3U, INT32_MAX, &parsed) != 0)
        return -1;
    *result = (int)parsed;
    return 0;
}


static int parse_options(int argc, char **argv, struct options *result)
{
    unsigned int seen = 0U;
    int index;

    enum {
        OPT_BPF = 1U << 0,
        OPT_RUN = 1U << 1,
        OPT_HOST = 1U << 2,
        OPT_BOOT = 1U << 3,
        OPT_PRODUCER = 1U << 4,
        OPT_CGROUP = 1U << 5,
        OPT_SCOPE = 1U << 6,
        OPT_RING = 1U << 7,
        OPT_POLL = 1U << 8,
        OPT_READY = 1U << 9,
        OPT_OUTPUT = 1U << 10,
        OPT_PARTIAL = 1U << 11,
        OPT_FINAL = 1U << 12,
        OPT_ALL = (1U << 13) - 1U
    };

    memset(result, 0, sizeof(*result));
    if (argc < 2 || (argc - 1) % 2 != 0)
        return -1;
    for (index = 1; index < argc; index += 2) {
        const char *key = argv[index];
        const char *value = argv[index + 1];
        unsigned int option = 0U;

        if (strcmp(key, "--bpf-object") == 0) {
            option = OPT_BPF;
            result->bpf_object = value;
        } else if (strcmp(key, "--run-id") == 0) {
            option = OPT_RUN;
            result->run_id = value;
        } else if (strcmp(key, "--source-host") == 0) {
            option = OPT_HOST;
            result->source_host = value;
        } else if (strcmp(key, "--boot-id") == 0) {
            option = OPT_BOOT;
            result->boot_id = value;
        } else if (strcmp(key, "--producer-instance-id") == 0) {
            option = OPT_PRODUCER;
            result->producer_instance_id = value;
        } else if (strcmp(key, "--target-cgroup") == 0) {
            option = OPT_CGROUP;
            result->target_cgroup = value;
        } else if (strcmp(key, "--scope") == 0) {
            option = OPT_SCOPE;
            if (strcmp(value, "exact") == 0)
                result->scope_match = AMBIT_SUCCESSFUL_EXEC_SCOPE_EXACT;
            else if (strcmp(value, "descendants") == 0)
                result->scope_match =
                    AMBIT_SUCCESSFUL_EXEC_SCOPE_TARGET_AND_DESCENDANTS;
            else
                return -1;
        } else if (strcmp(key, "--ring-capacity-bytes") == 0) {
            option = OPT_RING;
            if (
                parse_u32(value, 4096U, UINT32_MAX,
                    &result->ring_capacity_bytes) != 0
                || (
                    result->ring_capacity_bytes
                    & (result->ring_capacity_bytes - 1U)
                ) != 0U
            )
                return -1;
        } else if (strcmp(key, "--poll-ms") == 0) {
            option = OPT_POLL;
            if (parse_u32(value, 1U, 60000U,
                    &result->poll_milliseconds) != 0)
                return -1;
        } else if (strcmp(key, "--ready-fd") == 0) {
            option = OPT_READY;
            if (parse_ready_fd(value, &result->ready_fd) != 0)
                return -1;
        } else if (strcmp(key, "--output-directory") == 0) {
            option = OPT_OUTPUT;
            result->output_directory = value;
        } else if (strcmp(key, "--partial-name") == 0) {
            option = OPT_PARTIAL;
            result->partial_name = value;
        } else if (strcmp(key, "--final-name") == 0) {
            option = OPT_FINAL;
            result->final_name = value;
        } else {
            return -1;
        }
        if ((seen & option) != 0U)
            return -1;
        seen |= option;
    }
    if (
        seen != OPT_ALL
        || !canonical_absolute_path(result->bpf_object)
        || !canonical_absolute_path(result->target_cgroup)
        || !canonical_absolute_path(result->output_directory)
        || !safe_text(result->run_id, 0)
        || !safe_text(result->source_host, 0)
        || !canonical_uuid(result->boot_id)
        || !safe_text(result->producer_instance_id, 0)
        || !safe_name(result->partial_name)
        || !safe_name(result->final_name)
        || strcmp(result->partial_name, result->final_name) == 0
    )
        return -1;
    return 0;
}


static void request_stop(int signal_number)
{
    (void)signal_number;
    stop_requested = 1;
}


static int install_signals(void)
{
    struct sigaction action;

    memset(&action, 0, sizeof(action));
    action.sa_handler = request_stop;
    if (sigemptyset(&action.sa_mask) != 0)
        return -1;
    return sigaction(SIGTERM, &action, NULL) == 0
        && sigaction(SIGINT, &action, NULL) == 0
        && sigaction(SIGHUP, &action, NULL) == 0
        ? 0 : -1;
}


static int opened_cgroup_id(int descriptor, ambit_success_u64 *result)
{
    struct file_handle *handle;
    struct statfs filesystem;
    int mount_id = 0;
    int status;

    if (
        fstatfs(descriptor, &filesystem) != 0
        || (unsigned long)filesystem.f_type
            != (unsigned long)CGROUP2_SUPER_MAGIC
    )
        return -1;
    handle = calloc(1U, sizeof(*handle) + AMBIT_SUCCESS_CGROUP_HANDLE_BYTES);
    if (handle == NULL)
        return -1;
    handle->handle_bytes = AMBIT_SUCCESS_CGROUP_HANDLE_BYTES;
    status = name_to_handle_at(
        descriptor, "", handle, &mount_id, AT_EMPTY_PATH
    );
    if (
        status != 0
        || handle->handle_bytes != AMBIT_SUCCESS_CGROUP_HANDLE_BYTES
    ) {
        free(handle);
        return -1;
    }
    memcpy(result, handle->f_handle, sizeof(*result));
    free(handle);
    return *result == 0U ? -1 : 0;
}


static int verify_local_identity(const struct options *options)
{
    char host[AMBIT_SUCCESS_HOST_CAPACITY];
    char boot_id[38];
    ssize_t received;
    int descriptor;

    memset(host, 0, sizeof(host));
    if (
        gethostname(host, sizeof(host)) != 0
        || host[sizeof(host) - 1U] != '\0'
        || strcmp(host, options->source_host) != 0
    )
        return -1;
    descriptor = open(
        "/proc/sys/kernel/random/boot_id",
        O_RDONLY | O_CLOEXEC | O_NOFOLLOW
    );
    if (descriptor < 0)
        return -1;
    memset(boot_id, 0, sizeof(boot_id));
    received = read(descriptor, boot_id, sizeof(boot_id));
    if (close(descriptor) != 0)
        return -1;
    if (
        received != 37
        || boot_id[36] != '\n'
        || boot_id[37] != '\0'
    )
        return -1;
    boot_id[36] = '\0';
    return strcmp(boot_id, options->boot_id);
}


static int verify_bpf_object(const char *path)
{
    struct stat status;
    int descriptor = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    int result = -1;

    if (
        descriptor >= 0
        && fstat(descriptor, &status) == 0
        && S_ISREG(status.st_mode)
        && status.st_uid == 0U
        && status.st_nlink == 1
        && (status.st_mode & (S_IWGRP | S_IWOTH)) == 0U
    )
        result = 0;
    if (descriptor >= 0 && close(descriptor) != 0)
        result = -1;
    return result;
}


static int write_all(int descriptor, const char *data, size_t length)
{
    size_t offset = 0U;

    while (offset < length) {
        ssize_t written = write(descriptor, data + offset, length - offset);

        if (written < 0 && errno == EINTR)
            continue;
        if (written <= 0)
            return -1;
        offset += (size_t)written;
    }
    return 0;
}


static int publish_noreplace(
    int directory_fd,
    const char *partial_name,
    const char *final_name
)
{
    return (int)syscall(
        SYS_renameat2,
        directory_fd,
        partial_name,
        directory_fd,
        final_name,
        RENAME_NOREPLACE
    );
}


static int append_stream(struct collector *collector, const char *line, size_t length)
{
#ifdef AMBIT_DELIVERY_BATCH_V01
    return ambit_delivery_append(&collector->delivery, line, length, ambit_delivery_fd, &collector->stream_fd);
#else
    return write_all(collector->stream_fd, line, length);
#endif
}

static int append_context(struct collector *collector)
{
    char line[AMBIT_SUCCESS_LINE_CAPACITY];
    struct json_builder builder = {line, sizeof(line), 0U, 0};
    const char *scope = collector->options->scope_match
        == AMBIT_SUCCESSFUL_EXEC_SCOPE_EXACT
        ? "exact" : "target_and_descendants";

    append_literal(&builder, "{\"payload\":{\"boot_id\":");
    append_json_string(&builder, collector->options->boot_id);
    append_literal(&builder, ",\"producer_instance_id\":");
    append_json_string(&builder, collector->options->producer_instance_id);
    append_literal(&builder, ",\"run_id\":");
    append_json_string(&builder, collector->options->run_id);
    append_literal(&builder, ",\"scope_match\":");
    append_json_string(&builder, scope);
    append_literal(&builder, ",\"source_host\":");
    append_json_string(&builder, collector->options->source_host);
    append_literal(&builder, ",\"target_cgroup_id\":");
    append_u64(&builder, collector->target_cgroup_id);
    append_literal(&builder, ",\"target_cgroup_path\":");
    append_json_string(&builder, collector->options->target_cgroup);
    append_literal(
        &builder,
        "},\"record_kind\":\"context\",\"schema_version\":\""
        AMBIT_SUCCESS_SCHEMA "\"}\n"
    );
    if (
        builder.overflow
        || append_stream(collector, line, builder.length) != 0
#ifdef AMBIT_DELIVERY_BATCH_V01
        || ambit_delivery_flush(&collector->delivery, ambit_delivery_fd, &collector->stream_fd) != 0
#endif
        || ambit_record_output_sync_v01(collector->stream_fd,
            collector->options->record_output_fd != 0) != 0
    )
        return -1;
    return 0;
}


static int valid_record(
    const struct ambit_successful_exec_record_v01 *record,
    size_t size
)
{
    size_t index;

    if (
        record == NULL
        || size != sizeof(*record)
        || record->abi_version != AMBIT_SUCCESSFUL_EXEC_ABI_VERSION
        || record->record_size != sizeof(*record)
        || record->reserved0 != 0U
        || record->filename_length == 0U
        || record->filename_length
            >= AMBIT_SUCCESSFUL_EXEC_FILENAME_CAPACITY
        || record->filename_truncated > 1U
        || record->ctime_seconds < 0
        || record->ctime_nanoseconds >= 1000000000U
        || (ambit_success_u64)record->ctime_seconds
            > (UINT64_MAX - record->ctime_nanoseconds) / 1000000000U
        || record->cgroup_id == 0U
        || record->tgid == 0U
        || record->exec_pid == 0U
        || record->tgid != record->exec_pid
        || record->old_pid == 0U
        || record->inode == 0U
        || record->file_mode == 0U
        || record->filename[record->filename_length] != 0U
#ifdef AMBIT_SUCCESSFUL_EXEC_E1
        || record->session_id == 0U || record->session_pid_namespace_inode == 0U
#endif
    )
        return 0;
    for (index = 0U; index < sizeof(record->reserved1); ++index) {
        if (record->reserved1[index] != 0U)
            return 0;
    }
    return ambit_successful_exec_valid_arguments(record);
}

#ifdef AMBIT_SUCCESSFUL_EXEC_E1
static int read_clock(clockid_t type, ambit_success_u64 *value)
{
    struct timespec time;
    if (clock_gettime(type, &time) != 0 || time.tv_sec < 0 || time.tv_nsec < 0
        || time.tv_nsec >= 1000000000L
        || (ambit_success_u64)time.tv_sec > (UINT64_MAX - (ambit_success_u64)time.tv_nsec) / 1000000000U)
        return -1;
    *value = (ambit_success_u64)time.tv_sec * 1000000000U + (ambit_success_u64)time.tv_nsec;
    return 0;
}

static int sample_clock(ambit_success_u64 *minimum, ambit_success_u64 *maximum,
                        ambit_success_u64 *boot_low, ambit_success_u64 *boot_high)
{
    ambit_success_u64 real;
    if (read_clock(CLOCK_BOOTTIME, boot_low) != 0 || read_clock(CLOCK_REALTIME, &real) != 0
        || read_clock(CLOCK_BOOTTIME, boot_high) != 0 || *boot_high < *boot_low || real < *boot_high)
        return -1;
    *minimum = real - *boot_high;
    *maximum = real - *boot_low;
    return 0;
}

static void append_realtime(struct json_builder *builder, const struct collector *collector,
                            ambit_success_u64 boot_ns)
{
    ambit_success_u64 minimum = 0U, maximum = 0U, before, after;
    int valid = sample_clock(&minimum, &maximum, &before, &after) == 0
        && collector->initial_boot_high <= boot_ns && boot_ns <= before;
    if (minimum > collector->initial_offset_min)
        minimum = collector->initial_offset_min;
    if (maximum < collector->initial_offset_max)
        maximum = collector->initial_offset_max;
    valid = valid && maximum - minimum <= 5000000U && UINT64_MAX - maximum >= boot_ns;
    append_literal(builder, ",\"realtime_max_ns\":");
    if (valid)
        append_u64(builder, boot_ns + maximum);
    else
        append_literal(builder, "null");
    append_literal(builder, ",\"realtime_min_ns\":");
    if (valid)
        append_u64(builder, boot_ns + minimum);
    else
        append_literal(builder, "null");
}

static int append_stdout(struct collector *collector, const struct ambit_sbatch_stdout_record_e1 *record)
{
    char line[AMBIT_SUCCESS_LINE_CAPACITY];
    struct json_builder builder = {line, sizeof(line), 0U, 0};
    size_t length = record->bytes_written > AMBIT_SBATCH_STDOUT_CAPACITY
        ? AMBIT_SBATCH_STDOUT_CAPACITY : (size_t)record->bytes_written;

    if (record->abi_version != AMBIT_SUCCESSFUL_EXEC_ABI_VERSION || record->record_size != sizeof(*record)
        || record->tgid == 0U || record->boot_ns < record->exec_boot_ns)
        return 0; /* Kernel count detects a rejected stdout record. */
    append_literal(&builder, "{\"payload\":{\"boot_ns\":");
    append_u64(&builder, record->boot_ns);
    append_literal(&builder, ",\"bytes_written\":");
    append_u64(&builder, record->bytes_written);
    append_literal(&builder, ",\"exec_boot_ns\":");
    append_u64(&builder, record->exec_boot_ns);
    append_literal(&builder, ",\"prefix\":");
    append_base64_byte_object(&builder, record->prefix, length);
    append_literal(&builder, ",\"producer_instance_id\":");
    append_json_string(&builder, collector->options->producer_instance_id);
    append_literal(&builder, ",\"tgid\":");
    append_u64(&builder, record->tgid);
    append_literal(&builder, "},\"record_kind\":\"sbatch_stdout\",\"schema_version\":\"" AMBIT_SUCCESS_SCHEMA "\"}\n");
    if (builder.overflow || append_stream(collector, line, builder.length) != 0) {
        collector->callback_failed = 1;
        return 1;
    }
    collector->stdout_written++;
    return 0;
}
#endif

static int append_observation(
    struct collector *collector,
    const struct ambit_successful_exec_record_v01 *record
)
{
    char line[AMBIT_SUCCESS_LINE_CAPACITY];
    struct json_builder builder = {line, sizeof(line), 0U, 0};
    ambit_success_u64 ctime_ns;

    if (
        (ambit_success_u64)record->ctime_seconds
            > (UINT64_MAX - record->ctime_nanoseconds) / 1000000000U
    )
        return -1;
    ctime_ns = (ambit_success_u64)record->ctime_seconds * 1000000000U
        + record->ctime_nanoseconds;
    append_literal(&builder, "{\"payload\":{\"argv\":");
    append_base64_byte_object(&builder, record->argv, record->argv_length);
    append_literal(&builder, ",\"argv_bytes_total\":");
    append_u64(&builder, record->argv_bytes_total);
    append_literal(&builder, ",\"argv_status\":");
    append_json_string(&builder, record->argv_status == AMBIT_SUCCESSFUL_EXEC_ARGV_COMPLETE
        ? "complete" : record->argv_status == AMBIT_SUCCESSFUL_EXEC_ARGV_TRUNCATED
        ? "truncated" : "unavailable");
    append_literal(&builder, ",\"boot_ns\":");
    append_u64(&builder, record->boot_ns);
    append_literal(&builder, ",\"cgroup_id\":");
    append_u64(&builder, record->cgroup_id);
    append_literal(&builder, ",\"ctime_ns\":");
    append_u64(&builder, ctime_ns);
    append_literal(&builder, ",\"device_major\":");
    append_u64(&builder, record->device_major);
    append_literal(&builder, ",\"device_minor\":");
    append_u64(&builder, record->device_minor);
    append_literal(&builder, ",\"exec_pid\":");
    append_u64(&builder, record->exec_pid);
    append_literal(&builder, ",\"file_mode\":");
    append_u64(&builder, record->file_mode);
    append_literal(&builder, ",\"file_size\":");
    append_u64(&builder, record->file_size);
    append_literal(&builder, ",\"filename\":");
    append_base64_byte_object(
        &builder, record->filename, record->filename_length
    );
    append_literal(&builder, ",\"filename_truncated\":");
    append_literal(&builder, record->filename_truncated ? "true" : "false");
#ifdef AMBIT_SUCCESSFUL_EXEC_E1
    append_literal(&builder, ",\"gid\":");
    append_u64(&builder, record->gid);
#endif
    append_literal(&builder, ",\"inode\":");
    append_u64(&builder, record->inode);
    append_literal(&builder, ",\"old_pid\":");
    append_u64(&builder, record->old_pid);
    append_literal(&builder, ",\"producer_instance_id\":");
    append_json_string(&builder, collector->options->producer_instance_id);
#ifdef AMBIT_SUCCESSFUL_EXEC_E1
    append_realtime(&builder, collector, record->boot_ns);
#endif
    append_literal(&builder, ",\"sequence\":");
    append_u64(&builder, collector->next_sequence);
#ifdef AMBIT_SUCCESSFUL_EXEC_E1
    append_literal(&builder, ",\"session_id\":");
    append_u64(&builder, record->session_id);
    append_literal(&builder, ",\"session_pid_namespace_inode\":");
    append_u64(&builder, record->session_pid_namespace_inode);
#endif
    append_literal(&builder, ",\"tgid\":");
    append_u64(&builder, record->tgid);
#ifdef AMBIT_SUCCESSFUL_EXEC_E1
    append_literal(&builder, ",\"uid\":");
    append_u64(&builder, record->uid);
#endif
    append_literal(
        &builder,
        "},\"record_kind\":\"observation\",\"schema_version\":\""
        AMBIT_SUCCESS_SCHEMA "\"}\n"
    );
    if (builder.overflow)
        return -1;
    if (append_stream(collector, line, builder.length) != 0)
        return -1;
    collector->observations_written++;
    collector->argv_read_failures += record->argv_status == AMBIT_SUCCESSFUL_EXEC_ARGV_UNAVAILABLE;
    collector->argv_truncations += record->argv_status == AMBIT_SUCCESSFUL_EXEC_ARGV_TRUNCATED;
    collector->next_sequence++;
    return 0;
}


static int receive_record(void *opaque, void *data, size_t size)
{
    struct collector *collector = opaque;
    const struct ambit_successful_exec_record_v01 *record = data;

#ifdef AMBIT_SUCCESSFUL_EXEC_E1
    if (size == sizeof(struct ambit_sbatch_stdout_record_e1))
        return append_stdout(collector, data);
#endif
    collector->userspace_events_received++;
    if (!valid_record(record, size)) {
        collector->abi_records_rejected++;
        return 0;
    }
    if (append_observation(collector, record) != 0) {
        collector->userspace_write_failures++;
        collector->callback_failed = 1;
        return 1;
    }
    return 0;
}


static int map_fd(struct bpf_object *object, const char *name)
{
    struct bpf_map *map = bpf_object__find_map_by_name(object, name);

    return map == NULL ? -1 : bpf_map__fd(map);
}


static int start_runtime(struct collector *collector)
{
    const ambit_success_u32 key = 0U;
    struct ambit_successful_exec_config_v01 config;
    struct bpf_object *object;
    struct bpf_program *program;
    int scope_fd;
    int events_fd;

    if (
        ambit_process_bpf_load_v01(
            collector->options->bpf_object,
            collector->options->ring_capacity_bytes,
            &collector->load
        ) != AMBIT_PROCESS_BPF_LOAD_OK
    )
        return -1;
    object = collector->load.object;
    collector->config_map_fd = map_fd(object, "ambit_config");
    collector->counters_map_fd = map_fd(object, "ambit_counts");
    scope_fd = map_fd(object, "ambit_scope");
    events_fd = map_fd(object, "ambit_events");
    if (
        collector->config_map_fd < 0
        || collector->counters_map_fd < 0
        || scope_fd < 0 || events_fd < 0
        || bpf_map_update_elem(
            scope_fd, &key, &collector->target_cgroup_fd, BPF_ANY
        ) != 0
    )
        return -1;
    collector->ring = ring_buffer__new(
        events_fd, receive_record, collector, NULL
    );
    if (libbpf_get_error(collector->ring) != 0) {
        collector->ring = NULL;
        return -1;
    }
    program = bpf_object__find_program_by_name(
        object, "on_successful_process_exec"
    );
    if (program == NULL)
        return -1;
    collector->link = bpf_program__attach_raw_tracepoint(
        program, "sched_process_exec"
    );
    if (libbpf_get_error(collector->link) != 0) {
        collector->link = NULL;
        return -1;
    }
#ifdef AMBIT_SUCCESSFUL_EXEC_E1
    {
        const char *names[] = {"on_sbatch_write_enter", "on_sbatch_write_exit", "on_sbatch_process_exit"};
        for (size_t index = 0U; index < sizeof(names) / sizeof(*names); ++index) {
            program = bpf_object__find_program_by_name(object, names[index]);
            if (program == NULL)
                return -1;
#ifdef AMBIT_DELIVERY_BATCH_V01
            /* The delivery release uses the qualified Stage D E1 object. */
            static const char *const probes[] = {"sys_enter", "sys_exit", "sched_process_exit"};
            collector->stdout_links[index] = bpf_program__attach_raw_tracepoint(program, probes[index]);
#else
            collector->stdout_links[index] = bpf_program__attach(program);
#endif
            if (libbpf_get_error(collector->stdout_links[index]) != 0) {
                collector->stdout_links[index] = NULL;
                return -1;
            }
        }
    }
#endif
    memset(&config, 0, sizeof(config));
    config.target_cgroup_id = collector->target_cgroup_id;
    config.scope_match = collector->options->scope_match;
    return bpf_map_update_elem(
        collector->config_map_fd, &key, &config, BPF_ANY
    );
}


static int aggregate_counters(
    int descriptor,
    struct ambit_successful_exec_counters_v01 *result
)
{
    struct ambit_successful_exec_counters_v01 *per_cpu;
    int cpus;
    int index;
    const ambit_success_u32 key = 0U;

    memset(result, 0, sizeof(*result));
    cpus = libbpf_num_possible_cpus();
    if (cpus <= 0)
        return -1;
    per_cpu = calloc((size_t)cpus, sizeof(*per_cpu));
    if (per_cpu == NULL)
        return -1;
    if (bpf_map_lookup_elem(descriptor, &key, per_cpu) != 0) {
        free(per_cpu);
        return -1;
    }
    for (index = 0; index < cpus; ++index) {
#define ADD_COUNTER(field) \
        do { \
            if (UINT64_MAX - result->field < per_cpu[index].field) { \
                free(per_cpu); \
                return -1; \
            } \
            result->field += per_cpu[index].field; \
        } while (0)
        ADD_COUNTER(kernel_events_observed);
        ADD_COUNTER(ring_events_submitted);
        ADD_COUNTER(ring_reservation_failures);
        ADD_COUNTER(identity_read_failures);
#ifdef AMBIT_SUCCESSFUL_EXEC_E1
        ADD_COUNTER(stdout_submitted);
        ADD_COUNTER(stdout_dropped);
#endif
#undef ADD_COUNTER
    }
    free(per_cpu);
    return 0;
}

#ifdef AMBIT_SUCCESSFUL_EXEC_E1
static ambit_success_u64 stdout_losses(const struct collector *collector,
                const struct ambit_successful_exec_counters_v01 *kernel)
{
    const ambit_success_u64 gap = kernel->stdout_submitted > collector->stdout_written
        ? kernel->stdout_submitted - collector->stdout_written
        : collector->stdout_written - kernel->stdout_submitted;
    return UINT64_MAX - kernel->stdout_dropped < gap ? UINT64_MAX : kernel->stdout_dropped + gap;
}
#endif

static int append_terminal(
    struct collector *collector,
    const struct ambit_successful_exec_counters_v01 *kernel,
    const char *error_code
)
{
    char line[AMBIT_SUCCESS_LINE_CAPACITY];
    struct json_builder builder = {line, sizeof(line), 0U, 0};
    const int clean = error_code == NULL;

    append_literal(&builder, "{\"payload\":{\"abi_records_rejected\":");
    append_u64(&builder, collector->abi_records_rejected);
    append_literal(&builder, ",\"argv_read_failures\":");
    append_u64(&builder, collector->argv_read_failures);
    append_literal(&builder, ",\"argv_truncations\":");
    append_u64(&builder, collector->argv_truncations);
    append_literal(&builder, ",\"error_code\":");
    if (clean)
        append_literal(&builder, "null");
    else
        append_json_string(&builder, error_code);
    append_literal(&builder, ",\"identity_read_failures\":");
    append_u64(&builder, kernel->identity_read_failures);
    append_literal(&builder, ",\"kernel_events_observed\":");
    append_u64(&builder, kernel->kernel_events_observed);
    append_literal(&builder, ",\"observations_written\":");
    append_u64(&builder, collector->observations_written);
    append_literal(&builder, ",\"producer_instance_id\":");
    append_json_string(&builder, collector->options->producer_instance_id);
    append_literal(&builder, ",\"ring_events_submitted\":");
    append_u64(&builder, kernel->ring_events_submitted);
    append_literal(&builder, ",\"ring_reservation_failures\":");
    append_u64(&builder, kernel->ring_reservation_failures);
    append_literal(&builder, ",\"runtime_failures\":");
    append_u64(&builder, collector->runtime_failures);
    append_literal(&builder, ",\"status\":");
    append_json_string(&builder, clean ? "stopped" : "failed");
#ifdef AMBIT_SUCCESSFUL_EXEC_E1
    append_literal(&builder, ",\"stdout_captured\":");
    append_u64(&builder, collector->stdout_written);
    append_literal(&builder, ",\"stdout_dropped\":");
    append_u64(&builder, stdout_losses(collector, kernel));
#endif
    append_literal(&builder, ",\"userspace_events_received\":");
    append_u64(&builder, collector->userspace_events_received);
    append_literal(&builder, ",\"userspace_write_failures\":");
    append_u64(&builder, collector->userspace_write_failures);
    append_literal(
        &builder,
        "},\"record_kind\":\"terminal\",\"schema_version\":\""
        AMBIT_SUCCESS_SCHEMA "\"}\n"
    );
    if (
        builder.overflow
        || append_stream(collector, line, builder.length) != 0
#ifdef AMBIT_DELIVERY_BATCH_V01
        || ambit_delivery_flush(&collector->delivery, ambit_delivery_fd, &collector->stream_fd) != 0
#endif
        || ambit_record_output_sync_v01(collector->stream_fd,
            collector->options->record_output_fd != 0) != 0
        || (collector->options->record_output_fd == 0 && (publish_noreplace(
            collector->directory_fd,
            collector->options->partial_name,
            collector->options->final_name
        ) != 0
        || fsync(collector->directory_fd) != 0))
    )
        return -1;
    return 0;
}


static void detach(struct collector *collector)
{
    if (collector->link != NULL) {
        bpf_link__destroy(collector->link);
        collector->link = NULL;
    }
#ifdef AMBIT_SUCCESSFUL_EXEC_E1
    for (size_t index = 0U; index < sizeof(collector->stdout_links) / sizeof(*collector->stdout_links); ++index) {
        if (collector->stdout_links[index] != NULL) {
            bpf_link__destroy(collector->stdout_links[index]);
            collector->stdout_links[index] = NULL;
        }
    }
#endif
}

static void release(struct collector *collector)
{
    detach(collector);
    if (collector->ring != NULL)
        ring_buffer__free(collector->ring);
    ambit_process_bpf_unload_v01(&collector->load);
    if (collector->stream_fd >= 0)
        close(collector->stream_fd);
    if (collector->directory_fd >= 0)
        close(collector->directory_fd);
    if (collector->target_cgroup_fd >= 0)
        close(collector->target_cgroup_fd);
}


static int open_sources(struct collector *collector)
{
    struct stat directory_status;
    struct stat existing;

    if (
        verify_local_identity(collector->options) != 0
        || verify_bpf_object(collector->options->bpf_object) != 0
    )
        return -1;
    collector->target_cgroup_fd = open(
        collector->options->target_cgroup,
        O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW
    );
    if (
        collector->target_cgroup_fd < 0
        || opened_cgroup_id(
            collector->target_cgroup_fd, &collector->target_cgroup_id
        ) != 0
    )
        return -1;
    collector->directory_fd = open(
        collector->options->output_directory,
        O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW
    );
    if (
        collector->directory_fd < 0
        || fstat(collector->directory_fd, &directory_status) != 0
        || !S_ISDIR(directory_status.st_mode)
        || directory_status.st_uid != 0U
        || (directory_status.st_mode & 077U) != 0U
        || fstatat(
            collector->directory_fd,
            collector->options->final_name,
            &existing,
            AT_SYMLINK_NOFOLLOW
        ) == 0
        || errno != ENOENT
    )
        return -1;
    collector->stream_fd = collector->options->record_output_fd != 0
        ? ambit_record_output_pipe_v01(collector->options->record_output_fd,
            collector->options->ready_fd) : openat(
        collector->directory_fd,
        collector->options->partial_name,
        O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW,
        0600
    );
    return collector->stream_fd < 0 ? -1 : 0;
}


static const char *failure_code(
    const struct collector *collector,
    const struct ambit_successful_exec_counters_v01 *kernel
)
{
    if (collector->runtime_failures != 0U)
        return "runtime-failure";
    if (kernel->ring_reservation_failures != 0U)
        return "ring-reservation-loss";
    if (kernel->identity_read_failures != 0U)
        return "kernel-identity-read-failure";
    if (collector->abi_records_rejected != 0U)
        return "abi-record-rejected";
    if (collector->userspace_write_failures != 0U)
        return "userspace-write-failure";
#ifdef AMBIT_SUCCESSFUL_EXEC_E1
    if (stdout_losses(collector, kernel) != 0U)
        return "sbatch-stdout-loss";
#endif
    if (
        kernel->kernel_events_observed
            != kernel->ring_events_submitted
                + kernel->ring_reservation_failures
                + kernel->identity_read_failures
        || kernel->ring_events_submitted
            != collector->userspace_events_received
        || collector->userspace_events_received
            != collector->observations_written
                + collector->abi_records_rejected
                + collector->userspace_write_failures
    )
        return "counter-disagreement";
    return NULL;
}


int main(int argc, char **argv)
{
    const ambit_success_u32 key = 0U;
    struct options options;
    struct collector collector;
    struct ambit_successful_exec_config_v01 disabled;
    struct ambit_successful_exec_counters_v01 kernel;
    const char *error_code;
    int poll_result;
    int consumed;
    int exit_code = COLLECTOR_EXIT_STARTUP;
    int record_output_fd;

    if (ambit_record_output_option_v01(&argc, argv, &record_output_fd) != 0
        || parse_options(argc, argv, &options) != 0) {
        usage(stderr, argv[0]);
        return COLLECTOR_EXIT_USAGE;
    }
    options.record_output_fd = record_output_fd;
    if (geteuid() != 0U || install_signals() != 0)
        return COLLECTOR_EXIT_STARTUP;
    memset(&collector, 0, sizeof(collector));
    collector.options = &options;
    collector.target_cgroup_fd = -1;
    collector.directory_fd = -1;
    collector.stream_fd = -1;
    collector.config_map_fd = -1;
    collector.counters_map_fd = -1;
    collector.next_sequence = 1U;
#ifdef AMBIT_SUCCESSFUL_EXEC_E1
    {
        ambit_success_u64 boot_low;
        if (sample_clock(&collector.initial_offset_min, &collector.initial_offset_max,
                         &boot_low, &collector.initial_boot_high) != 0)
            goto done;
    }
#endif
    if (
        open_sources(&collector) != 0
        || append_context(&collector) != 0
        || start_runtime(&collector) != 0
    )
        goto done;
    if (
        write_all(options.ready_fd, "ready\n", 6U) != 0
        || close(options.ready_fd) != 0
    )
        goto done;
    options.ready_fd = -1;
    while (!stop_requested && !collector.callback_failed) {
        poll_result = ring_buffer__poll(
#ifdef AMBIT_DELIVERY_BATCH_V01
            collector.ring, ambit_delivery_wait(&collector.delivery, (int)options.poll_milliseconds)
#else
            collector.ring, (int)options.poll_milliseconds
#endif
        );
#ifdef AMBIT_DELIVERY_BATCH_V01
        if (ambit_delivery_tick(&collector.delivery, ambit_delivery_fd, &collector.stream_fd) != 0) {
            collector.userspace_write_failures++;
            break;
        }
#endif
        if (poll_result < 0 && poll_result != -EINTR) {
            collector.runtime_failures++;
            break;
        }
    }
    memset(&disabled, 0, sizeof(disabled));
    if (
        bpf_map_update_elem(
            collector.config_map_fd, &key, &disabled, BPF_ANY
        ) != 0
    )
        collector.runtime_failures++;
    detach(&collector);
    do {
        consumed = ring_buffer__consume(collector.ring);
    } while (consumed > 0 && !collector.callback_failed);
    if (consumed < 0)
        collector.runtime_failures++;
    if (
        aggregate_counters(collector.counters_map_fd, &kernel) != 0
    ) {
        exit_code = COLLECTOR_EXIT_ABORTED_TRACE;
        goto done;
    }
#ifdef AMBIT_DELIVERY_BATCH_V01
    if (ambit_delivery_flush(&collector.delivery, ambit_delivery_fd, &collector.stream_fd) != 0) {
        exit_code = COLLECTOR_EXIT_ABORTED_TRACE;
        goto done;
    }
#endif
    error_code = failure_code(&collector, &kernel);
    if (append_terminal(&collector, &kernel, error_code) != 0)
        exit_code = COLLECTOR_EXIT_ABORTED_TRACE;
    else
        exit_code = error_code == NULL
            ? COLLECTOR_EXIT_CLEAN : COLLECTOR_EXIT_FAILED_TRACE;

done:
#ifdef AMBIT_DELIVERY_BATCH_V01
    if (collector.stream_fd >= 0 && ambit_delivery_flush(&collector.delivery, ambit_delivery_fd, &collector.stream_fd) < 0)
        exit_code = COLLECTOR_EXIT_ABORTED_TRACE;
    ambit_delivery_report(&collector.delivery);
#endif
    release(&collector);
    return exit_code;
}
