#ifndef AMBIT_PROCESS_LIFECYCLE_CONTROL_JSONL_V01_H
#define AMBIT_PROCESS_LIFECYCLE_CONTROL_JSONL_V01_H

#include <stddef.h>

#include "abi_v01.h"

enum ambit_process_control_jsonl_status_v01 {
    AMBIT_PROCESS_CONTROL_JSONL_OK = 0,
    AMBIT_PROCESS_CONTROL_JSONL_NULL_ARGUMENT = 1,
    AMBIT_PROCESS_CONTROL_JSONL_VALUE = 2,
    AMBIT_PROCESS_CONTROL_JSONL_BUFFER_TOO_SMALL = 3
};

enum ambit_process_health_status_v01 {
    AMBIT_PROCESS_HEALTH_STARTED = 1,
    AMBIT_PROCESS_HEALTH_COUNTER_SNAPSHOT = 2,
    AMBIT_PROCESS_HEALTH_STOPPED = 3,
    AMBIT_PROCESS_HEALTH_FAILED = 4
};

enum ambit_process_scope_type_v01 {
    AMBIT_PROCESS_SCOPE_CGROUP_V2 = 1
};

enum ambit_process_scope_match_v01 {
    AMBIT_PROCESS_SCOPE_EXACT = 1,
    AMBIT_PROCESS_SCOPE_TARGET_AND_DESCENDANTS = 2
};

struct ambit_process_context_jsonl_v01 {
    const char *sensor_instance_id;
    const char *cluster_name;
    const char *node_name;
    ambit_u32 collector_pid;
    ambit_u32 collector_euid;
    const char *boot_id;
    const char *sensor_name;
    const char *sensor_version;
    const char *sensor_binary_sha256;
    const char *kernel_release;
    const char *btf_sha256;
    enum ambit_process_scope_type_v01 scope_type;
    enum ambit_process_scope_match_v01 scope_match;
    ambit_u32 ring_buffer_capacity_bytes;
    ambit_u32 drain_interval_microseconds;
    ambit_u64 target_cgroup_id;
    const char *target_cgroup_path;
    const char *started_at_utc;
    ambit_u64 started_boot_ns;
};

struct ambit_process_health_jsonl_v01 {
    const char *sensor_instance_id;
    enum ambit_process_health_status_v01 status;
    ambit_u64 boot_ns;
    ambit_u64 kernel_events_observed;
    ambit_u64 ring_events_submitted;
    ambit_u64 ring_reservation_failures;
    ambit_u64 userspace_events_received;
    ambit_u64 abi_records_rejected;
    ambit_u64 events_written;
    ambit_u64 userspace_write_failures;
    const char *error_code;
};

enum ambit_process_control_jsonl_status_v01 ambit_process_context_jsonl_v01(
    const struct ambit_process_context_jsonl_v01 *context,
    char *output,
    size_t output_capacity,
    size_t *output_length
);

enum ambit_process_control_jsonl_status_v01 ambit_process_health_jsonl_v01(
    const struct ambit_process_health_jsonl_v01 *health,
    char *output,
    size_t output_capacity,
    size_t *output_length
);

#endif /* AMBIT_PROCESS_LIFECYCLE_CONTROL_JSONL_V01_H */
