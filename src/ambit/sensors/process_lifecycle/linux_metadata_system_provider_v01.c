#include "linux_metadata_system_provider_v01.h"

#include <string.h>


enum ambit_process_linux_system_provider_status_v01
ambit_process_linux_system_provider_init_v01(
    struct ambit_process_linux_system_provider_v01 *state,
    struct ambit_process_metadata_provider_v01 *provider
)
{
    struct ambit_process_linux_metadata_ops_v01 operations;
    enum ambit_process_linux_system_status_v01 system_status;

    if (state != NULL)
        memset(state, 0, sizeof(*state));
    if (provider != NULL)
        memset(provider, 0, sizeof(*provider));
    if (state == NULL || provider == NULL)
        return AMBIT_PROCESS_LINUX_SYSTEM_PROVIDER_NULL_ARGUMENT;

    system_status = ambit_process_linux_system_operations_v01(&operations);
    if (system_status == AMBIT_PROCESS_LINUX_SYSTEM_UNSUPPORTED)
        return AMBIT_PROCESS_LINUX_SYSTEM_PROVIDER_UNSUPPORTED;
    if (system_status != AMBIT_PROCESS_LINUX_SYSTEM_OK)
        return AMBIT_PROCESS_LINUX_SYSTEM_PROVIDER_INITIALIZATION;
    if (
        ambit_process_linux_metadata_init_v01(
            &state->metadata, &operations, NULL, provider
        ) != AMBIT_PROCESS_LINUX_METADATA_OK
    )
        return AMBIT_PROCESS_LINUX_SYSTEM_PROVIDER_INITIALIZATION;
    return AMBIT_PROCESS_LINUX_SYSTEM_PROVIDER_OK;
}
