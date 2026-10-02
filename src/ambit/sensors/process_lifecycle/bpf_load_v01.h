#ifndef AMBIT_PROCESS_LIFECYCLE_BPF_LOAD_V01_H
#define AMBIT_PROCESS_LIFECYCLE_BPF_LOAD_V01_H

#include "abi_v01.h"

struct bpf_object;

struct ambit_process_bpf_load_v01 {
    struct bpf_object *object;
    ambit_u32 ring_buffer_capacity_bytes;
};

enum ambit_process_bpf_load_status_v01 {
    AMBIT_PROCESS_BPF_LOAD_OK = 0,
    AMBIT_PROCESS_BPF_LOAD_NULL_ARGUMENT = 1,
    AMBIT_PROCESS_BPF_LOAD_CONFIGURATION = 2,
    AMBIT_PROCESS_BPF_LOAD_PRIVILEGE = 3,
    AMBIT_PROCESS_BPF_LOAD_OPEN = 4,
    AMBIT_PROCESS_BPF_LOAD_OBJECT = 5,
    AMBIT_PROCESS_BPF_LOAD_KERNEL = 6
};

/*
 * object_path must name a trusted administrator-controlled build artifact. It
 * must never be accepted from the measured agent or another untrusted user.
 */
enum ambit_process_bpf_load_status_v01 ambit_process_bpf_load_v01(
    const char *object_path,
    ambit_u32 ring_buffer_capacity_bytes,
    struct ambit_process_bpf_load_v01 *state
);

void ambit_process_bpf_unload_v01(
    struct ambit_process_bpf_load_v01 *state
);

#endif /* AMBIT_PROCESS_LIFECYCLE_BPF_LOAD_V01_H */
