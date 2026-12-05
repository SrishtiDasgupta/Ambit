#define _POSIX_C_SOURCE 200809L

#include "../collector_record_output_v01.h"
#ifdef AMBIT_DELIVERY_BATCH_V01
#include "../collector_delivery_batch_v01.h"
#endif


#include <bpf/bpf.h>
#include <bpf/libbpf.h>
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#include "network_dns_dynamic_abi_v02.h"

struct capture {
#ifdef AMBIT_DELIVERY_BATCH_V01
    struct ambit_delivery_batch_v01 delivery;
#endif

    int descriptor;
    uint64_t received, rejected, written, write_failures;
};
static volatile sig_atomic_t stopping;

static void stop_handler(int number)
{
    (void)number;
    stopping = 1;
}

static int number(const char *text, uint64_t maximum, uint64_t *value)
{
    char *end;
    unsigned long long parsed;
    if (text[0] < '0' || text[0] > '9')
        return -1;
    errno = 0;
    parsed = strtoull(text, &end, 10);
    if (errno || *end || !parsed || parsed > maximum)
        return -1;
    *value = (uint64_t)parsed;
    return 0;
}

static int write_all(int descriptor, const void *data, size_t size)
{
    const unsigned char *bytes = data;
    while (size) {
        ssize_t count = write(descriptor, bytes, size);
        if (count < 0 && errno == EINTR)
            continue;
        if (count <= 0)
            return -1;
        bytes += count;
        size -= (size_t)count;
    }
    return 0;
}

static int receive_record(void *context, void *data, size_t size)
{
    struct capture *capture = context;
    const struct ambit_dns2_record *record = data;
    capture->received++;
    if (size != sizeof(*record) || record->abi_version != 2U || record->record_size != size
        || (record->record_type != AMBIT_DNS2_QUERY_RESPONSE && record->record_type != AMBIT_DNS2_FAILED_SEND
            && record->record_type != AMBIT_DNS2_WIRE_QUERY)
        || !record->socket_cookie || !record->pid || !record->tgid || !record->cgroup_id
        || !record->task_start_boot_ns || !record->process_start_boot_ns
        || !record->network_namespace_inode || !record->comm_length || record->comm_length > 16U
        || record->query_payload_length < 12U || record->query_payload_length > AMBIT_DNS2_PAYLOAD_BYTES
        || record->response_payload_length > AMBIT_DNS2_PAYLOAD_BYTES
        || record->query_payload_truncated > 1U || record->response_payload_truncated > 1U
        || record->reserved16[0] || record->reserved16[1]) {
        capture->rejected++;
        return 0;
    }
#ifdef AMBIT_DELIVERY_BATCH_V01
    if (ambit_delivery_append(&capture->delivery, data, size, ambit_delivery_fd, &capture->descriptor) != 0) {
#else
    if (write_all(capture->descriptor, data, size) != 0) {
#endif
        capture->write_failures++;
        stopping = 1;
    } else
        capture->written++;
    return 0;
}

static int sum_counts(int descriptor, struct ambit_dns2_counters *total)
{
    const uint32_t zero = 0;
    int cpus = libbpf_num_possible_cpus(), index;
    struct ambit_dns2_counters *values;
    if (cpus < 1)
        return -1;
    values = calloc((size_t)cpus, sizeof(*values));
    if (values == NULL)
        return -1;
    if (bpf_map_lookup_elem(descriptor, &zero, values) != 0) {
        free(values);
        return -1;
    }
    memset(total, 0, sizeof(*total));
    for (index = 0; index < cpus; index++) {
#define AMBIT_DNS2_ADD(name) total->name += values[index].name;
        AMBIT_DNS2_COUNTERS(AMBIT_DNS2_ADD)
#undef AMBIT_DNS2_ADD
    }
    free(values);
    return 0;
}

static int pending_count(int descriptor, uint64_t *total)
{
    /* Every admitted key is at most 16 bytes. Count only after all hooks detach. */
    unsigned char key[16], next[16];
    int result;
    *total = 0;
    result = bpf_map_get_next_key(descriptor, NULL, next);
    while (result == 0) {
        if (++*total > 4096U)
            return -1;
        memcpy(key, next, sizeof(key));
        result = bpf_map_get_next_key(descriptor, key, next);
    }
    return errno == ENOENT ? 0 : -1;
}

struct value {
    const char *name;
    uint64_t value;
    const char *text;
};

static int compare_values(const void *left, const void *right)
{
    const struct value *a = left, *b = right;
    return strcmp(a->name, b->name);
}

static int write_terminal(const char *path, const struct ambit_dns2_counters *counter,
    const struct capture *capture, uint64_t queries, uint64_t callers, uint64_t calls, bool clean)
{
    size_t index;
    int descriptor = open(path, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, 0400);
    FILE *stream;
    struct value values[] = {
#define AMBIT_DNS2_VALUE(name) {#name, counter->name, NULL},
        AMBIT_DNS2_COUNTERS(AMBIT_DNS2_VALUE)
#undef AMBIT_DNS2_VALUE
        {"pending_queries", queries, NULL}, {"pending_callers", callers, NULL}, {"pending_calls", calls, NULL},
        {"abi_records_rejected", capture->rejected, NULL}, {"events_written", capture->written, NULL},
        {"userspace_events_received", capture->received, NULL}, {"userspace_write_failures", capture->write_failures, NULL},
        {"runtime_status", clean ? 0U : 12U, NULL}, {"disposition", 0U, clean ? "clean" : "detected-incomplete"},
        {"schema_version", 0U, "ambit.network-dns-dynamic-terminal/v0.2"}
    };
    const size_t size = sizeof(values) / sizeof(values[0]);
    if (descriptor < 0)
        return -1;
    stream = fdopen(descriptor, "w");
    if (stream == NULL) {
        close(descriptor);
        return -1;
    }
    qsort(values, size, sizeof(values[0]), compare_values);
    if (fputc('{', stream) == EOF)
        goto fail;
    for (index = 0; index < size; index++) {
        if ((index && fputc(',', stream) == EOF)
            || fprintf(stream, "\"%s\":", values[index].name) < 0)
            goto fail;
        if (values[index].text != NULL) {
            if (fprintf(stream, "\"%s\"", values[index].text) < 0)
                goto fail;
        } else if (fprintf(stream, "%" PRIu64, values[index].value) < 0)
            goto fail;
    }
    if (fputs("}\n", stream) == EOF || fflush(stream) != 0 || fsync(descriptor) != 0)
        goto fail;
    return fclose(stream) == 0 ? 0 : -1;
fail:
    fclose(stream);
    return -1;
}

int main(int argc, char **argv)
{
    const char *program_names[] = {"dns2_send_enter", "dns2_send_exit", "dns2_inet_enter", "dns2_inet_exit",
        "dns2_inet6_enter", "dns2_inet6_exit", "dns2_query", "dns2_response"};
    struct bpf_link *links[8] = {NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL};
    struct bpf_object *object = NULL;
    struct ring_buffer *ring = NULL;
    struct ambit_dns2_config config = {0};
    struct ambit_dns2_counters counter = {0};
    struct capture capture = {.descriptor = -1};
    struct sigaction action = {0};
    struct stat metadata;
    uint64_t cgroup_id, port, ready, queries, callers, calls;
    uint32_t zero = 0;
    int group = -1, config_fd, scope_fd, counters_fd, status = 65;
    int record_output_fd;
    size_t index;
    bool clean;
    if (ambit_record_output_option_v01(&argc, argv, &record_output_fd) != 0)
        return 64;
    if (argc != 9 || geteuid() != 0U || argv[1][0] != '/' || argv[2][0] != '/'
        || argv[6][0] != '/' || argv[7][0] != '/'
        || number(argv[3], UINT64_MAX, &cgroup_id) != 0
        || number(argv[5], 65535, &port) != 0 || number(argv[8], INT32_MAX, &ready) != 0 || ready < 3U
        || (strcmp(argv[4], "exact") != 0 && strcmp(argv[4], "target-and-descendants") != 0)) {
        fputs("usage: collector BPF CGROUP CGROUP_ID SCOPE PORT RAW TERMINAL READY_FD [--record-output-fd FD]\n", stderr);
        return 64;
    }
    config.abi_version = 2;
    config.target_cgroup_id = cgroup_id;
    config.scope_match = strcmp(argv[4], "exact") == 0 ? AMBIT_DNS2_EXACT : AMBIT_DNS2_DESCENDANTS;
    config.server_port = (uint16_t)port;
    group = open(argv[2], O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW);
    if (group < 0 || fstat(group, &metadata) != 0 || (uint64_t)metadata.st_ino != cgroup_id)
        goto cleanup;
    capture.descriptor = record_output_fd != 0
        ? ambit_record_output_pipe_v01(record_output_fd, (int)ready)
        : open(argv[6], O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, 0400);
    if (capture.descriptor < 0)
        goto cleanup;
    object = bpf_object__open_file(argv[1], NULL);
    if (libbpf_get_error(object) != 0) {
        object = NULL;
        goto cleanup;
    }
    if (bpf_object__load(object) != 0)
        goto cleanup;
    config_fd = bpf_object__find_map_fd_by_name(object, "dns2_config");
    scope_fd = bpf_object__find_map_fd_by_name(object, "dns2_scope");
    counters_fd = bpf_object__find_map_fd_by_name(object, "dns2_counts");
    if (config_fd < 0 || scope_fd < 0 || counters_fd < 0
        || bpf_map_update_elem(config_fd, &zero, &config, BPF_ANY) != 0
        || bpf_map_update_elem(scope_fd, &zero, &group, BPF_ANY) != 0)
        goto cleanup;
    for (index = 0; index < 8; index++) {
        struct bpf_program *program = bpf_object__find_program_by_name(object, program_names[index]);
        if (program == NULL)
            goto cleanup;
        links[index] = index < 6 ? bpf_program__attach(program) : bpf_program__attach_cgroup(program, group);
        if (libbpf_get_error(links[index]) != 0) {
            links[index] = NULL;
            goto cleanup;
        }
    }
    ring = ring_buffer__new(bpf_object__find_map_fd_by_name(object, "dns2_events"), receive_record, &capture, NULL);
    if (libbpf_get_error(ring) != 0) {
        ring = NULL;
        goto cleanup;
    }
    action.sa_handler = stop_handler;
    sigemptyset(&action.sa_mask);
    if (sigaction(SIGTERM, &action, NULL) != 0 || sigaction(SIGINT, &action, NULL) != 0
        || write_all((int)ready, "1", 1) != 0 || close((int)ready) != 0)
        goto cleanup;
    while (!stopping) {
#ifdef AMBIT_DELIVERY_BATCH_V01
        int result = ring_buffer__poll(ring, ambit_delivery_wait(&capture.delivery, 25));
        if (ambit_delivery_tick(&capture.delivery, ambit_delivery_fd, &capture.descriptor) != 0)
            stopping = 1;
#else
        int result = ring_buffer__poll(ring, 25);
#endif
        if (result < 0 && result != -EINTR)
            goto cleanup;
    }
    for (index = 0; index < 8; index++) {
        bpf_link__destroy(links[index]);
        links[index] = NULL;
    }
    for (;;) {
        int result = ring_buffer__poll(ring, 0);
        if (result == -EINTR)
            continue;
        if (result < 0)
            goto cleanup;
        if (result == 0)
            break;
    }
#ifdef AMBIT_DELIVERY_BATCH_V01
    if (ambit_delivery_flush(&capture.delivery, ambit_delivery_fd, &capture.descriptor) < 0)
        capture.write_failures = capture.write_failures ? capture.write_failures : 1U;
    capture.written = capture.delivery.written / sizeof(struct ambit_dns2_record);
    ambit_delivery_report(&capture.delivery);
#endif
    if (ambit_record_output_sync_v01(capture.descriptor, record_output_fd != 0) != 0
        || sum_counts(counters_fd, &counter) != 0
        || pending_count(bpf_object__find_map_fd_by_name(object, "dns2_pending"), &queries) != 0
        || pending_count(bpf_object__find_map_fd_by_name(object, "dns2_callers"), &callers) != 0
        || pending_count(bpf_object__find_map_fd_by_name(object, "dns2_calls"), &calls) != 0)
        goto cleanup;
    clean = !queries && !callers && !calls && !counter.sender_witness_misses && !counter.sender_witness_conflicts
        && !counter.sender_payload_mismatches && !counter.unsupported_topology && !counter.identity_read_failures
        && !counter.ring_reservation_failures && !counter.pending_misses && !counter.pending_update_failures
        && !capture.rejected && !capture.write_failures
        && counter.sender_calls_observed == counter.sender_witnesses_created
        && counter.sender_calls_observed == counter.queries_observed + counter.sender_calls_failed
        && counter.queries_observed == counter.responses_observed
        && counter.queries_observed + counter.responses_observed + counter.sender_calls_failed == counter.ring_events_submitted
        && counter.ring_events_submitted == capture.received && capture.received == capture.written;
    if (write_terminal(argv[7], &counter, &capture, queries, callers, calls, clean) != 0)
        goto cleanup;
    status = clean ? 0 : 1;
cleanup:
    for (index = 0; index < 8; index++)
        bpf_link__destroy(links[index]);
    ring_buffer__free(ring);
    bpf_object__close(object);
    if (capture.descriptor >= 0)
        close(capture.descriptor);
    if (group >= 0)
        close(group);
    return status;
}
