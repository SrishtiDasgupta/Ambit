#define _GNU_SOURCE

#include "filesystem_runtime_v01.h"

#include <bpf/bpf.h>
#include <bpf/libbpf.h>

#include <fcntl.h>
#include <errno.h>
#include <linux/magic.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/statfs.h>
#include <time.h>
#include <unistd.h>

#define AMBIT_FILESYSTEM_CGROUP_HANDLE_BYTES 8U

static void reset_state(struct ambit_filesystem_runtime_v01 *state)
{
    memset(state, 0, sizeof(*state));
    state->target_cgroup_fd = -1;
    state->config_map_fd = -1;
    state->counters_map_fd = -1;
    state->pending_map_fd = -1;
}

static int canonical_nonroot_path(const char *value)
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

static int valid_config(const struct ambit_filesystem_runtime_config_v01 *config)
{
    return config != NULL && config->object_path != NULL
        && config->object_path[0] != '\0'
        && canonical_nonroot_path(config->target_cgroup_path)
        && config->target_cgroup_id != 0U
        && (config->scope_match == AMBIT_FILESYSTEM_SCOPE_EXACT_V01
            || config->scope_match
                == AMBIT_FILESYSTEM_SCOPE_TARGET_AND_DESCENDANTS_V01)
        && config->ring_buffer_capacity_bytes >= 4096U
        && (config->ring_buffer_capacity_bytes
            & (config->ring_buffer_capacity_bytes - 1U)) == 0U
        && config->record != NULL;
}

static int opened_cgroup_id(int descriptor, ambit_fs_u64 *result)
{
    struct file_handle *handle;
    struct statfs filesystem;
    int mount_id = 0;
    int status;

    if (
        descriptor < 0 || result == NULL
        || fstatfs(descriptor, &filesystem) != 0
        || (unsigned long)filesystem.f_type != (unsigned long)CGROUP2_SUPER_MAGIC
    )
        return -1;
    handle = calloc(1U, sizeof(*handle) + AMBIT_FILESYSTEM_CGROUP_HANDLE_BYTES);
    if (handle == NULL)
        return -1;
    handle->handle_bytes = AMBIT_FILESYSTEM_CGROUP_HANDLE_BYTES;
    status = name_to_handle_at(descriptor, "", handle, &mount_id, AT_EMPTY_PATH);
    if (status != 0 || handle->handle_bytes != AMBIT_FILESYSTEM_CGROUP_HANDLE_BYTES) {
        free(handle);
        return -1;
    }
    memcpy(result, handle->f_handle, sizeof(*result));
    free(handle);
    return *result == 0U ? -1 : 0;
}

static void release_runtime(struct ambit_filesystem_runtime_v01 *state)
{
    size_t index;

    for (index = 0U; index < sizeof(state->links) / sizeof(state->links[0]); ++index) {
        if (state->links[index] != NULL)
            bpf_link__destroy(state->links[index]);
    }
    if (state->ring != NULL)
        ring_buffer__free(state->ring);
    if (state->target_cgroup_fd >= 0)
        close(state->target_cgroup_fd);
    ambit_filesystem_bpf_unload_v01(&state->load);
    reset_state(state);
}

static int dispatch_record(void *opaque, void *data, size_t size)
{
    struct ambit_filesystem_runtime_v01 *state = opaque;

    state->userspace_events_received++;
    if (state->record(state->record_context, data, size) != 0) {
        state->callback_failed = 1;
        return 1;
    }
    return 0;
}

static int map_fd(struct bpf_object *object, const char *name)
{
    struct bpf_map *map = bpf_object__find_map_by_name(object, name);
    return map == NULL ? -1 : bpf_map__fd(map);
}

static struct bpf_link *attach_tracepoint(
    struct bpf_object *object,
    const char *program_name,
    const char *tracepoint_name
)
{
    struct bpf_program *program =
        bpf_object__find_program_by_name(object, program_name);
    return program == NULL ? NULL
        : bpf_program__attach_tracepoint(program, "syscalls", tracepoint_name);
}

static int add_counter(ambit_fs_u64 *target, ambit_fs_u64 value)
{
    if (UINT64_MAX - *target < value)
        return -1;
    *target += value;
    return 0;
}

static int aggregate_counters(
    int descriptor,
    struct ambit_filesystem_kernel_counters_v01 *result
)
{
    struct ambit_filesystem_kernel_counters_v01 *per_cpu;
    int possible_cpus;
    int index;
    const ambit_fs_u32 key = 0U;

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
        if (
            add_counter(&result->syscall_entries_observed,
                per_cpu[index].syscall_entries_observed) != 0
            || add_counter(&result->objects_enriched,
                per_cpu[index].objects_enriched) != 0
            || add_counter(&result->syscall_exits_observed,
                per_cpu[index].syscall_exits_observed) != 0
            || add_counter(&result->kernel_operations_observed,
                per_cpu[index].kernel_operations_observed) != 0
            || add_counter(&result->ring_events_submitted,
                per_cpu[index].ring_events_submitted) != 0
            || add_counter(&result->ring_reservation_failures,
                per_cpu[index].ring_reservation_failures) != 0
            || add_counter(&result->pending_misses,
                per_cpu[index].pending_misses) != 0
            || add_counter(&result->pending_update_failures,
                per_cpu[index].pending_update_failures) != 0
            || add_counter(&result->unadmitted_exits,
                per_cpu[index].unadmitted_exits) != 0
        ) {
            free(per_cpu);
            return -1;
        }
    }
    free(per_cpu);
    return 0;
}

enum ambit_filesystem_runtime_status_v01 ambit_filesystem_runtime_start_v01(
    const struct ambit_filesystem_runtime_config_v01 *config,
    struct ambit_filesystem_runtime_v01 *state
)
{
    const ambit_fs_u32 key = 0U;
    struct ambit_filesystem_config_v01 kernel_config;
    struct bpf_object *object;
    struct bpf_program *fentry_program;
    struct bpf_program *kernel_path_program;
    ambit_fs_u64 opened_id = 0U;
    int events_map_fd;
    int scope_map_fd;
    enum ambit_filesystem_bpf_load_status_v01 load_status;

    if (state != NULL)
        reset_state(state);
    if (config == NULL || state == NULL)
        return AMBIT_FILESYSTEM_RUNTIME_NULL_ARGUMENT;
    if (!valid_config(config))
        return AMBIT_FILESYSTEM_RUNTIME_CONFIGURATION;
    if (geteuid() != 0U)
        return AMBIT_FILESYSTEM_RUNTIME_PRIVILEGE;
    state->target_cgroup_fd = open(
        config->target_cgroup_path,
        O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW
    );
    if (
        state->target_cgroup_fd < 0
        || opened_cgroup_id(state->target_cgroup_fd, &opened_id) != 0
        || opened_id != config->target_cgroup_id
    ) {
        release_runtime(state);
        return AMBIT_FILESYSTEM_RUNTIME_CGROUP;
    }
    load_status = ambit_filesystem_bpf_load_v01(
        config->object_path, config->ring_buffer_capacity_bytes, &state->load
    );
    if (load_status != AMBIT_FILESYSTEM_BPF_LOAD_OK) {
        release_runtime(state);
        return load_status == AMBIT_FILESYSTEM_BPF_LOAD_PRIVILEGE
            ? AMBIT_FILESYSTEM_RUNTIME_PRIVILEGE : AMBIT_FILESYSTEM_RUNTIME_LOAD;
    }
    object = state->load.object;
    state->config_map_fd = map_fd(object, "ambit_config");
    state->counters_map_fd = map_fd(object, "ambit_counts");
    state->pending_map_fd = map_fd(object, "ambit_pending_entry");
    events_map_fd = map_fd(object, "ambit_events");
    scope_map_fd = map_fd(object, "ambit_scope");
    if (
        state->config_map_fd < 0 || state->counters_map_fd < 0
        || state->pending_map_fd < 0 || events_map_fd < 0 || scope_map_fd < 0
    ) {
        release_runtime(state);
        return AMBIT_FILESYSTEM_RUNTIME_OBJECT;
    }
    if (bpf_map_update_elem(
        scope_map_fd, &key, &state->target_cgroup_fd, BPF_ANY
    ) != 0) {
        release_runtime(state);
        return AMBIT_FILESYSTEM_RUNTIME_MAP;
    }
    state->record = config->record;
    state->record_context = config->record_context;
    state->ring = ring_buffer__new(events_map_fd, dispatch_record, state, NULL);
    if (libbpf_get_error(state->ring) != 0) {
        state->ring = NULL;
        release_runtime(state);
        return AMBIT_FILESYSTEM_RUNTIME_RING;
    }
    state->links[0] = attach_tracepoint(
        object, "on_sys_enter_openat", "sys_enter_openat"
    );
    fentry_program = bpf_object__find_program_by_name(
        object, "on_security_file_open"
    );
    state->links[1] = fentry_program == NULL
        ? NULL : bpf_program__attach(fentry_program);
    state->links[2] = attach_tracepoint(
        object, "on_sys_exit_openat", "sys_exit_openat"
    );
    kernel_path_program = bpf_object__find_program_by_name(object, "on_kernel_open_path");
    if (kernel_path_program != NULL)
        state->links[3] = bpf_program__attach(kernel_path_program);
    if (
        state->links[0] == NULL || libbpf_get_error(state->links[0]) != 0
        || state->links[1] == NULL || libbpf_get_error(state->links[1]) != 0
        || state->links[2] == NULL || libbpf_get_error(state->links[2]) != 0
        || (kernel_path_program != NULL
            && (state->links[3] == NULL || libbpf_get_error(state->links[3]) != 0))
    ) {
        size_t index;
        for (index = 0U; index < sizeof(state->links) / sizeof(state->links[0]); ++index) {
            if (state->links[index] != NULL
                && libbpf_get_error(state->links[index]) != 0)
                state->links[index] = NULL;
        }
        release_runtime(state);
        return AMBIT_FILESYSTEM_RUNTIME_ATTACH;
    }
    memset(&kernel_config, 0, sizeof(kernel_config));
    kernel_config.target_cgroup_id = config->target_cgroup_id;
    kernel_config.scope_match = config->scope_match;
    if (bpf_map_update_elem(
        state->config_map_fd, &key, &kernel_config, BPF_ANY
    ) != 0) {
        release_runtime(state);
        return AMBIT_FILESYSTEM_RUNTIME_MAP;
    }
    state->active = 1;
    return AMBIT_FILESYSTEM_RUNTIME_OK;
}

enum ambit_filesystem_runtime_status_v01 ambit_filesystem_runtime_poll_v01(
    struct ambit_filesystem_runtime_v01 *state,
    int timeout_milliseconds
)
{
    int result;

    if (state == NULL)
        return AMBIT_FILESYSTEM_RUNTIME_NULL_ARGUMENT;
    if (!state->active || timeout_milliseconds < 0)
        return AMBIT_FILESYSTEM_RUNTIME_STATE;
    result = ring_buffer__poll(state->ring, timeout_milliseconds);
    if (state->callback_failed)
        return AMBIT_FILESYSTEM_RUNTIME_CALLBACK;
    if (result == -EINTR)
        return AMBIT_FILESYSTEM_RUNTIME_OK;
    return result < 0 ? AMBIT_FILESYSTEM_RUNTIME_POLL
        : AMBIT_FILESYSTEM_RUNTIME_OK;
}

static int pending_operations(struct ambit_filesystem_runtime_v01 *state)
{
    ambit_fs_u32 next;
    if (bpf_map_get_next_key(state->pending_map_fd, NULL, &next) == 0)
        return 1;
    return errno == ENOENT ? 0 : -1;
}

static enum ambit_filesystem_runtime_status_v01 drain_admitted_calls(
    struct ambit_filesystem_runtime_v01 *state
)
{
    struct timespec start, now;
    int pending, polled;
    if (state->callback_failed)
        return AMBIT_FILESYSTEM_RUNTIME_CALLBACK;
    if (clock_gettime(CLOCK_MONOTONIC, &start) != 0)
        return AMBIT_FILESYSTEM_RUNTIME_CLOCK;
    for (;;) {
        pending = pending_operations(state);
        if (pending < 0)
            return AMBIT_FILESYSTEM_RUNTIME_MAP;
        if (pending == 0)
            return AMBIT_FILESYSTEM_RUNTIME_OK;
        if (clock_gettime(CLOCK_MONOTONIC, &now) != 0)
            return AMBIT_FILESYSTEM_RUNTIME_CLOCK;
        if (now.tv_sec - start.tv_sec > 2
            || (now.tv_sec - start.tv_sec == 2 && now.tv_nsec >= start.tv_nsec))
            return AMBIT_FILESYSTEM_RUNTIME_PENDING;
        polled = ring_buffer__poll(state->ring, 20);
        if (state->callback_failed)
            return AMBIT_FILESYSTEM_RUNTIME_CALLBACK;
        if (polled < 0 && polled != -EINTR)
            return AMBIT_FILESYSTEM_RUNTIME_POLL;
    }
}

enum ambit_filesystem_runtime_status_v01 ambit_filesystem_runtime_stop_v01(
    struct ambit_filesystem_runtime_v01 *state,
    struct ambit_filesystem_runtime_result_v01 *result
)
{
    enum ambit_filesystem_runtime_status_v01 status = AMBIT_FILESYSTEM_RUNTIME_OK;
    enum ambit_filesystem_runtime_status_v01 drained;
    size_t index;
    int consumed;

    if (state == NULL || result == NULL)
        return AMBIT_FILESYSTEM_RUNTIME_NULL_ARGUMENT;
    memset(result, 0, sizeof(*result));
    if (!state->active)
        return AMBIT_FILESYSTEM_RUNTIME_STATE;
    /* Stop admission only. Scope and return/enrichment stay live for calls
     * already in progress; no workflow task is paused or otherwise controlled. */
    if (state->links[0] != NULL) {
        if (bpf_link__destroy(state->links[0]) != 0)
            status = AMBIT_FILESYSTEM_RUNTIME_DETACH;
        state->links[0] = NULL;
    }
    drained = drain_admitted_calls(state);
    if (status == AMBIT_FILESYSTEM_RUNTIME_OK)
        status = drained;
    for (index = 1U; index < sizeof(state->links) / sizeof(state->links[0]); ++index) {
        if (state->links[index] != NULL) {
            if (bpf_link__destroy(state->links[index]) != 0
                && status == AMBIT_FILESYSTEM_RUNTIME_OK)
                status = AMBIT_FILESYSTEM_RUNTIME_DETACH;
            state->links[index] = NULL;
        }
    }
    do {
        consumed = ring_buffer__consume(state->ring);
    } while (consumed > 0 && !state->callback_failed);
    if (state->callback_failed && status == AMBIT_FILESYSTEM_RUNTIME_OK)
        status = AMBIT_FILESYSTEM_RUNTIME_CALLBACK;
    else if (consumed < 0 && status == AMBIT_FILESYSTEM_RUNTIME_OK)
        status = AMBIT_FILESYSTEM_RUNTIME_POLL;
    if (aggregate_counters(state->counters_map_fd, &result->kernel) != 0
        && status == AMBIT_FILESYSTEM_RUNTIME_OK)
        status = AMBIT_FILESYSTEM_RUNTIME_COUNTER;
    result->userspace_events_received = state->userspace_events_received;
    release_runtime(state);
    return status;
}
