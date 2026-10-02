#include "control_jsonl_v01.h"

#include <stdint.h>

#include "json_writer_v01.h"


static int nonempty(const char *value)
{
    return value != NULL && value[0] != '\0';
}


static int canonical_nonroot_cgroup_path(const char *value)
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


static enum ambit_process_control_jsonl_status_v01 finish(
    struct json_builder *builder,
    char *output,
    size_t output_capacity,
    size_t *output_length
)
{
    *output_length = builder->length;
    if (
        builder->overflow || output_capacity == 0U
        || builder->length >= output_capacity
    ) {
        if (output_capacity > 0U)
            output[0] = '\0';
        return AMBIT_PROCESS_CONTROL_JSONL_BUFFER_TOO_SMALL;
    }
    output[builder->length] = '\0';
    return AMBIT_PROCESS_CONTROL_JSONL_OK;
}


static int valid_context(
    const struct ambit_process_context_jsonl_v01 *context
)
{
    const ambit_u32 ring_capacity = context->ring_buffer_capacity_bytes;

    return nonempty(context->sensor_instance_id)
        && nonempty(context->cluster_name)
        && nonempty(context->node_name)
        && context->collector_pid != 0U
        && nonempty(context->boot_id)
        && nonempty(context->sensor_name)
        && nonempty(context->sensor_version)
        && nonempty(context->sensor_binary_sha256)
        && nonempty(context->kernel_release)
        && nonempty(context->btf_sha256)
        && context->scope_type == AMBIT_PROCESS_SCOPE_CGROUP_V2
        && (
            context->scope_match == AMBIT_PROCESS_SCOPE_EXACT
            || context->scope_match
                == AMBIT_PROCESS_SCOPE_TARGET_AND_DESCENDANTS
        )
        && ring_capacity >= 4096U
        && (ring_capacity & (ring_capacity - 1U)) == 0U
        && context->drain_interval_microseconds >= 1U
        && context->drain_interval_microseconds <= 1000000U
        && context->target_cgroup_id != 0U
        && canonical_nonroot_cgroup_path(context->target_cgroup_path)
        && nonempty(context->started_at_utc);
}


static const char *scope_match(enum ambit_process_scope_match_v01 match)
{
    switch (match) {
    case AMBIT_PROCESS_SCOPE_EXACT: return "exact";
    case AMBIT_PROCESS_SCOPE_TARGET_AND_DESCENDANTS:
        return "target_and_descendants";
    default: return NULL;
    }
}


enum ambit_process_control_jsonl_status_v01 ambit_process_context_jsonl_v01(
    const struct ambit_process_context_jsonl_v01 *context,
    char *output,
    size_t output_capacity,
    size_t *output_length
)
{
    struct json_builder builder;

    if (context == NULL || output == NULL || output_length == NULL)
        return AMBIT_PROCESS_CONTROL_JSONL_NULL_ARGUMENT;
    *output_length = 0U;
    if (output_capacity > 0U)
        output[0] = '\0';
    if (!valid_context(context))
        return AMBIT_PROCESS_CONTROL_JSONL_VALUE;

    builder.output = output;
    builder.capacity = output_capacity;
    builder.length = 0U;
    builder.overflow = 0;
    append_literal(&builder, "{\"payload\":{\"boot_id\":");
    append_json_string(&builder, context->boot_id);
    append_literal(&builder, ",\"btf_sha256\":");
    append_json_string(&builder, context->btf_sha256);
    append_literal(&builder, ",\"cluster_name\":");
    append_json_string(&builder, context->cluster_name);
    append_literal(&builder, ",\"collector_euid\":");
    append_u64(&builder, context->collector_euid);
    append_literal(&builder, ",\"collector_pid\":");
    append_u64(&builder, context->collector_pid);
    append_literal(&builder, ",\"drain_interval_microseconds\":");
    append_u64(&builder, context->drain_interval_microseconds);
    append_literal(&builder, ",\"kernel_release\":");
    append_json_string(&builder, context->kernel_release);
    append_literal(&builder, ",\"node_name\":");
    append_json_string(&builder, context->node_name);
    append_literal(&builder, ",\"ring_buffer_capacity_bytes\":");
    append_u64(&builder, context->ring_buffer_capacity_bytes);
    append_literal(
        &builder,
        ",\"schema_version\":\"ambit.process-lifecycle-sensor/v0.1\""
    );
    append_literal(&builder, ",\"scope_match\":");
    append_json_string(&builder, scope_match(context->scope_match));
    append_literal(&builder, ",\"scope_type\":\"cgroup_v2\"");
    append_literal(&builder, ",\"sensor_binary_sha256\":");
    append_json_string(&builder, context->sensor_binary_sha256);
    append_literal(&builder, ",\"sensor_instance_id\":");
    append_json_string(&builder, context->sensor_instance_id);
    append_literal(&builder, ",\"sensor_name\":");
    append_json_string(&builder, context->sensor_name);
    append_literal(&builder, ",\"sensor_version\":");
    append_json_string(&builder, context->sensor_version);
    append_literal(&builder, ",\"started_at_utc\":");
    append_json_string(&builder, context->started_at_utc);
    append_literal(&builder, ",\"started_boot_ns\":");
    append_u64(&builder, context->started_boot_ns);
    append_literal(&builder, ",\"target_cgroup_id\":");
    append_u64(&builder, context->target_cgroup_id);
    append_literal(&builder, ",\"target_cgroup_path\":");
    append_json_string(&builder, context->target_cgroup_path);
    append_literal(
        &builder,
        "},\"record_kind\":\"context\",\"schema_version\":"
        "\"ambit.process-lifecycle-jsonl/v0.1\"}\n"
    );
    return finish(&builder, output, output_capacity, output_length);
}


static int counters_are_zero(
    const struct ambit_process_health_jsonl_v01 *health
)
{
    return health->kernel_events_observed == 0U
        && health->ring_events_submitted == 0U
        && health->ring_reservation_failures == 0U
        && health->userspace_events_received == 0U
        && health->abi_records_rejected == 0U
        && health->events_written == 0U
        && health->userspace_write_failures == 0U;
}


static int valid_health(
    const struct ambit_process_health_jsonl_v01 *health
)
{
    if (!nonempty(health->sensor_instance_id))
        return 0;
    if (
        health->status < AMBIT_PROCESS_HEALTH_STARTED
        || health->status > AMBIT_PROCESS_HEALTH_FAILED
    )
        return 0;
    if (
        health->status == AMBIT_PROCESS_HEALTH_STARTED
        && !counters_are_zero(health)
    )
        return 0;
    if (health->status == AMBIT_PROCESS_HEALTH_FAILED) {
        if (!nonempty(health->error_code))
            return 0;
    } else if (health->error_code != NULL) {
        return 0;
    }
    if (health->userspace_events_received > health->ring_events_submitted)
        return 0;
    if (
        health->events_written > UINT64_MAX - health->abi_records_rejected
        || health->events_written + health->abi_records_rejected
            > health->userspace_events_received
    )
        return 0;
    if (
        health->status == AMBIT_PROCESS_HEALTH_STOPPED
        || health->status == AMBIT_PROCESS_HEALTH_FAILED
    ) {
        if (
            health->ring_events_submitted
                > UINT64_MAX - health->ring_reservation_failures
            || health->kernel_events_observed
                != health->ring_events_submitted
                    + health->ring_reservation_failures
        )
            return 0;
    }
    if (health->status == AMBIT_PROCESS_HEALTH_STOPPED) {
        if (
            health->abi_records_rejected != 0U
            || health->userspace_write_failures != 0U
            || health->userspace_events_received
                != health->ring_events_submitted
            || health->events_written != health->userspace_events_received
        )
            return 0;
    }
    return 1;
}


static const char *health_status(
    enum ambit_process_health_status_v01 status
)
{
    switch (status) {
    case AMBIT_PROCESS_HEALTH_STARTED: return "started";
    case AMBIT_PROCESS_HEALTH_COUNTER_SNAPSHOT: return "counter-snapshot";
    case AMBIT_PROCESS_HEALTH_STOPPED: return "stopped";
    case AMBIT_PROCESS_HEALTH_FAILED: return "failed";
    default: return NULL;
    }
}


enum ambit_process_control_jsonl_status_v01 ambit_process_health_jsonl_v01(
    const struct ambit_process_health_jsonl_v01 *health,
    char *output,
    size_t output_capacity,
    size_t *output_length
)
{
    struct json_builder builder;

    if (health == NULL || output == NULL || output_length == NULL)
        return AMBIT_PROCESS_CONTROL_JSONL_NULL_ARGUMENT;
    *output_length = 0U;
    if (output_capacity > 0U)
        output[0] = '\0';
    if (!valid_health(health))
        return AMBIT_PROCESS_CONTROL_JSONL_VALUE;

    builder.output = output;
    builder.capacity = output_capacity;
    builder.length = 0U;
    builder.overflow = 0;
    append_literal(&builder, "{\"payload\":{\"abi_records_rejected\":");
    append_u64(&builder, health->abi_records_rejected);
    append_literal(&builder, ",\"boot_ns\":");
    append_u64(&builder, health->boot_ns);
    append_literal(&builder, ",\"error_code\":");
    if (health->error_code == NULL)
        append_literal(&builder, "null");
    else
        append_json_string(&builder, health->error_code);
    append_literal(&builder, ",\"events_written\":");
    append_u64(&builder, health->events_written);
    append_literal(&builder, ",\"kernel_events_observed\":");
    append_u64(&builder, health->kernel_events_observed);
    append_literal(&builder, ",\"ring_events_submitted\":");
    append_u64(&builder, health->ring_events_submitted);
    append_literal(&builder, ",\"ring_reservation_failures\":");
    append_u64(&builder, health->ring_reservation_failures);
    append_literal(&builder, ",\"sensor_instance_id\":");
    append_json_string(&builder, health->sensor_instance_id);
    append_literal(&builder, ",\"status\":");
    append_json_string(&builder, health_status(health->status));
    append_literal(&builder, ",\"userspace_events_received\":");
    append_u64(&builder, health->userspace_events_received);
    append_literal(&builder, ",\"userspace_write_failures\":");
    append_u64(&builder, health->userspace_write_failures);
    append_literal(
        &builder,
        "},\"record_kind\":\"health\",\"schema_version\":"
        "\"ambit.process-lifecycle-jsonl/v0.1\"}\n"
    );
    return finish(&builder, output, output_capacity, output_length);
}
