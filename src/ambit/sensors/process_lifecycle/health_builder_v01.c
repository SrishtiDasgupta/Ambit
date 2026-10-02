#include "health_builder_v01.h"

#include <stdint.h>
#include <string.h>


static int nonempty(const char *value)
{
    return value != NULL && value[0] != '\0';
}


static int writer_state_accepts(
    const struct ambit_process_stream_writer_v01 *writer,
    enum ambit_process_health_status_v01 status
)
{
    if (status == AMBIT_PROCESS_HEALTH_STARTED)
        return writer->state == AMBIT_PROCESS_STREAM_EXPECT_STARTED;
    return writer->state == AMBIT_PROCESS_STREAM_ACTIVE;
}


static int add_matches(ambit_u64 left, ambit_u64 right, ambit_u64 total)
{
    return left <= UINT64_MAX - right && left + right == total;
}


enum ambit_process_health_build_status_v01 ambit_process_build_health_v01(
    const struct ambit_process_stream_writer_v01 *writer,
    enum ambit_process_health_status_v01 status,
    ambit_u64 boot_ns,
    const struct ambit_process_kernel_counters_v01 *kernel,
    const struct ambit_process_collector_counters_v01 *collector,
    const char *error_code,
    struct ambit_process_health_jsonl_v01 *health
)
{
    if (health != NULL)
        memset(health, 0, sizeof(*health));
    if (writer == NULL || kernel == NULL || collector == NULL || health == NULL)
        return AMBIT_PROCESS_HEALTH_BUILD_NULL_ARGUMENT;
    if (!nonempty(writer->sensor_instance_id) || !writer_state_accepts(writer, status))
        return AMBIT_PROCESS_HEALTH_BUILD_STATE;
    if (
        status < AMBIT_PROCESS_HEALTH_STARTED
        || status > AMBIT_PROCESS_HEALTH_FAILED
    )
        return AMBIT_PROCESS_HEALTH_BUILD_VALUE;
    if (status == AMBIT_PROCESS_HEALTH_FAILED) {
        if (!nonempty(error_code))
            return AMBIT_PROCESS_HEALTH_BUILD_VALUE;
    } else if (error_code != NULL) {
        return AMBIT_PROCESS_HEALTH_BUILD_VALUE;
    }
    if (collector->userspace_events_received > kernel->ring_events_submitted)
        return AMBIT_PROCESS_HEALTH_BUILD_COUNTERS;
    if (
        writer->events_written > UINT64_MAX - collector->abi_records_rejected
        || writer->events_written + collector->abi_records_rejected
            > collector->userspace_events_received
    )
        return AMBIT_PROCESS_HEALTH_BUILD_COUNTERS;
    if (
        (status == AMBIT_PROCESS_HEALTH_STOPPED
            || status == AMBIT_PROCESS_HEALTH_FAILED)
        && !add_matches(
            kernel->ring_events_submitted,
            kernel->ring_reservation_failures,
            kernel->kernel_events_observed
        )
    )
        return AMBIT_PROCESS_HEALTH_BUILD_COUNTERS;
    if (status == AMBIT_PROCESS_HEALTH_STARTED) {
        if (
            kernel->kernel_events_observed != 0U
            || kernel->ring_events_submitted != 0U
            || kernel->ring_reservation_failures != 0U
            || collector->userspace_events_received != 0U
            || collector->abi_records_rejected != 0U
            || writer->events_written != 0U
            || writer->userspace_write_failures != 0U
        )
            return AMBIT_PROCESS_HEALTH_BUILD_COUNTERS;
    }
    if (status == AMBIT_PROCESS_HEALTH_STOPPED) {
        if (
            kernel->ring_reservation_failures != 0U
            || collector->abi_records_rejected != 0U
            || writer->userspace_write_failures != 0U
            || collector->userspace_events_received
                != kernel->ring_events_submitted
            || writer->events_written
                != collector->userspace_events_received
        )
            return AMBIT_PROCESS_HEALTH_BUILD_COUNTERS;
    }

    health->sensor_instance_id = writer->sensor_instance_id;
    health->status = status;
    health->boot_ns = boot_ns;
    health->kernel_events_observed = kernel->kernel_events_observed;
    health->ring_events_submitted = kernel->ring_events_submitted;
    health->ring_reservation_failures = kernel->ring_reservation_failures;
    health->userspace_events_received = collector->userspace_events_received;
    health->abi_records_rejected = collector->abi_records_rejected;
    health->events_written = writer->events_written;
    health->userspace_write_failures = writer->userspace_write_failures;
    health->error_code = error_code;
    return AMBIT_PROCESS_HEALTH_BUILD_OK;
}
