#define _GNU_SOURCE

#include "connect_calibration_abi_v01.h"

#include <arpa/inet.h>
#include <bpf/bpf.h>
#include <bpf/libbpf.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/magic.h>
#include <poll.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/statfs.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>

#define AMBIT_CGROUP_HANDLE_BYTES 8U

struct captured_record {
    struct ambit_network_connect_calibration_record_v01 value;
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

static int cgroup_id_from_path(const char *path, ambit_net_u64 *result)
{
    struct file_handle *handle;
    struct statfs filesystem;
    int descriptor;
    int mount_id = 0;
    int status = -1;

    descriptor = open(path, O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW);
    if (descriptor < 0 || fstatfs(descriptor, &filesystem) != 0
        || (unsigned long)filesystem.f_type != (unsigned long)CGROUP2_SUPER_MAGIC) {
        if (descriptor >= 0)
            close(descriptor);
        return -1;
    }
    handle = calloc(1U, sizeof(*handle) + AMBIT_CGROUP_HANDLE_BYTES);
    if (handle != NULL) {
        handle->handle_bytes = AMBIT_CGROUP_HANDLE_BYTES;
        if (name_to_handle_at(descriptor, "", handle, &mount_id, AT_EMPTY_PATH) == 0
            && handle->handle_bytes == AMBIT_CGROUP_HANDLE_BYTES) {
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

static struct bpf_link *attach_tracepoint(
    struct bpf_object *object,
    const char *program_name,
    const char *tracepoint
)
{
    struct bpf_program *program = bpf_object__find_program_by_name(object, program_name);

    return program == NULL ? NULL
                           : bpf_program__attach_tracepoint(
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
    struct ambit_network_connect_calibration_counters_v01 *result
)
{
    struct ambit_network_connect_calibration_counters_v01 *per_cpu;
    const ambit_net_u32 key = 0U;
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
        result->exits_observed += per_cpu[index].exits_observed;
        result->ring_events_submitted += per_cpu[index].ring_events_submitted;
        result->ring_reservation_failures += per_cpu[index].ring_reservation_failures;
        result->pending_misses += per_cpu[index].pending_misses;
        result->pending_update_failures += per_cpu[index].pending_update_failures;
        result->address_read_failures += per_cpu[index].address_read_failures;
        result->unsupported_families += per_cpu[index].unsupported_families;
    }
    free(per_cpu);
    return 0;
}

static int write_all(int descriptor, const void *buffer, size_t size)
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
    const struct ambit_network_connect_calibration_counters_v01 *counts,
    const struct captured_record *captured,
    ambit_net_u64 target_cgroup_id,
    pid_t workload_pid,
    ambit_net_u16 expected_port,
    int child_status
)
{
    fprintf(
        stderr,
        "connect calibration formula failed: "
        "{\"child_exited\":%d,\"child_status\":%d,"
        "\"invalid_size\":%d,\"record_count\":%zu,"
        "\"entries_observed\":%llu,\"exits_observed\":%llu,"
        "\"ring_events_submitted\":%llu,\"ring_reservation_failures\":%llu,"
        "\"pending_misses\":%llu,\"pending_update_failures\":%llu,"
        "\"address_read_failures\":%llu,\"unsupported_families\":%llu,"
        "\"target_cgroup_id\":%llu,\"record_cgroup_id\":%llu,"
        "\"expected_tgid\":%ld,\"record_tgid\":%u,"
        "\"expected_port\":%u,\"record_port\":%u,\"result\":%lld}\n",
        WIFEXITED(child_status) ? 1 : 0,
        WIFEXITED(child_status) ? WEXITSTATUS(child_status) : -1,
        captured->invalid_size,
        captured->record_count,
        (unsigned long long)counts->entries_observed,
        (unsigned long long)counts->exits_observed,
        (unsigned long long)counts->ring_events_submitted,
        (unsigned long long)counts->ring_reservation_failures,
        (unsigned long long)counts->pending_misses,
        (unsigned long long)counts->pending_update_failures,
        (unsigned long long)counts->address_read_failures,
        (unsigned long long)counts->unsupported_families,
        (unsigned long long)target_cgroup_id,
        (unsigned long long)captured->value.cgroup_id,
        (long)workload_pid,
        captured->value.tgid,
        (unsigned int)expected_port,
        (unsigned int)captured->value.port,
        (long long)captured->value.result
    );
}

int main(int argc, char **argv)
{
    struct ambit_network_connect_calibration_config_v01 config = {0};
    struct ambit_network_connect_calibration_counters_v01 counts;
    struct captured_record captured = {0};
    struct sockaddr_in server_address;
    struct stat workload_result_metadata;
    struct bpf_object *object = NULL;
    struct bpf_link *exit_link = NULL;
    struct bpf_link *entry_link = NULL;
    struct ring_buffer *ring = NULL;
    struct pollfd server_poll;
    const ambit_net_u32 zero = 0U;
    char cgroup_path[4096];
    char port_text[16];
    char *workload_argv[4];
    socklen_t server_address_length = sizeof(server_address);
    int config_fd;
    int counters_fd;
    int events_fd;
    int output_fd = -1;
    int server_fd = -1;
    int accepted_fd = -1;
    int child_status = 0;
    int status = 1;
    int poll_index;
    int workload_gate[2] = {-1, -1};
    pid_t child = -1;
    pid_t workload_pid = -1;
    ambit_net_u64 target_cgroup_id = 0U;
    ambit_net_u16 expected_port;
    const unsigned char expected_address[4] = {127U, 0U, 0U, 1U};

    if (argc != 5 || !absolute_nonroot(argv[1]) || !absolute_nonroot(argv[2])
        || !absolute_nonroot(argv[3]) || !absolute_nonroot(argv[4])) {
        fputs(
            "usage: network-connect-calibration-v01 "
            "BPF_OBJECT WORKLOAD WORKLOAD_RESULT BINARY_OUTPUT\n",
            stderr
        );
        return 64;
    }
    if (geteuid() != 0U) {
        fputs("network-connect-calibration-v01 requires root\n", stderr);
        return 77;
    }
    if (current_cgroup_path(cgroup_path, sizeof(cgroup_path)) != 0
        || cgroup_id_from_path(cgroup_path, &target_cgroup_id) != 0) {
        fputs("cannot establish current cgroup-v2 identity\n", stderr);
        return 70;
    }
    memset(&server_address, 0, sizeof(server_address));
    server_address.sin_family = AF_INET;
    server_address.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    server_fd = socket(AF_INET, SOCK_STREAM | SOCK_CLOEXEC, 0);
    if (server_fd < 0
        || bind(server_fd, (const struct sockaddr *)&server_address,
                sizeof(server_address)) != 0
        || listen(server_fd, 1) != 0
        || getsockname(server_fd, (struct sockaddr *)&server_address,
                       &server_address_length) != 0) {
        fputs("cannot establish private loopback server\n", stderr);
        goto cleanup;
    }
    expected_port = ntohs(server_address.sin_port);
    if (expected_port == 0U
        || snprintf(port_text, sizeof(port_text), "%u", (unsigned int)expected_port)
            <= 0) {
        fputs("cannot freeze loopback server port\n", stderr);
        goto cleanup;
    }
    output_fd = open(argv[4], O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, 0600);
    if (output_fd < 0) {
        fputs("cannot create exclusive binary output\n", stderr);
        goto cleanup;
    }
    object = bpf_object__open_file(argv[1], NULL);
    if (libbpf_get_error(object) != 0) {
        object = NULL;
        fputs("cannot open BPF object\n", stderr);
        goto cleanup;
    }
    if (bpf_object__load(object) != 0) {
        fputs("cannot load BPF object\n", stderr);
        goto cleanup;
    }
    config_fd = map_fd(object, "ambit_net_connect_config");
    counters_fd = map_fd(object, "ambit_net_connect_counts");
    events_fd = map_fd(object, "ambit_net_connect_events");
    if (config_fd < 0 || counters_fd < 0 || events_fd < 0
        || bpf_map_update_elem(config_fd, &zero, &config, BPF_ANY) != 0) {
        fputs("cannot configure BPF object\n", stderr);
        goto cleanup;
    }
    ring = ring_buffer__new(events_fd, capture, &captured, NULL);
    if (libbpf_get_error(ring) != 0) {
        ring = NULL;
        fputs("cannot create ring-buffer reader\n", stderr);
        goto cleanup;
    }
    exit_link = attach_tracepoint(object, "on_sys_exit_connect", "sys_exit_connect");
    if (exit_link == NULL || libbpf_get_error(exit_link) != 0) {
        exit_link = NULL;
        fputs("cannot attach syscall-exit hook\n", stderr);
        goto cleanup;
    }
    entry_link = attach_tracepoint(object, "on_sys_enter_connect", "sys_enter_connect");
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
        char release;

        close(workload_gate[1]);
        close(server_fd);
        if (read(workload_gate[0], &release, 1U) != 1)
            _exit(70);
        close(workload_gate[0]);
        workload_argv[0] = argv[2];
        workload_argv[1] = port_text;
        workload_argv[2] = argv[3];
        workload_argv[3] = NULL;
        execv(argv[2], workload_argv);
        _exit(71);
    }
    workload_pid = child;
    close(workload_gate[0]);
    workload_gate[0] = -1;
    config.abi_version = AMBIT_NETWORK_CONNECT_CALIBRATION_ABI_V01;
    config.target_cgroup_id = target_cgroup_id;
    config.target_tgid = (ambit_net_u32)workload_pid;
    if (bpf_map_update_elem(config_fd, &zero, &config, BPF_ANY) != 0
        || write(workload_gate[1], "R", 1U) != 1) {
        fputs("cannot release calibrated workload\n", stderr);
        goto cleanup;
    }
    close(workload_gate[1]);
    workload_gate[1] = -1;
    server_poll.fd = server_fd;
    server_poll.events = POLLIN;
    server_poll.revents = 0;
    if (poll(&server_poll, 1U, 5000) != 1 || !(server_poll.revents & POLLIN)) {
        fputs("calibration workload did not reach loopback server\n", stderr);
        goto cleanup;
    }
    accepted_fd = accept4(server_fd, NULL, NULL, SOCK_CLOEXEC);
    if (accepted_fd < 0 || waitpid(child, &child_status, 0) != child) {
        fputs("cannot complete calibration workload\n", stderr);
        goto cleanup;
    }
    child = -1;
    for (poll_index = 0; poll_index < 20 && captured.record_count == 0U; ++poll_index) {
        int consumed = ring_buffer__poll(ring, 100);

        if (consumed < 0 && consumed != -EINTR) {
            fputs("ring-buffer polling failed\n", stderr);
            goto cleanup;
        }
    }
    if (aggregate_counters(counters_fd, &counts) != 0) {
        fputs("cannot read calibration counters\n", stderr);
        goto cleanup;
    }
    if (!WIFEXITED(child_status) || WEXITSTATUS(child_status) != 0
        || stat(argv[3], &workload_result_metadata) != 0
        || !S_ISREG(workload_result_metadata.st_mode)
        || workload_result_metadata.st_size <= 0
        || captured.invalid_size || captured.record_count != 1U
        || counts.entries_observed != 1U || counts.exits_observed != 1U
        || counts.ring_events_submitted != 1U
        || counts.ring_reservation_failures != 0U || counts.pending_misses != 0U
        || counts.pending_update_failures != 0U || counts.address_read_failures != 0U
        || counts.unsupported_families != 0U
        || captured.value.cgroup_id != target_cgroup_id
        || captured.value.pid != (ambit_net_u32)workload_pid
        || captured.value.tgid != (ambit_net_u32)workload_pid
        || captured.value.result != 0 || captured.value.result_errno != 0U
        || captured.value.address_family != AF_INET
        || captured.value.port != expected_port
        || memcmp(captured.value.address, expected_address, sizeof(expected_address)) != 0) {
        formula_failure(
            &counts, &captured, target_cgroup_id, workload_pid,
            expected_port, child_status
        );
        goto cleanup;
    }
    if (write_all(output_fd, &captured.value, sizeof(captured.value)) != 0
        || fsync(output_fd) != 0) {
        fputs("cannot preserve calibration record\n", stderr);
        goto cleanup;
    }
    printf(
        "{\"cgroup_id\":%llu,\"entries\":%llu,\"exits\":%llu,"
        "\"port\":%u,\"record_count\":%zu,"
        "\"schema_version\":\"ambit.network-connect-calibration/v0.1\"}\n",
        (unsigned long long)target_cgroup_id,
        (unsigned long long)counts.entries_observed,
        (unsigned long long)counts.exits_observed,
        (unsigned int)expected_port,
        captured.record_count
    );
    status = 0;

cleanup:
    if (child > 0) {
        kill(child, SIGKILL);
        waitpid(child, NULL, 0);
    }
    if (workload_gate[0] >= 0)
        close(workload_gate[0]);
    if (workload_gate[1] >= 0)
        close(workload_gate[1]);
    if (accepted_fd >= 0)
        close(accepted_fd);
    if (server_fd >= 0)
        close(server_fd);
    if (output_fd >= 0 && close(output_fd) != 0)
        status = 1;
    bpf_link__destroy(entry_link);
    bpf_link__destroy(exit_link);
    ring_buffer__free(ring);
    bpf_object__close(object);
    return status;
}
