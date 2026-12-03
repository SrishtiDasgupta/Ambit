#ifndef AMBIT_FILESYSTEM_RUNTIME_V01_H
#define AMBIT_FILESYSTEM_RUNTIME_V01_H

#include <stddef.h>

#include "filesystem_abi_v01.h"
#include "filesystem_bpf_load_v01.h"

struct bpf_link;
struct ring_buffer;

typedef int (*ambit_filesystem_record_fn_v01)(
    void *opaque, const void *data, size_t size
);

struct ambit_filesystem_runtime_config_v01 {
    const char *object_path;
    const char *target_cgroup_path;
    ambit_fs_u64 target_cgroup_id;
    ambit_fs_u32 scope_match;
    ambit_fs_u32 ring_buffer_capacity_bytes;
    ambit_filesystem_record_fn_v01 record;
    void *record_context;
};

struct ambit_filesystem_runtime_result_v01 {
    struct ambit_filesystem_kernel_counters_v01 kernel;
    ambit_fs_u64 userspace_events_received;
};

struct ambit_filesystem_runtime_v01 {
    struct ambit_filesystem_bpf_load_v01 load;
    struct bpf_link *links[4];
    struct ring_buffer *ring;
    int target_cgroup_fd;
    int config_map_fd;
    int counters_map_fd;
    int pending_map_fd;
    ambit_filesystem_record_fn_v01 record;
    void *record_context;
    ambit_fs_u64 userspace_events_received;
    int callback_failed;
    int active;
};

enum ambit_filesystem_runtime_status_v01 {
    AMBIT_FILESYSTEM_RUNTIME_OK = 0,
    AMBIT_FILESYSTEM_RUNTIME_NULL_ARGUMENT = 1,
    AMBIT_FILESYSTEM_RUNTIME_CONFIGURATION = 2,
    AMBIT_FILESYSTEM_RUNTIME_PRIVILEGE = 3,
    AMBIT_FILESYSTEM_RUNTIME_CGROUP = 4,
    AMBIT_FILESYSTEM_RUNTIME_LOAD = 5,
    AMBIT_FILESYSTEM_RUNTIME_OBJECT = 6,
    AMBIT_FILESYSTEM_RUNTIME_MAP = 7,
    AMBIT_FILESYSTEM_RUNTIME_RING = 8,
    AMBIT_FILESYSTEM_RUNTIME_ATTACH = 9,
    AMBIT_FILESYSTEM_RUNTIME_STATE = 10,
    AMBIT_FILESYSTEM_RUNTIME_POLL = 11,
    AMBIT_FILESYSTEM_RUNTIME_CALLBACK = 12,
    AMBIT_FILESYSTEM_RUNTIME_COUNTER = 13,
    AMBIT_FILESYSTEM_RUNTIME_DETACH = 14,
    AMBIT_FILESYSTEM_RUNTIME_CLOCK = 15,
    AMBIT_FILESYSTEM_RUNTIME_PENDING = 16
};

enum ambit_filesystem_runtime_status_v01 ambit_filesystem_runtime_start_v01(
    const struct ambit_filesystem_runtime_config_v01 *config,
    struct ambit_filesystem_runtime_v01 *state
);

enum ambit_filesystem_runtime_status_v01 ambit_filesystem_runtime_poll_v01(
    struct ambit_filesystem_runtime_v01 *state,
    int timeout_milliseconds
);

enum ambit_filesystem_runtime_status_v01 ambit_filesystem_runtime_stop_v01(
    struct ambit_filesystem_runtime_v01 *state,
    struct ambit_filesystem_runtime_result_v01 *result
);

#endif
