#ifndef AMBIT_FILESYSTEM_BPF_LOAD_V01_H
#define AMBIT_FILESYSTEM_BPF_LOAD_V01_H

#include "filesystem_abi_v01.h"

struct bpf_object;

struct ambit_filesystem_bpf_load_v01 {
    struct bpf_object *object;
    ambit_fs_u32 ring_buffer_capacity_bytes;
};

enum ambit_filesystem_bpf_load_status_v01 {
    AMBIT_FILESYSTEM_BPF_LOAD_OK = 0,
    AMBIT_FILESYSTEM_BPF_LOAD_NULL_ARGUMENT = 1,
    AMBIT_FILESYSTEM_BPF_LOAD_CONFIGURATION = 2,
    AMBIT_FILESYSTEM_BPF_LOAD_PRIVILEGE = 3,
    AMBIT_FILESYSTEM_BPF_LOAD_OPEN = 4,
    AMBIT_FILESYSTEM_BPF_LOAD_OBJECT = 5,
    AMBIT_FILESYSTEM_BPF_LOAD_KERNEL = 6
};

enum ambit_filesystem_bpf_load_status_v01 ambit_filesystem_bpf_load_v01(
    const char *object_path,
    ambit_fs_u32 ring_buffer_capacity_bytes,
    struct ambit_filesystem_bpf_load_v01 *state
);

void ambit_filesystem_bpf_unload_v01(
    struct ambit_filesystem_bpf_load_v01 *state
);

#endif
