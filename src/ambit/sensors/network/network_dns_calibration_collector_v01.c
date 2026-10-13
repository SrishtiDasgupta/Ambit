#define _POSIX_C_SOURCE 200809L

#include <bpf/bpf.h>
#include <bpf/libbpf.h>

#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "network_dns_calibration_abi_v01.h"

struct capture_state {
    int raw_fd;
    uint64_t received;
    uint64_t rejected;
    uint64_t written;
    uint64_t write_failures;
};

static volatile sig_atomic_t stopping;

static void stop_handler(int signal_number)
{
    (void)signal_number;
    stopping = 1;
}

static int parse_port(const char *text, uint16_t *result)
{
    char *end = NULL;
    unsigned long value;

    errno = 0;
    value = strtoul(text, &end, 10);
    if (errno != 0 || end == text || *end != '\0' || value < 1UL
        || value > 65535UL)
        return -1;
    *result = (uint16_t)value;
    return 0;
}

static int parse_u32(const char *text, uint32_t *result)
{
    char *end = NULL;
    unsigned long value;

    errno = 0;
    value = strtoul(text, &end, 10);
    if (errno != 0 || end == text || *end != '\0' || value < 1UL
        || value > UINT32_MAX)
        return -1;
    *result = (uint32_t)value;
    return 0;
}

static int parse_identity_u32(const char *text, uint32_t *result)
{
    char *end = NULL;
    unsigned long value;

    errno = 0;
    value = strtoul(text, &end, 10);
    if (errno != 0 || end == text || *end != '\0' || value > UINT32_MAX)
        return -1;
    *result = (uint32_t)value;
    return 0;
}

static int parse_u64(const char *text, uint64_t *result)
{
    char *end = NULL;
    unsigned long long value;

    errno = 0;
    value = strtoull(text, &end, 10);
    if (errno != 0 || end == text || *end != '\0' || value == 0ULL)
        return -1;
    *result = (uint64_t)value;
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

static int valid_record(
    const struct ambit_network_dns_record_v01 *record,
    size_t size)
{
    return size == sizeof(*record)
        && record->abi_version == AMBIT_NETWORK_DNS_ABI_V01
        && record->record_type == AMBIT_NETWORK_DNS_RECORD_V01
        && record->record_size == sizeof(*record)
        && record->query_boot_ns > 0U
        && record->response_boot_ns >= record->query_boot_ns
        && record->cgroup_id > 0U
        && record->network_namespace_inode > 0U
        && record->pid > 0U && record->tgid > 0U
        && record->query_payload_length >= 12U
        && record->query_payload_length <= AMBIT_NETWORK_DNS_PAYLOAD_BYTES_V01
        && record->response_payload_length >= 12U
        && record->response_payload_length <= AMBIT_NETWORK_DNS_PAYLOAD_BYTES_V01
        && record->query_payload_truncated <= 1U
        && record->response_payload_truncated <= 1U
        && record->comm_length > 0U
        && record->comm_length <= AMBIT_NETWORK_DNS_COMM_BYTES_V01
        && record->reserved16[0] == 0U
        && record->reserved16[1] == 0U
        && record->reserved16[2] == 0U;
}

static int receive_event(void *context, void *data, size_t size)
{
    struct capture_state *state = context;
    const struct ambit_network_dns_record_v01 *record = data;

    state->received++;
    if (!valid_record(record, size)) {
        state->rejected++;
        return 0;
    }
    if (write_all(state->raw_fd, record, sizeof(*record)) != 0) {
        state->write_failures++;
        stopping = 1;
        return 0;
    }
    state->written++;
    return 0;
}

static int sum_counters(
    int map_fd,
    struct ambit_network_dns_counters_v01 *total)
{
    const uint32_t zero = 0U;
    const int cpu_count = libbpf_num_possible_cpus();
    struct ambit_network_dns_counters_v01 *values;
    int cpu;

    if (cpu_count < 1)
        return -1;
    values = calloc((size_t)cpu_count, sizeof(*values));
    if (values == NULL)
        return -1;
    if (bpf_map_lookup_elem(map_fd, &zero, values) != 0) {
        free(values);
        return -1;
    }
    memset(total, 0, sizeof(*total));
    for (cpu = 0; cpu < cpu_count; ++cpu) {
        total->queries_observed += values[cpu].queries_observed;
        total->responses_observed += values[cpu].responses_observed;
        total->ring_events_submitted += values[cpu].ring_events_submitted;
        total->ring_reservation_failures += values[cpu].ring_reservation_failures;
        total->pending_misses += values[cpu].pending_misses;
        total->pending_update_failures += values[cpu].pending_update_failures;
    }
    free(values);
    return 0;
}

static uint64_t pending_count(int map_fd)
{
    uint32_t current;
    uint32_t next;
    uint64_t count = 0U;

    if (bpf_map_get_next_key(map_fd, NULL, &next) != 0)
        return 0U;
    do {
        count++;
        current = next;
    } while (bpf_map_get_next_key(map_fd, &current, &next) == 0);
    return count;
}

static int write_terminal(
    const char *path,
    const struct ambit_network_dns_counters_v01 *counter,
    const struct capture_state *capture,
    uint64_t pending,
    bool clean)
{
    int descriptor = open(path, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0400);
    int result;

    if (descriptor < 0)
        return -1;
    result = dprintf(descriptor,
        "{\"abi_records_rejected\":%llu,\"disposition\":\"%s\","
        "\"events_written\":%llu,\"pending_misses\":%llu,"
        "\"pending_queries\":%llu,\"pending_update_failures\":%llu,"
        "\"queries_observed\":%llu,\"responses_observed\":%llu,"
        "\"ring_events_submitted\":%llu,\"ring_reservation_failures\":%llu,"
        "\"runtime_status\":%d,"
        "\"schema_version\":\"ambit.network-dns-collector-terminal/v0.1\","
        "\"userspace_events_received\":%llu,\"userspace_write_failures\":%llu}\n",
        (unsigned long long)capture->rejected,
        clean ? "clean" : "detected-incomplete",
        (unsigned long long)capture->written,
        (unsigned long long)counter->pending_misses,
        (unsigned long long)pending,
        (unsigned long long)counter->pending_update_failures,
        (unsigned long long)counter->queries_observed,
        (unsigned long long)counter->responses_observed,
        (unsigned long long)counter->ring_events_submitted,
        (unsigned long long)counter->ring_reservation_failures,
        clean ? 0 : 12,
        (unsigned long long)capture->received,
        (unsigned long long)capture->write_failures);
    if (result < 0 || fsync(descriptor) != 0 || close(descriptor) != 0)
        return -1;
    return 0;
}

int main(int argc, char **argv)
{
    struct ambit_network_dns_config_v01 config = {0};
    struct ambit_network_dns_counters_v01 counter = {0};
    struct capture_state capture = {0};
    struct bpf_object *object = NULL;
    struct bpf_program *egress_program;
    struct bpf_program *ingress_program;
    struct bpf_link *egress_link = NULL;
    struct bpf_link *ingress_link = NULL;
    struct ring_buffer *ring = NULL;
    struct sigaction action = {0};
    uint64_t pending;
    uint32_t zero = 0U;
    int cgroup_fd = -1;
    int config_fd;
    int counters_fd;
    int pending_fd;
    int events_fd;
    int status = 1;
    bool clean;

    if (argc != 13 || geteuid() != 0U || argv[1][0] != '/'
        || argv[2][0] != '/' || argv[3][0] != '/' || argv[4][0] != '/'
        || parse_port(argv[5], &config.server_port) != 0
        || parse_u32(argv[6], &config.subject_pid) != 0
        || parse_u32(argv[7], &config.subject_tgid) != 0
        || parse_identity_u32(argv[8], &config.subject_uid) != 0
        || parse_identity_u32(argv[9], &config.subject_gid) != 0
        || argv[10][0] == '\0'
        || strlen(argv[10]) > AMBIT_NETWORK_DNS_COMM_BYTES_V01
        || parse_u64(argv[11], &config.target_cgroup_id) != 0
        || parse_u64(argv[12], &config.network_namespace_inode) != 0) {
        fputs("usage: collector BPF CGROUP RAW TERMINAL PORT PID TGID UID GID COMM CGROUP_ID NETNS_INODE\n", stderr);
        return 64;
    }
    config.abi_version = AMBIT_NETWORK_DNS_ABI_V01;
    config.subject_comm_length = (uint16_t)strlen(argv[10]);
    memcpy(config.subject_comm, argv[10], config.subject_comm_length);
    capture.raw_fd = open(argv[3], O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0400);
    cgroup_fd = open(argv[2], O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW);
    if (capture.raw_fd < 0 || cgroup_fd < 0)
        goto cleanup;
    object = bpf_object__open_file(argv[1], NULL);
    if (libbpf_get_error(object) != 0)
        goto cleanup;
    egress_program = bpf_object__find_program_by_name(
        object, "ambit_dns_query_egress_v01");
    ingress_program = bpf_object__find_program_by_name(
        object, "ambit_dns_response_ingress_v01");
    if (egress_program == NULL || ingress_program == NULL
        || bpf_object__load(object) != 0)
        goto cleanup;
    config_fd = bpf_object__find_map_fd_by_name(object, "ambit_dns_config_v01");
    counters_fd = bpf_object__find_map_fd_by_name(object, "ambit_dns_counters_v01");
    pending_fd = bpf_object__find_map_fd_by_name(object, "ambit_dns_pending_v01");
    events_fd = bpf_object__find_map_fd_by_name(object, "ambit_dns_events_v01");
    if (config_fd < 0 || counters_fd < 0 || pending_fd < 0 || events_fd < 0
        || bpf_map_update_elem(config_fd, &zero, &config, BPF_ANY) != 0)
        goto cleanup;
    egress_link = bpf_program__attach_cgroup(egress_program, cgroup_fd);
    ingress_link = bpf_program__attach_cgroup(ingress_program, cgroup_fd);
    if (libbpf_get_error(egress_link) != 0
        || libbpf_get_error(ingress_link) != 0)
        goto cleanup;
    ring = ring_buffer__new(events_fd, receive_event, &capture, NULL);
    if (libbpf_get_error(ring) != 0)
        goto cleanup;
    action.sa_handler = stop_handler;
    sigemptyset(&action.sa_mask);
    if (sigaction(SIGINT, &action, NULL) != 0
        || sigaction(SIGTERM, &action, NULL) != 0)
        goto cleanup;
    if (fputs("{\"ready\":true}\n", stdout) == EOF || fflush(stdout) != 0)
        goto cleanup;
    while (!stopping) {
        int poll_result = ring_buffer__poll(ring, 100);
        if (poll_result < 0 && poll_result != -EINTR)
            goto cleanup;
    }
    while (ring_buffer__poll(ring, 0) > 0) {
    }
    if (fsync(capture.raw_fd) != 0
        || sum_counters(counters_fd, &counter) != 0)
        goto cleanup;
    pending = pending_count(pending_fd);
    clean = counter.queries_observed == counter.responses_observed
        && counter.responses_observed == counter.ring_events_submitted
        && counter.ring_events_submitted == capture.received
        && capture.received == capture.written
        && counter.ring_reservation_failures == 0U
        && counter.pending_misses == 0U
        && counter.pending_update_failures == 0U
        && capture.rejected == 0U && capture.write_failures == 0U
        && pending == 0U;
    if (write_terminal(argv[4], &counter, &capture, pending, clean) != 0)
        goto cleanup;
    status = clean ? 0 : 1;

cleanup:
    ring_buffer__free(ring);
    if (ingress_link != NULL && libbpf_get_error(ingress_link) == 0)
        bpf_link__destroy(ingress_link);
    if (egress_link != NULL && libbpf_get_error(egress_link) == 0)
        bpf_link__destroy(egress_link);
    bpf_object__close(object);
    if (cgroup_fd >= 0)
        close(cgroup_fd);
    if (capture.raw_fd >= 0)
        close(capture.raw_fd);
    return status;
}
