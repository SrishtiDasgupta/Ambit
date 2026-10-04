#ifndef AMBIT_GATE_IDENTITY_LINUX_V01_H
#define AMBIT_GATE_IDENTITY_LINUX_V01_H

#include <stdint.h>
#include <sys/types.h>

#define AMBIT_GATE_TEXT_V01 256

struct ambit_gate_identity_v01 {
    char host_name[AMBIT_GATE_TEXT_V01];
    char boot_id[37];
    pid_t pid;
    uint64_t process_start_ticks;
    char cluster_name[AMBIT_GATE_TEXT_V01];
    uint64_t job_id;
    char step_id[AMBIT_GATE_TEXT_V01];
    char cgroup_path[AMBIT_GATE_TEXT_V01];
    uint64_t cgroup_id;
};

int ambit_gate_identity_linux_acquire_v01(
    const char *mode,
    const char *cluster_name,
    struct ambit_gate_identity_v01 *identity
);

#endif
