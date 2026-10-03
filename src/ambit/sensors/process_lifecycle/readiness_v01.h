#ifndef AMBIT_PROCESS_LIFECYCLE_READINESS_V01_H
#define AMBIT_PROCESS_LIFECYCLE_READINESS_V01_H

#define AMBIT_PROCESS_READY_TOKEN_V01 \
    "ambit-process-collector-ready-v0.1\n"

enum ambit_process_readiness_status_v01 {
    AMBIT_PROCESS_READINESS_OK = 0,
    AMBIT_PROCESS_READINESS_INVALID_FD = 1,
    AMBIT_PROCESS_READINESS_WRITE = 2,
    AMBIT_PROCESS_READINESS_CLOSE = 3
};

enum ambit_process_readiness_status_v01 ambit_process_announce_ready_v01(
    int ready_fd
);

#endif /* AMBIT_PROCESS_LIFECYCLE_READINESS_V01_H */
