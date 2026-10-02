#ifndef AMBIT_PROCESS_LIFECYCLE_BPF_RUNTIME_V01_H
#define AMBIT_PROCESS_LIFECYCLE_BPF_RUNTIME_V01_H

#include <stddef.h>

#include "bpf_contract_v01.h"
#include "bpf_load_v01.h"

struct bpf_link;
struct ring_buffer;

typedef int (*ambit_process_bpf_record_fn_v01)(
    void *opaque, const void *data, size_t size
);

struct ambit_process_bpf_runtime_config_v01 {
    const char *object_path;
    const char *target_cgroup_path;
    ambit_u64 target_cgroup_id;
    ambit_u32 scope_match;
    ambit_u32 ring_buffer_capacity_bytes;
    ambit_process_bpf_record_fn_v01 record;
    void *record_context;
};

enum ambit_process_bpf_runtime_phase_v01 {
    AMBIT_PROCESS_BPF_RUNTIME_NEW = 0,
    AMBIT_PROCESS_BPF_RUNTIME_ACTIVE = 1
};

struct ambit_process_bpf_runtime_result_v01 {
    struct ambit_process_kernel_counters_v01 kernel;
    ambit_u64 userspace_events_received;
};

struct ambit_process_bpf_runtime_v01 {
    struct ambit_process_bpf_load_v01 load;
    struct bpf_link *links[3];
    struct ring_buffer *ring;
    int target_cgroup_fd;
    int config_map_fd;
    int counters_map_fd;
    ambit_process_bpf_record_fn_v01 record;
    void *record_context;
    ambit_u64 userspace_events_received;
    int callback_failed;
    enum ambit_process_bpf_runtime_phase_v01 phase;
};

enum ambit_process_bpf_runtime_status_v01 {
    AMBIT_PROCESS_BPF_RUNTIME_OK = 0,
    AMBIT_PROCESS_BPF_RUNTIME_NULL_ARGUMENT = 1,
    AMBIT_PROCESS_BPF_RUNTIME_CONFIGURATION = 2,
    AMBIT_PROCESS_BPF_RUNTIME_PRIVILEGE = 3,
    AMBIT_PROCESS_BPF_RUNTIME_CGROUP = 4,
    AMBIT_PROCESS_BPF_RUNTIME_LOAD = 5,
    AMBIT_PROCESS_BPF_RUNTIME_OBJECT = 6,
    AMBIT_PROCESS_BPF_RUNTIME_MAP = 7,
    AMBIT_PROCESS_BPF_RUNTIME_RING = 8,
    AMBIT_PROCESS_BPF_RUNTIME_ATTACH = 9,
    AMBIT_PROCESS_BPF_RUNTIME_STATE = 10,
    AMBIT_PROCESS_BPF_RUNTIME_POLL = 11,
    AMBIT_PROCESS_BPF_RUNTIME_CALLBACK = 12,
    AMBIT_PROCESS_BPF_RUNTIME_COUNTER = 13
};

enum ambit_process_bpf_runtime_status_v01
ambit_process_bpf_runtime_start_v01(
    const struct ambit_process_bpf_runtime_config_v01 *config,
    struct ambit_process_bpf_runtime_v01 *state
);

enum ambit_process_bpf_runtime_status_v01
ambit_process_bpf_runtime_poll_v01(
    struct ambit_process_bpf_runtime_v01 *state,
    int timeout_milliseconds
);

enum ambit_process_bpf_runtime_status_v01
ambit_process_bpf_runtime_stop_v01(
    struct ambit_process_bpf_runtime_v01 *state,
    struct ambit_process_bpf_runtime_result_v01 *result
);

#endif /* AMBIT_PROCESS_LIFECYCLE_BPF_RUNTIME_V01_H */
