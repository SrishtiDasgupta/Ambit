#define _POSIX_C_SOURCE 200809L

#include "linux_metadata_v01.h"

#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <time.h>


static int operations_complete(
    const struct ambit_process_linux_metadata_ops_v01 *operations
)
{
    return operations != NULL
        && operations->hostname != NULL
        && operations->read_text != NULL
        && operations->kernel_release != NULL
        && operations->sha256_file != NULL
        && operations->clock_sample != NULL
        && operations->random_bytes != NULL
        && operations->process_identity != NULL
        && operations->cgroup_id != NULL;
}


static int trim_one_newline(char *value)
{
    size_t length;

    if (value == NULL)
        return -1;
    length = strlen(value);
    if (length > 0U && value[length - 1U] == '\n') {
        value[length - 1U] = '\0';
        length--;
    }
    if (length > 0U && value[length - 1U] == '\r')
        value[length - 1U] = '\0';
    return value[0] == '\0' ? -1 : 0;
}


static int format_uuid_v4(
    ambit_u8 bytes[16],
    char output[AMBIT_PROCESS_BOOT_ID_CAPACITY]
)
{
    int written;

    bytes[6] = (ambit_u8)((bytes[6] & 0x0fU) | 0x40U);
    bytes[8] = (ambit_u8)((bytes[8] & 0x3fU) | 0x80U);
    written = snprintf(
        output,
        AMBIT_PROCESS_BOOT_ID_CAPACITY,
        "%02x%02x%02x%02x-%02x%02x-%02x%02x-%02x%02x-"
        "%02x%02x%02x%02x%02x%02x",
        bytes[0], bytes[1], bytes[2], bytes[3],
        bytes[4], bytes[5], bytes[6], bytes[7],
        bytes[8], bytes[9], bytes[10], bytes[11],
        bytes[12], bytes[13], bytes[14], bytes[15]
    );
    return written == 36 ? 0 : -1;
}


static int format_utc(
    ambit_u64 seconds,
    ambit_u32 nanoseconds,
    char output[AMBIT_PROCESS_UTC_TIMESTAMP_CAPACITY]
)
{
    time_t raw;
    struct tm utc;
    int written;
    unsigned int microseconds;

    if (nanoseconds >= 1000000000U)
        return -1;
    raw = (time_t)seconds;
    if ((ambit_u64)raw != seconds || gmtime_r(&raw, &utc) == NULL)
        return -1;
    microseconds = nanoseconds / 1000U;
    if (microseconds == 0U) {
        written = snprintf(
            output,
            AMBIT_PROCESS_UTC_TIMESTAMP_CAPACITY,
            "%04d-%02d-%02dT%02d:%02d:%02dZ",
            utc.tm_year + 1900,
            utc.tm_mon + 1,
            utc.tm_mday,
            utc.tm_hour,
            utc.tm_min,
            utc.tm_sec
        );
        return written == 20 ? 0 : -1;
    }
    written = snprintf(
        output,
        AMBIT_PROCESS_UTC_TIMESTAMP_CAPACITY,
        "%04d-%02d-%02dT%02d:%02d:%02d.%06uZ",
        utc.tm_year + 1900,
        utc.tm_mon + 1,
        utc.tm_mday,
        utc.tm_hour,
        utc.tm_min,
        utc.tm_sec,
        microseconds
    );
    return written == 27 ? 0 : -1;
}


static int snapshot(
    void *opaque,
    struct ambit_process_host_snapshot_v01 *result
)
{
    struct ambit_process_linux_metadata_v01 *state = opaque;
    ambit_u64 boot_seconds;
    ambit_u64 realtime_seconds;
    ambit_u32 boot_nanoseconds;
    ambit_u32 realtime_nanoseconds;
    ambit_u8 random[16];
    ambit_u32 pid;
    ambit_u32 euid;

    if (state == NULL || result == NULL)
        return -1;
    memset(result, 0, sizeof(*result));
    memset(state->node_name, 0, sizeof(state->node_name));
    memset(state->boot_id, 0, sizeof(state->boot_id));
    if (
        state->operations.hostname(
            state->operations_context,
            state->node_name,
            sizeof(state->node_name)
        ) != 0
        || state->operations.read_text(
            state->operations_context,
            "/proc/sys/kernel/random/boot_id",
            state->boot_id,
            sizeof(state->boot_id)
        ) != 0
        || trim_one_newline(state->boot_id) != 0
        || state->operations.kernel_release(
            state->operations_context,
            state->kernel_release,
            sizeof(state->kernel_release)
        ) != 0
        || state->operations.sha256_file(
            state->operations_context,
            "/proc/self/exe",
            state->sensor_binary_sha256
        ) != 0
        || state->operations.sha256_file(
            state->operations_context,
            "/sys/kernel/btf/vmlinux",
            state->btf_sha256
        ) != 0
        || state->operations.clock_sample(
            state->operations_context,
            AMBIT_PROCESS_LINUX_CLOCK_BOOTTIME,
            &boot_seconds,
            &boot_nanoseconds
        ) != 0
        || state->operations.clock_sample(
            state->operations_context,
            AMBIT_PROCESS_LINUX_CLOCK_REALTIME,
            &realtime_seconds,
            &realtime_nanoseconds
        ) != 0
        || state->operations.random_bytes(
            state->operations_context, random, sizeof(random)
        ) != 0
        || state->operations.process_identity(
            state->operations_context, &pid, &euid
        ) != 0
    )
        return -1;
    if (
        boot_nanoseconds >= 1000000000U
        || boot_seconds > (UINT64_MAX - boot_nanoseconds) / 1000000000U
        || format_utc(
            realtime_seconds,
            realtime_nanoseconds,
            state->started_at_utc
        ) != 0
        || format_uuid_v4(random, state->instance_uuid) != 0
    )
        return -1;

    result->node_name = state->node_name;
    result->boot_id = state->boot_id;
    result->sensor_binary_sha256 = state->sensor_binary_sha256;
    result->kernel_release = state->kernel_release;
    result->btf_sha256 = state->btf_sha256;
    result->started_at_utc = state->started_at_utc;
    result->instance_uuid = state->instance_uuid;
    result->started_boot_ns = boot_seconds * 1000000000U + boot_nanoseconds;
    result->collector_pid = pid;
    result->collector_euid = euid;
    return 0;
}


static int resolve_cgroup(
    void *opaque,
    const char *path,
    ambit_u64 *cgroup_id
)
{
    struct ambit_process_linux_metadata_v01 *state = opaque;

    if (state == NULL || path == NULL || cgroup_id == NULL)
        return -1;
    return state->operations.cgroup_id(
        state->operations_context, path, cgroup_id
    );
}


enum ambit_process_linux_metadata_status_v01
ambit_process_linux_metadata_init_v01(
    struct ambit_process_linux_metadata_v01 *state,
    const struct ambit_process_linux_metadata_ops_v01 *operations,
    void *operations_context,
    struct ambit_process_metadata_provider_v01 *provider
)
{
    if (state != NULL)
        memset(state, 0, sizeof(*state));
    if (provider != NULL)
        memset(provider, 0, sizeof(*provider));
    if (
        state == NULL || provider == NULL
        || !operations_complete(operations)
    )
        return AMBIT_PROCESS_LINUX_METADATA_NULL_ARGUMENT;
    state->operations = *operations;
    state->operations_context = operations_context;
    provider->snapshot = snapshot;
    provider->resolve_cgroup = resolve_cgroup;
    return AMBIT_PROCESS_LINUX_METADATA_OK;
}
