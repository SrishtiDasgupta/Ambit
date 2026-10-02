#ifndef AMBIT_PROCESS_LIFECYCLE_LINUX_METADATA_V01_H
#define AMBIT_PROCESS_LIFECYCLE_LINUX_METADATA_V01_H

#include <stddef.h>

#include "metadata_v01.h"

enum ambit_process_linux_clock_v01 {
    AMBIT_PROCESS_LINUX_CLOCK_BOOTTIME = 1,
    AMBIT_PROCESS_LINUX_CLOCK_REALTIME = 2
};

struct ambit_process_linux_metadata_ops_v01 {
    int (*hostname)(void *opaque, char *output, size_t capacity);
    int (*read_text)(
        void *opaque, const char *path, char *output, size_t capacity
    );
    int (*kernel_release)(void *opaque, char *output, size_t capacity);
    int (*sha256_file)(
        void *opaque,
        const char *path,
        char output[AMBIT_PROCESS_SHA256_CAPACITY]
    );
    int (*clock_sample)(
        void *opaque,
        enum ambit_process_linux_clock_v01 clock,
        ambit_u64 *seconds,
        ambit_u32 *nanoseconds
    );
    int (*random_bytes)(void *opaque, ambit_u8 *output, size_t length);
    int (*process_identity)(
        void *opaque, ambit_u32 *pid, ambit_u32 *euid
    );
    int (*cgroup_id)(
        void *opaque, const char *path, ambit_u64 *result
    );
};

struct ambit_process_linux_metadata_v01 {
    struct ambit_process_linux_metadata_ops_v01 operations;
    void *operations_context;
    char node_name[AMBIT_PROCESS_NODE_NAME_CAPACITY];
    char boot_id[AMBIT_PROCESS_BOOT_ID_CAPACITY + 1U];
    char sensor_binary_sha256[AMBIT_PROCESS_SHA256_CAPACITY];
    char kernel_release[AMBIT_PROCESS_KERNEL_RELEASE_CAPACITY];
    char btf_sha256[AMBIT_PROCESS_SHA256_CAPACITY];
    char started_at_utc[AMBIT_PROCESS_UTC_TIMESTAMP_CAPACITY];
    char instance_uuid[AMBIT_PROCESS_BOOT_ID_CAPACITY];
};

enum ambit_process_linux_metadata_status_v01 {
    AMBIT_PROCESS_LINUX_METADATA_OK = 0,
    AMBIT_PROCESS_LINUX_METADATA_NULL_ARGUMENT = 1
};

enum ambit_process_linux_metadata_status_v01
ambit_process_linux_metadata_init_v01(
    struct ambit_process_linux_metadata_v01 *state,
    const struct ambit_process_linux_metadata_ops_v01 *operations,
    void *operations_context,
    struct ambit_process_metadata_provider_v01 *provider
);

#endif /* AMBIT_PROCESS_LIFECYCLE_LINUX_METADATA_V01_H */
