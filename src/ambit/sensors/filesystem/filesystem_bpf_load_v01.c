#define _POSIX_C_SOURCE 200809L

#include "filesystem_bpf_load_v01.h"

#include <bpf/libbpf.h>

#include <string.h>
#include <unistd.h>

static int valid_ring_capacity(ambit_fs_u32 capacity)
{
    long page_size;

    if (capacity < 4096U || (capacity & (capacity - 1U)) != 0U)
        return 0;
    page_size = sysconf(_SC_PAGESIZE);
    return page_size > 0
        && (ambit_fs_u64)capacity % (ambit_fs_u64)page_size == 0U;
}

static int maps_are_unpinned(const struct bpf_object *object)
{
    struct bpf_map *map;

    bpf_object__for_each_map(map, object) {
        if (bpf_map__pin_path(map) != NULL)
            return 0;
    }
    return 1;
}

enum ambit_filesystem_bpf_load_status_v01 ambit_filesystem_bpf_load_v01(
    const char *object_path,
    ambit_fs_u32 ring_buffer_capacity_bytes,
    struct ambit_filesystem_bpf_load_v01 *state
)
{
    struct bpf_object *object;
    struct bpf_map *events;
    struct bpf_map *counts;

    if (state != NULL)
        memset(state, 0, sizeof(*state));
    if (object_path == NULL || state == NULL)
        return AMBIT_FILESYSTEM_BPF_LOAD_NULL_ARGUMENT;
    if (object_path[0] == '\0' || !valid_ring_capacity(ring_buffer_capacity_bytes))
        return AMBIT_FILESYSTEM_BPF_LOAD_CONFIGURATION;
    if (geteuid() != 0U)
        return AMBIT_FILESYSTEM_BPF_LOAD_PRIVILEGE;
    object = bpf_object__open_file(object_path, NULL);
    if (libbpf_get_error(object) != 0)
        return AMBIT_FILESYSTEM_BPF_LOAD_OPEN;
    if (!maps_are_unpinned(object)) {
        bpf_object__close(object);
        return AMBIT_FILESYSTEM_BPF_LOAD_OBJECT;
    }
    events = bpf_object__find_map_by_name(object, "ambit_events");
    counts = bpf_object__find_map_by_name(object, "ambit_counts");
    if (
        events == NULL || bpf_map__type(events) != BPF_MAP_TYPE_RINGBUF
        || counts == NULL || bpf_map__type(counts) != BPF_MAP_TYPE_PERCPU_ARRAY
        || bpf_map__value_size(counts) != sizeof(struct ambit_filesystem_kernel_counters_v01)
        || bpf_map__set_max_entries(events, ring_buffer_capacity_bytes) != 0
    ) {
        bpf_object__close(object);
        return AMBIT_FILESYSTEM_BPF_LOAD_OBJECT;
    }
    if (bpf_object__load(object) != 0) {
        bpf_object__close(object);
        return AMBIT_FILESYSTEM_BPF_LOAD_KERNEL;
    }
    state->object = object;
    state->ring_buffer_capacity_bytes = ring_buffer_capacity_bytes;
    return AMBIT_FILESYSTEM_BPF_LOAD_OK;
}

void ambit_filesystem_bpf_unload_v01(
    struct ambit_filesystem_bpf_load_v01 *state
)
{
    if (state == NULL)
        return;
    if (state->object != NULL)
        bpf_object__close(state->object);
    memset(state, 0, sizeof(*state));
}
