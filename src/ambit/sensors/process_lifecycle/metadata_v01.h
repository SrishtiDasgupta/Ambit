#ifndef AMBIT_PROCESS_LIFECYCLE_METADATA_V01_H
#define AMBIT_PROCESS_LIFECYCLE_METADATA_V01_H

#include "control_jsonl_v01.h"

#define AMBIT_PROCESS_SENSOR_INSTANCE_CAPACITY 64U
#define AMBIT_PROCESS_CLUSTER_NAME_CAPACITY 128U
#define AMBIT_PROCESS_NODE_NAME_CAPACITY 256U
#define AMBIT_PROCESS_BOOT_ID_CAPACITY 37U
#define AMBIT_PROCESS_SENSOR_NAME_CAPACITY 128U
#define AMBIT_PROCESS_SENSOR_VERSION_CAPACITY 64U
#define AMBIT_PROCESS_SHA256_CAPACITY 65U
#define AMBIT_PROCESS_KERNEL_RELEASE_CAPACITY 256U
#define AMBIT_PROCESS_UTC_TIMESTAMP_CAPACITY 32U
#define AMBIT_PROCESS_CGROUP_PATH_CAPACITY 4096U

struct ambit_process_metadata_config_v01 {
    const char *cluster_name;
    const char *sensor_name;
    const char *sensor_version;
    enum ambit_process_scope_type_v01 scope_type;
    enum ambit_process_scope_match_v01 scope_match;
    ambit_u32 ring_buffer_capacity_bytes;
    ambit_u32 drain_interval_microseconds;
    const char *target_cgroup_path;
};

struct ambit_process_host_snapshot_v01 {
    const char *node_name;
    const char *boot_id;
    const char *sensor_binary_sha256;
    const char *kernel_release;
    const char *btf_sha256;
    const char *started_at_utc;
    const char *instance_uuid;
    ambit_u64 started_boot_ns;
    ambit_u32 collector_pid;
    ambit_u32 collector_euid;
};

struct ambit_process_metadata_provider_v01 {
    int (*snapshot)(
        void *opaque,
        struct ambit_process_host_snapshot_v01 *result
    );
    int (*resolve_cgroup)(
        void *opaque,
        const char *path,
        ambit_u64 *cgroup_id
    );
};

struct ambit_process_acquired_context_v01 {
    struct ambit_process_context_jsonl_v01 record;
    char sensor_instance_id[AMBIT_PROCESS_SENSOR_INSTANCE_CAPACITY];
    char cluster_name[AMBIT_PROCESS_CLUSTER_NAME_CAPACITY];
    char node_name[AMBIT_PROCESS_NODE_NAME_CAPACITY];
    char boot_id[AMBIT_PROCESS_BOOT_ID_CAPACITY];
    char sensor_name[AMBIT_PROCESS_SENSOR_NAME_CAPACITY];
    char sensor_version[AMBIT_PROCESS_SENSOR_VERSION_CAPACITY];
    char sensor_binary_sha256[AMBIT_PROCESS_SHA256_CAPACITY];
    char kernel_release[AMBIT_PROCESS_KERNEL_RELEASE_CAPACITY];
    char btf_sha256[AMBIT_PROCESS_SHA256_CAPACITY];
    char started_at_utc[AMBIT_PROCESS_UTC_TIMESTAMP_CAPACITY];
    char target_cgroup_path[AMBIT_PROCESS_CGROUP_PATH_CAPACITY];
};

enum ambit_process_metadata_status_v01 {
    AMBIT_PROCESS_METADATA_OK = 0,
    AMBIT_PROCESS_METADATA_NULL_ARGUMENT = 1,
    AMBIT_PROCESS_METADATA_PROVIDER = 2,
    AMBIT_PROCESS_METADATA_VALUE = 3,
    AMBIT_PROCESS_METADATA_PRIVILEGE = 4,
    AMBIT_PROCESS_METADATA_CAPACITY = 5,
    AMBIT_PROCESS_METADATA_SCOPE = 6
};

enum ambit_process_metadata_status_v01 ambit_process_acquire_context_v01(
    const struct ambit_process_metadata_config_v01 *config,
    const struct ambit_process_metadata_provider_v01 *provider,
    void *provider_context,
    struct ambit_process_acquired_context_v01 *output
);

#endif /* AMBIT_PROCESS_LIFECYCLE_METADATA_V01_H */
