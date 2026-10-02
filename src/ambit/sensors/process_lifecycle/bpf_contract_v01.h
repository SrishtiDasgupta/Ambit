#ifndef AMBIT_PROCESS_LIFECYCLE_BPF_CONTRACT_V01_H
#define AMBIT_PROCESS_LIFECYCLE_BPF_CONTRACT_V01_H

#include "abi_v01.h"

#define AMBIT_PROCESS_BPF_SCOPE_EXACT 1U
#define AMBIT_PROCESS_BPF_SCOPE_TARGET_AND_DESCENDANTS 2U

struct ambit_process_bpf_config_v01 {
    ambit_u64 target_cgroup_id;
    ambit_u32 scope_match;
    ambit_u32 reserved;
};

_Static_assert(
    sizeof(struct ambit_process_bpf_config_v01) == 16U,
    "process BPF configuration ABI size"
);

#endif /* AMBIT_PROCESS_LIFECYCLE_BPF_CONTRACT_V01_H */
