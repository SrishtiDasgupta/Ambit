#ifndef AMBIT_PROCESS_LIFECYCLE_LINUX_METADATA_SYSTEM_V01_H
#define AMBIT_PROCESS_LIFECYCLE_LINUX_METADATA_SYSTEM_V01_H

#include "linux_metadata_v01.h"

enum ambit_process_linux_system_status_v01 {
    AMBIT_PROCESS_LINUX_SYSTEM_OK = 0,
    AMBIT_PROCESS_LINUX_SYSTEM_NULL_ARGUMENT = 1,
    AMBIT_PROCESS_LINUX_SYSTEM_UNSUPPORTED = 2
};

enum ambit_process_linux_system_status_v01
ambit_process_linux_system_operations_v01(
    struct ambit_process_linux_metadata_ops_v01 *operations
);

#endif /* AMBIT_PROCESS_LIFECYCLE_LINUX_METADATA_SYSTEM_V01_H */
