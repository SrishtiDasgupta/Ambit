#define _GNU_SOURCE

#include "open_calibration_abi_v01.h"

#include <bpf/bpf.h>
#include <bpf/libbpf.h>

#include <errno.h>
#include <fcntl.h>
#include <linux/magic.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/statfs.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>

#define AMBIT_CGROUP_HANDLE_BYTES 8U


struct captured_record {
    struct ambit_filesystem_open_calibration_record_v01 value;
    size_t record_count;
    int invalid_size;
};


static int absolute_nonroot(const char *value)
{
    return value != NULL && value[0] == '/' && value[1] != '\0';
}


static int current_cgroup_path(char *result, size_t capacity)
{
    FILE *stream;
    char *line = NULL;
    size_t line_capacity = 0U;
    ssize_t length;
    int status = -1;

    stream = fopen("/proc/self/cgroup", "r");
    if (stream == NULL)
        return -1;
    while ((length = getline(&line, &line_capacity, stream)) >= 0) {
        const char *prefix = "0::";
        const size_t prefix_length = 3U;
        const char *path;
        size_t path_length;

        if ((size_t)length < prefix_length + 2U
            || memcmp(line, prefix, prefix_length) != 0)
            continue;
        path = line + prefix_length;
        path_length = (size_t)length - prefix_length;
        if (path[path_length - 1U] == '\n')
            path_length--;
        if (path_length == 0U || path[0] != '/'
            || strlen("/sys/fs/cgroup") + path_length + 1U > capacity)
            break;
        memcpy(result, "/sys/fs/cgroup", strlen("/sys/fs/cgroup"));
        memcpy(result + strlen("/sys/fs/cgroup"), path, path_length);
        result[strlen("/sys/fs/cgroup") + path_length] = '\0';
        status = 0;
        break;
    }
    free(line);
    fclose(stream);
    return status;
}


static int cgroup_id_from_path(const char *path, ambit_fs_u64 *result)
{
    struct file_handle *handle;
    struct statfs filesystem;
    int descriptor;
    int mount_id = 0;
    int status = -1;

    descriptor = open(path, O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW);
    if (descriptor < 0 || fstatfs(descriptor, &filesystem) != 0
        || (unsigned long)filesystem.f_type
            != (unsigned long)CGROUP2_SUPER_MAGIC) {
        if (descriptor >= 0)
            close(descriptor);
        return -1;
    }
    handle = calloc(1U, sizeof(*handle) + AMBIT_CGROUP_HANDLE_BYTES);
    if (handle != NULL) {
        handle->handle_bytes = AMBIT_CGROUP_HANDLE_BYTES;
        if (name_to_handle_at(
            descriptor, "", handle, &mount_id, AT_EMPTY_PATH
        ) == 0 && handle->handle_bytes == AMBIT_CGROUP_HANDLE_BYTES) {
            memcpy(result, handle->f_handle, sizeof(*result));
            status = *result == 0U ? -1 : 0;
        }
        free(handle);
    }
    close(descriptor);
    return status;
}


static int map_fd(struct bpf_object *object, const char *name)
{
    struct bpf_map *map = bpf_object__find_map_by_name(object, name);

    return map == NULL ? -1 : bpf_map__fd(map);
}


static struct bpf_link *attach_fentry(
    struct bpf_object *object,
    const char *program_name
)
{
    struct bpf_program *program =
        bpf_object__find_program_by_name(object, program_name);

    return program == NULL ? NULL : bpf_program__attach(program);
}


static struct bpf_link *attach_tracepoint(
    struct bpf_object *object,
    const char *program_name,
    const char *tracepoint
)
{
    struct bpf_program *program =
        bpf_object__find_program_by_name(object, program_name);

    return program == NULL ? NULL : bpf_program__attach_tracepoint(
        program, "syscalls", tracepoint
    );
}


static int capture(void *opaque, void *data, size_t size)
{
    struct captured_record *captured = opaque;

    captured->record_count++;
    if (size != sizeof(captured->value)) {
        captured->invalid_size = 1;
        return 0;
    }
    if (captured->record_count == 1U)
        memcpy(&captured->value, data, size);
    return 0;
}


static int aggregate_counters(
    int descriptor,
    struct ambit_filesystem_open_calibration_counters_v01 *result
)
{
    struct ambit_filesystem_open_calibration_counters_v01 *per_cpu;
    const ambit_fs_u32 key = 0U;
    int possible_cpus;
    int index;

    memset(result, 0, sizeof(*result));
    possible_cpus = libbpf_num_possible_cpus();
    if (possible_cpus <= 0)
        return -1;
    per_cpu = calloc((size_t)possible_cpus, sizeof(*per_cpu));
    if (per_cpu == NULL)
        return -1;
    if (bpf_map_lookup_elem(descriptor, &key, per_cpu) != 0) {
        free(per_cpu);
        return -1;
    }
    for (index = 0; index < possible_cpus; ++index) {
        result->entries_observed += per_cpu[index].entries_observed;
        result->objects_enriched += per_cpu[index].objects_enriched;
        result->exits_observed += per_cpu[index].exits_observed;
        result->ring_events_submitted += per_cpu[index].ring_events_submitted;
        result->ring_reservation_failures +=
            per_cpu[index].ring_reservation_failures;
        result->pending_misses += per_cpu[index].pending_misses;
        result->pending_update_failures +=
            per_cpu[index].pending_update_failures;
    }
    free(per_cpu);
    return 0;
}


static int write_all(
    int descriptor,
    const void *buffer,
    size_t size
)
{
    const unsigned char *cursor = buffer;

    while (size > 0U) {
        ssize_t written = write(descriptor, cursor, size);

        if (written < 0 && errno == EINTR)
            continue;
        if (written <= 0)
            return -1;
        cursor += (size_t)written;
        size -= (size_t)written;
    }
    return 0;
}


static void formula_failure(
    const struct ambit_filesystem_open_calibration_counters_v01 *counts,
    const struct captured_record *captured,
    ambit_fs_u64 target_cgroup_id,
    pid_t workload_pid,
    int child_status
)
{
    fprintf(
        stderr,
        "calibration event formula or joined record failed: "
        "{\"child_exited\":%d,\"child_status\":%d,"
        "\"invalid_size\":%d,\"record_count\":%zu,"
        "\"entries_observed\":%llu,\"objects_enriched\":%llu,"
        "\"exits_observed\":%llu,\"ring_events_submitted\":%llu,"
        "\"ring_reservation_failures\":%llu,\"pending_misses\":%llu,"
        "\"pending_update_failures\":%llu,"
        "\"target_cgroup_id\":%llu,\"record_cgroup_id\":%llu,"
        "\"expected_tgid\":%lu,\"record_tgid\":%u,"
        "\"result\":%lld,\"object_enriched\":%u}\n",
        WIFEXITED(child_status) ? 1 : 0,
        WIFEXITED(child_status) ? WEXITSTATUS(child_status) : -1,
        captured->invalid_size,
        captured->record_count,
        (unsigned long long)counts->entries_observed,
        (unsigned long long)counts->objects_enriched,
        (unsigned long long)counts->exits_observed,
        (unsigned long long)counts->ring_events_submitted,
        (unsigned long long)counts->ring_reservation_failures,
        (unsigned long long)counts->pending_misses,
        (unsigned long long)counts->pending_update_failures,
        (unsigned long long)target_cgroup_id,
        (unsigned long long)captured->value.cgroup_id,
        (unsigned long)workload_pid,
        captured->value.tgid,
        (long long)captured->value.result,
        (unsigned int)captured->value.object_enriched
    );
}


int main(int argc, char **argv)
{
    struct ambit_filesystem_open_calibration_config_v01 config = {0};
    struct ambit_filesystem_open_calibration_counters_v01 counts;
    struct captured_record captured = {0};
    struct bpf_object *object = NULL;
    struct bpf_link *object_link = NULL;
    struct bpf_link *exit_link = NULL;
    struct bpf_link *entry_link = NULL;
    struct ring_buffer *ring = NULL;
    const ambit_fs_u32 zero = 0U;
    char cgroup_path[4096];
    char *workload_argv[3];
    int config_fd;
    int counters_fd;
    int events_fd;
    int output_fd = -1;
    int child_status = 0;
    int status = 1;
    int poll_count;
    int consumed;
    int workload_gate[2] = {-1, -1};
    pid_t child = -1;
    pid_t workload_pid = -1;
    ambit_fs_u64 target_cgroup_id = 0U;

    if (argc != 5 || !absolute_nonroot(argv[1])
        || !absolute_nonroot(argv[2]) || !absolute_nonroot(argv[3])
        || !absolute_nonroot(argv[4])) {
        fputs(
            "usage: filesystem-open-calibration-v01 "
            "BPF_OBJECT WORKLOAD TARGET_FILE BINARY_OUTPUT\n",
            stderr
        );
        return 64;
    }
    if (geteuid() != 0U) {
        fputs("filesystem-open-calibration-v01 requires root\n", stderr);
        return 77;
    }
    if (current_cgroup_path(cgroup_path, sizeof(cgroup_path)) != 0
        || cgroup_id_from_path(cgroup_path, &target_cgroup_id) != 0) {
        fputs("cannot establish current cgroup-v2 identity\n", stderr);
        return 70;
    }
    config.abi_version = AMBIT_FILESYSTEM_OPEN_CALIBRATION_ABI_V01;
    output_fd = open(
        argv[4], O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, 0600
    );
    if (output_fd < 0) {
        fputs("cannot create exclusive binary output\n", stderr);
        return 73;
    }
    object = bpf_object__open_file(argv[1], NULL);
    if (libbpf_get_error(object) != 0) {
        fputs("cannot open BPF object\n", stderr);
        object = NULL;
        goto cleanup;
    }
    if (bpf_object__load(object) != 0) {
        fputs("cannot load BPF object\n", stderr);
        goto cleanup;
    }
    config_fd = map_fd(object, "ambit_fs_open_config");
    counters_fd = map_fd(object, "ambit_fs_open_counts");
    events_fd = map_fd(object, "ambit_fs_open_events");
    if (config_fd < 0 || counters_fd < 0 || events_fd < 0
        || bpf_map_update_elem(config_fd, &zero, &config, BPF_ANY) != 0) {
        fputs("cannot configure BPF object\n", stderr);
        goto cleanup;
    }
    ring = ring_buffer__new(events_fd, capture, &captured, NULL);
    if (libbpf_get_error(ring) != 0) {
        fputs("cannot create ring-buffer reader\n", stderr);
        ring = NULL;
        goto cleanup;
    }
    object_link = attach_fentry(object, "on_security_file_open");
    if (object_link == NULL || libbpf_get_error(object_link) != 0) {
        object_link = NULL;
        fputs("cannot attach object-enrichment hook\n", stderr);
        goto cleanup;
    }
    exit_link = attach_tracepoint(
        object, "on_sys_exit_openat", "sys_exit_openat"
    );
    if (exit_link == NULL || libbpf_get_error(exit_link) != 0) {
        exit_link = NULL;
        fputs("cannot attach syscall-exit hook\n", stderr);
        goto cleanup;
    }
    entry_link = attach_tracepoint(
        object, "on_sys_enter_openat", "sys_enter_openat"
    );
    if (entry_link == NULL || libbpf_get_error(entry_link) != 0) {
        entry_link = NULL;
        fputs("cannot attach syscall-entry hook\n", stderr);
        goto cleanup;
    }
    if (pipe2(workload_gate, O_CLOEXEC) != 0) {
        fputs("cannot create calibration workload gate\n", stderr);
        goto cleanup;
    }
    child = fork();
    if (child < 0) {
        fputs("cannot fork calibration workload\n", stderr);
        goto cleanup;
    }
    if (child == 0) {
        char release_byte;
        ssize_t release_status;

        close(workload_gate[1]);
        do {
            release_status = read(workload_gate[0], &release_byte, 1U);
        } while (release_status < 0 && errno == EINTR);
        close(workload_gate[0]);
        if (release_status != 1)
            _exit(126);
        workload_argv[0] = argv[2];
        workload_argv[1] = argv[3];
        workload_argv[2] = NULL;
        execv(argv[2], workload_argv);
        _exit(127);
    }
    workload_pid = child;
    close(workload_gate[0]);
    workload_gate[0] = -1;
    config.target_tgid = (ambit_fs_u32)workload_pid;
    config.target_cgroup_id = target_cgroup_id;
    if (bpf_map_update_elem(config_fd, &zero, &config, BPF_ANY) != 0) {
        fputs("cannot arm filesystem-open capture\n", stderr);
        goto cleanup;
    }
    if (write(workload_gate[1], "R", 1U) != 1) {
        fputs("cannot release calibration workload\n", stderr);
        goto cleanup;
    }
    close(workload_gate[1]);
    workload_gate[1] = -1;
    if (waitpid(child, &child_status, 0) != child) {
        fputs("cannot wait for calibration workload\n", stderr);
        goto cleanup;
    }
    child = -1;
    for (poll_count = 0; poll_count < 20 && captured.record_count < 1U;
         ++poll_count) {
        int poll_status = ring_buffer__poll(ring, 100);

        if (poll_status < 0 && poll_status != -EINTR) {
            fputs("ring-buffer polling failed\n", stderr);
            goto cleanup;
        }
    }
    bpf_link__destroy(entry_link);
    entry_link = NULL;
    do {
        consumed = ring_buffer__consume(ring);
    } while (consumed > 0);
    if (consumed < 0) {
        fputs("final ring-buffer consumption failed\n", stderr);
        goto cleanup;
    }
    if (aggregate_counters(counters_fd, &counts) != 0) {
        fputs("cannot aggregate kernel counters\n", stderr);
        goto cleanup;
    }
    if (!WIFEXITED(child_status) || WEXITSTATUS(child_status) != 0
        || captured.invalid_size || captured.record_count != 1U
        || counts.entries_observed != 1U || counts.objects_enriched != 1U
        || counts.exits_observed != 1U || counts.ring_events_submitted != 1U
        || counts.ring_reservation_failures != 0U
        || counts.pending_misses != 0U || counts.pending_update_failures != 0U
        || captured.value.cgroup_id != target_cgroup_id
        || captured.value.tgid != (ambit_fs_u32)workload_pid
        || captured.value.result < 0 || captured.value.object_enriched != 1U) {
        formula_failure(
            &counts, &captured, target_cgroup_id, workload_pid, child_status
        );
        goto cleanup;
    }
    if (write_all(output_fd, &captured.value, sizeof(captured.value)) != 0
        || fsync(output_fd) != 0) {
        fputs("cannot seal binary calibration record\n", stderr);
        goto cleanup;
    }
    printf(
        "{\"cgroup_id\":%llu,\"entries\":%llu,\"enriched\":%llu,"
        "\"exits\":%llu,\"record_count\":%zu,"
        "\"schema_version\":\"filesystem-open-calibration/v0.1\"}\n",
        (unsigned long long)target_cgroup_id,
        (unsigned long long)counts.entries_observed,
        (unsigned long long)counts.objects_enriched,
        (unsigned long long)counts.exits_observed,
        captured.record_count
    );
    status = 0;

cleanup:
    if (workload_gate[0] >= 0)
        close(workload_gate[0]);
    if (workload_gate[1] >= 0)
        close(workload_gate[1]);
    if (child > 0) {
        kill(child, SIGKILL);
        waitpid(child, NULL, 0);
    }
    if (entry_link != NULL)
        bpf_link__destroy(entry_link);
    if (exit_link != NULL)
        bpf_link__destroy(exit_link);
    if (object_link != NULL)
        bpf_link__destroy(object_link);
    if (ring != NULL)
        ring_buffer__free(ring);
    if (object != NULL)
        bpf_object__close(object);
    if (output_fd >= 0)
        close(output_fd);
    return status;
}
