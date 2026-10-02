#include "metadata_v01.h"

#include <stddef.h>
#include <string.h>


static int copy_text(char *output, size_t capacity, const char *value)
{
    size_t length;

    if (value == NULL || value[0] == '\0')
        return -1;
    length = strlen(value);
    if (length >= capacity)
        return 1;
    memcpy(output, value, length + 1U);
    return 0;
}


static int lower_hex(char value)
{
    return (value >= '0' && value <= '9')
        || (value >= 'a' && value <= 'f');
}


static int canonical_uuid(const char *value, int require_version_four)
{
    size_t index;

    if (value == NULL || strlen(value) != 36U)
        return 0;
    for (index = 0U; index < 36U; ++index) {
        if (index == 8U || index == 13U || index == 18U || index == 23U) {
            if (value[index] != '-')
                return 0;
        } else if (!lower_hex(value[index])) {
            return 0;
        }
    }
    if (require_version_four && value[14] != '4')
        return 0;
    if (
        require_version_four
        && value[19] != '8' && value[19] != '9'
        && value[19] != 'a' && value[19] != 'b'
    )
        return 0;
    return 1;
}


static int sha256_text(const char *value)
{
    size_t index;

    if (value == NULL || strlen(value) != 64U)
        return 0;
    for (index = 0U; index < 64U; ++index) {
        if (!lower_hex(value[index]))
            return 0;
    }
    return 1;
}


static unsigned int two_digits(const char *value)
{
    return (unsigned int)(value[0] - '0') * 10U
        + (unsigned int)(value[1] - '0');
}


static unsigned int four_digits(const char *value)
{
    return two_digits(value) * 100U + two_digits(value + 2);
}


static unsigned int days_in_month(unsigned int year, unsigned int month)
{
    static const unsigned int days[] = {
        31U, 28U, 31U, 30U, 31U, 30U,
        31U, 31U, 30U, 31U, 30U, 31U
    };
    unsigned int result = days[month - 1U];

    if (
        month == 2U
        && (year % 4U == 0U)
        && (year % 100U != 0U || year % 400U == 0U)
    )
        result = 29U;
    return result;
}


static int fixed_utc_timestamp(const char *value)
{
    size_t index;
    size_t length;
    int fractional_nonzero = 0;
    unsigned int year;
    unsigned int month;
    unsigned int day;
    unsigned int hour;
    unsigned int minute;
    unsigned int second;

    if (value == NULL)
        return 0;
    length = strlen(value);
    if (length != 20U && length != 27U)
        return 0;
    for (index = 0U; index < 19U; ++index) {
        if (
            index == 4U || index == 7U
            || index == 13U || index == 16U
        ) {
            if (value[index] != (index < 10U ? '-' : ':'))
                return 0;
        } else if (index == 10U) {
            if (value[index] != 'T')
                return 0;
        } else if (value[index] < '0' || value[index] > '9') {
            return 0;
        }
    }
    year = four_digits(value);
    month = two_digits(value + 5);
    day = two_digits(value + 8);
    hour = two_digits(value + 11);
    minute = two_digits(value + 14);
    second = two_digits(value + 17);
    if (
        year == 0U || month == 0U || month > 12U
        || day == 0U || day > days_in_month(year, month)
        || hour > 23U || minute > 59U || second > 59U
    )
        return 0;
    if (length == 20U)
        return value[19] == 'Z';
    if (value[19] != '.' || value[26] != 'Z')
        return 0;
    for (index = 20U; index < 26U; ++index) {
        if (value[index] < '0' || value[index] > '9')
            return 0;
        if (value[index] != '0')
            fractional_nonzero = 1;
    }
    if (!fractional_nonzero)
        return 0;
    return 1;
}


static int canonical_nonroot_path(const char *value)
{
    const char *component;
    const char *cursor;

    if (value == NULL || value[0] != '/' || value[1] == '\0')
        return 0;
    component = value + 1;
    for (cursor = component; ; ++cursor) {
        if (*cursor != '/' && *cursor != '\0')
            continue;
        if (
            cursor == component
            || (cursor - component == 1 && component[0] == '.')
            || (
                cursor - component == 2
                && component[0] == '.' && component[1] == '.'
            )
        )
            return 0;
        if (*cursor == '\0')
            return 1;
        component = cursor + 1;
    }
}


static enum ambit_process_metadata_status_v01 copy_checked(
    char *destination,
    size_t capacity,
    const char *source
)
{
    int result = copy_text(destination, capacity, source);

    if (result < 0)
        return AMBIT_PROCESS_METADATA_VALUE;
    if (result > 0)
        return AMBIT_PROCESS_METADATA_CAPACITY;
    return AMBIT_PROCESS_METADATA_OK;
}


#define COPY_FIELD(destination, source) do { \
    status = copy_checked((destination), sizeof(destination), (source)); \
    if (status != AMBIT_PROCESS_METADATA_OK) return status; \
} while (0)


enum ambit_process_metadata_status_v01 ambit_process_acquire_context_v01(
    const struct ambit_process_metadata_config_v01 *config,
    const struct ambit_process_metadata_provider_v01 *provider,
    void *provider_context,
    struct ambit_process_acquired_context_v01 *output
)
{
    static const char prefix[] = "process-sensor:";
    struct ambit_process_host_snapshot_v01 host;
    enum ambit_process_metadata_status_v01 status;
    ambit_u64 cgroup_id = 0U;
    char probe[1];
    size_t required = 0U;

    if (output != NULL)
        memset(output, 0, sizeof(*output));
    if (
        config == NULL || provider == NULL || output == NULL
        || provider->snapshot == NULL || provider->resolve_cgroup == NULL
    )
        return AMBIT_PROCESS_METADATA_NULL_ARGUMENT;
    if (
        config->scope_type != AMBIT_PROCESS_SCOPE_CGROUP_V2
        || (
            config->scope_match != AMBIT_PROCESS_SCOPE_EXACT
            && config->scope_match
                != AMBIT_PROCESS_SCOPE_TARGET_AND_DESCENDANTS
        )
        || !canonical_nonroot_path(config->target_cgroup_path)
    )
        return AMBIT_PROCESS_METADATA_SCOPE;
    if (
        config->ring_buffer_capacity_bytes < 4096U
        || (
            config->ring_buffer_capacity_bytes
            & (config->ring_buffer_capacity_bytes - 1U)
        ) != 0U
        || config->drain_interval_microseconds < 1U
        || config->drain_interval_microseconds > 1000000U
    )
        return AMBIT_PROCESS_METADATA_VALUE;

    memset(&host, 0, sizeof(host));
    if (provider->snapshot(provider_context, &host) != 0)
        return AMBIT_PROCESS_METADATA_PROVIDER;
    if (host.collector_euid != 0U)
        return AMBIT_PROCESS_METADATA_PRIVILEGE;
    if (
        host.collector_pid == 0U
        || !canonical_uuid(host.boot_id, 0)
        || !canonical_uuid(host.instance_uuid, 1)
        || !sha256_text(host.sensor_binary_sha256)
        || !sha256_text(host.btf_sha256)
        || !fixed_utc_timestamp(host.started_at_utc)
    )
        return AMBIT_PROCESS_METADATA_VALUE;
    if (
        provider->resolve_cgroup(
            provider_context, config->target_cgroup_path, &cgroup_id
        ) != 0
    )
        return AMBIT_PROCESS_METADATA_PROVIDER;
    if (cgroup_id == 0U)
        return AMBIT_PROCESS_METADATA_SCOPE;

    COPY_FIELD(output->cluster_name, config->cluster_name);
    COPY_FIELD(output->sensor_name, config->sensor_name);
    COPY_FIELD(output->sensor_version, config->sensor_version);
    COPY_FIELD(output->target_cgroup_path, config->target_cgroup_path);
    COPY_FIELD(output->node_name, host.node_name);
    COPY_FIELD(output->boot_id, host.boot_id);
    COPY_FIELD(output->sensor_binary_sha256, host.sensor_binary_sha256);
    COPY_FIELD(output->kernel_release, host.kernel_release);
    COPY_FIELD(output->btf_sha256, host.btf_sha256);
    COPY_FIELD(output->started_at_utc, host.started_at_utc);
    memcpy(output->sensor_instance_id, prefix, sizeof(prefix) - 1U);
    memcpy(
        output->sensor_instance_id + sizeof(prefix) - 1U,
        host.instance_uuid,
        37U
    );

    output->record.sensor_instance_id = output->sensor_instance_id;
    output->record.cluster_name = output->cluster_name;
    output->record.node_name = output->node_name;
    output->record.collector_pid = host.collector_pid;
    output->record.collector_euid = host.collector_euid;
    output->record.boot_id = output->boot_id;
    output->record.sensor_name = output->sensor_name;
    output->record.sensor_version = output->sensor_version;
    output->record.sensor_binary_sha256 = output->sensor_binary_sha256;
    output->record.kernel_release = output->kernel_release;
    output->record.btf_sha256 = output->btf_sha256;
    output->record.scope_type = config->scope_type;
    output->record.scope_match = config->scope_match;
    output->record.ring_buffer_capacity_bytes =
        config->ring_buffer_capacity_bytes;
    output->record.drain_interval_microseconds =
        config->drain_interval_microseconds;
    output->record.target_cgroup_id = cgroup_id;
    output->record.target_cgroup_path = output->target_cgroup_path;
    output->record.started_at_utc = output->started_at_utc;
    output->record.started_boot_ns = host.started_boot_ns;

    if (
        ambit_process_context_jsonl_v01(
            &output->record, probe, sizeof(probe), &required
        ) != AMBIT_PROCESS_CONTROL_JSONL_BUFFER_TOO_SMALL
    ) {
        memset(output, 0, sizeof(*output));
        return AMBIT_PROCESS_METADATA_VALUE;
    }
    return AMBIT_PROCESS_METADATA_OK;
}
