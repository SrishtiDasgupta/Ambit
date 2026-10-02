#ifndef AMBIT_PROCESS_LIFECYCLE_LINUX_METADATA_SYSTEM_PROVIDER_V01_H
#define AMBIT_PROCESS_LIFECYCLE_LINUX_METADATA_SYSTEM_PROVIDER_V01_H

#include "linux_metadata_system_v01.h"

struct ambit_process_linux_system_provider_v01 {
    struct ambit_process_linux_metadata_v01 metadata;
};

enum ambit_process_linux_system_provider_status_v01 {
    AMBIT_PROCESS_LINUX_SYSTEM_PROVIDER_OK = 0,
    AMBIT_PROCESS_LINUX_SYSTEM_PROVIDER_NULL_ARGUMENT = 1,
    AMBIT_PROCESS_LINUX_SYSTEM_PROVIDER_UNSUPPORTED = 2,
    AMBIT_PROCESS_LINUX_SYSTEM_PROVIDER_INITIALIZATION = 3
};

enum ambit_process_linux_system_provider_status_v01
ambit_process_linux_system_provider_init_v01(
    struct ambit_process_linux_system_provider_v01 *state,
    struct ambit_process_metadata_provider_v01 *provider
);

#endif /* AMBIT_PROCESS_LIFECYCLE_LINUX_METADATA_SYSTEM_PROVIDER_V01_H */
