#include "collector_v01.h"

#include <string.h>

#include "decoder_v01.h"


static int nonempty(const char *value)
{
    return value != NULL && value[0] != '\0';
}


static int valid_runtime_ops(
    const struct ambit_process_collector_runtime_ops_v01 *operations
)
{
    return operations != NULL
        && operations->start != NULL
        && operations->poll != NULL
        && operations->stop != NULL;
}


static int valid_config(
    const struct ambit_process_collector_config_v01 *config
)
{
    return config != NULL
        && config->metadata_provider != NULL
        && nonempty(config->bpf_object_path)
        && nonempty(config->output_directory)
        && nonempty(config->partial_name)
        && nonempty(config->final_name)
        && (config->record_output_fd == 0 || config->record_output_fd > 2)
        && valid_runtime_ops(config->runtime_ops)
        && config->boot_clock != NULL;
}


void ambit_process_collector_init_v01(
    struct ambit_process_collector_v01 *collector
)
{
    if (collector == NULL)
        return;
    memset(collector, 0, sizeof(*collector));
    collector->phase = AMBIT_PROCESS_COLLECTOR_INITIAL;
    collector->next_sequence = 1U;
    ambit_process_stream_writer_init_v01(&collector->writer);
}


static void abort_writer(struct ambit_process_collector_v01 *collector)
{
    if (
        collector->writer.state != AMBIT_PROCESS_STREAM_INITIAL
        && collector->writer.state != AMBIT_PROCESS_STREAM_FINALIZED
        && collector->writer.state != AMBIT_PROCESS_STREAM_ABORTED
    )
        (void)ambit_process_stream_writer_abort_v01(&collector->writer);
}


static void abort_collector(
    struct ambit_process_collector_v01 *collector,
    int stop_runtime
)
{
    if (stop_runtime && collector->runtime_active) {
        struct ambit_process_bpf_runtime_result_v01 ignored;

        memset(&ignored, 0, sizeof(ignored));
        (void)collector->runtime_ops->stop(&collector->runtime, &ignored);
        collector->runtime_active = 0;
    }
    abort_writer(collector);
    collector->phase = AMBIT_PROCESS_COLLECTOR_ABORTED;
}


static int receive_record(void *opaque, const void *data, size_t size)
{
    struct ambit_process_collector_v01 *collector = opaque;
    struct ambit_process_decoded_event_v01 event;
    enum ambit_process_decode_status_v01 decode_status;
    enum ambit_process_stream_status_v01 stream_status;

    collector->counters.userspace_events_received++;
    decode_status = ambit_process_decode_v01(data, size, &event);
    if (decode_status != AMBIT_PROCESS_DECODE_OK) {
        collector->counters.abi_records_rejected++;
        collector->callback_failure = AMBIT_PROCESS_COLLECTOR_DECODE;
        return 1;
    }
    stream_status = ambit_process_stream_writer_event_v01(
        &collector->writer, &event, collector->next_sequence
    );
    if (stream_status != AMBIT_PROCESS_STREAM_OK) {
        collector->callback_failure = AMBIT_PROCESS_COLLECTOR_STREAM;
        return 1;
    }
    collector->next_sequence++;
    return 0;
}


static enum ambit_process_collector_status_v01 map_scope(
    enum ambit_process_scope_match_v01 source,
    ambit_u32 *destination
)
{
    if (source == AMBIT_PROCESS_SCOPE_EXACT) {
        *destination = AMBIT_PROCESS_BPF_SCOPE_EXACT;
        return AMBIT_PROCESS_COLLECTOR_OK;
    }
    if (source == AMBIT_PROCESS_SCOPE_TARGET_AND_DESCENDANTS) {
        *destination = AMBIT_PROCESS_BPF_SCOPE_TARGET_AND_DESCENDANTS;
        return AMBIT_PROCESS_COLLECTOR_OK;
    }
    return AMBIT_PROCESS_COLLECTOR_CONFIGURATION;
}


static enum ambit_process_collector_status_v01 seal_terminal(
    struct ambit_process_collector_v01 *collector,
    enum ambit_process_health_status_v01 health_status,
    const char *error_code,
    enum ambit_process_collector_status_v01 result_status,
    const struct ambit_process_bpf_runtime_result_v01 *runtime_result
)
{
    struct ambit_process_health_jsonl_v01 health;
    ambit_u64 boot_ns = 0U;
    enum ambit_process_health_build_status_v01 health_build_status;
    enum ambit_process_stream_status_v01 stream_status;

    if (
        runtime_result->userspace_events_received
            != collector->counters.userspace_events_received
    ) {
        abort_collector(collector, 0);
        return AMBIT_PROCESS_COLLECTOR_COUNTERS;
    }
    if (
        collector->boot_clock(
            collector->boot_clock_context, &boot_ns
        ) != 0
        || boot_ns < collector->context.record.started_boot_ns
    ) {
        abort_collector(collector, 0);
        return AMBIT_PROCESS_COLLECTOR_CLOCK;
    }
    health_build_status = ambit_process_build_health_v01(
        &collector->writer,
        health_status,
        boot_ns,
        &runtime_result->kernel,
        &collector->counters,
        error_code,
        &health
    );
    if (health_build_status != AMBIT_PROCESS_HEALTH_BUILD_OK) {
        abort_collector(collector, 0);
        return health_build_status == AMBIT_PROCESS_HEALTH_BUILD_COUNTERS
            ? AMBIT_PROCESS_COLLECTOR_COUNTERS
            : AMBIT_PROCESS_COLLECTOR_HEALTH;
    }
    stream_status = ambit_process_stream_writer_finish_v01(
        &collector->writer, &health
    );
    if (stream_status != AMBIT_PROCESS_STREAM_OK) {
        abort_collector(collector, 0);
        return AMBIT_PROCESS_COLLECTOR_STREAM;
    }
    collector->phase = AMBIT_PROCESS_COLLECTOR_FINALIZED;
    return result_status;
}


static enum ambit_process_collector_status_v01 stop_and_seal(
    struct ambit_process_collector_v01 *collector,
    enum ambit_process_collector_status_v01 requested_failure
)
{
    struct ambit_process_bpf_runtime_result_v01 result;
    enum ambit_process_bpf_runtime_status_v01 runtime_status;
    enum ambit_process_collector_status_v01 failure = requested_failure;
    const char *error_code = NULL;

    memset(&result, 0, sizeof(result));
    runtime_status = collector->runtime_ops->stop(
        &collector->runtime, &result
    );
    collector->runtime_active = 0;
    if (
        runtime_status != AMBIT_PROCESS_BPF_RUNTIME_OK
        && !(
            runtime_status == AMBIT_PROCESS_BPF_RUNTIME_CALLBACK
            && collector->callback_failure != AMBIT_PROCESS_COLLECTOR_OK
        )
    ) {
        abort_collector(collector, 0);
        return AMBIT_PROCESS_COLLECTOR_RUNTIME_STOP;
    }
    if (collector->callback_failure != AMBIT_PROCESS_COLLECTOR_OK)
        failure = collector->callback_failure;
    if (failure == AMBIT_PROCESS_COLLECTOR_STREAM) {
        abort_collector(collector, 0);
        return failure;
    }
    if (failure == AMBIT_PROCESS_COLLECTOR_DECODE)
        error_code = "abi-record-rejected";
    else if (failure == AMBIT_PROCESS_COLLECTOR_RUNTIME_POLL)
        error_code = "bpf-runtime-poll";
    else if (result.kernel.ring_reservation_failures != 0U) {
        failure = AMBIT_PROCESS_COLLECTOR_LOSS;
        error_code = "ring-reservation-loss";
    }
    if (failure != AMBIT_PROCESS_COLLECTOR_OK) {
        return seal_terminal(
            collector,
            AMBIT_PROCESS_HEALTH_FAILED,
            error_code,
            failure,
            &result
        );
    }
    return seal_terminal(
        collector,
        AMBIT_PROCESS_HEALTH_STOPPED,
        NULL,
        AMBIT_PROCESS_COLLECTOR_OK,
        &result
    );
}


enum ambit_process_collector_status_v01 ambit_process_collector_start_v01(
    const struct ambit_process_collector_config_v01 *config,
    struct ambit_process_collector_v01 *collector
)
{
    struct ambit_process_bpf_runtime_config_v01 runtime_config;
    struct ambit_process_kernel_counters_v01 kernel_counters;
    struct ambit_process_health_jsonl_v01 health;
    enum ambit_process_metadata_status_v01 metadata_status;
    enum ambit_process_stream_status_v01 stream_status;
    enum ambit_process_bpf_runtime_status_v01 runtime_status;
    enum ambit_process_health_build_status_v01 health_status;
    enum ambit_process_collector_status_v01 scope_status;
    ambit_u32 runtime_scope = 0U;

    if (config == NULL || collector == NULL)
        return AMBIT_PROCESS_COLLECTOR_NULL_ARGUMENT;
    if (collector->phase != AMBIT_PROCESS_COLLECTOR_INITIAL)
        return AMBIT_PROCESS_COLLECTOR_STATE;
    if (!valid_config(config)) {
        collector->phase = AMBIT_PROCESS_COLLECTOR_ABORTED;
        return AMBIT_PROCESS_COLLECTOR_CONFIGURATION;
    }
    collector->runtime_ops = config->runtime_ops;
    collector->boot_clock = config->boot_clock;
    collector->boot_clock_context = config->boot_clock_context;

    metadata_status = ambit_process_acquire_context_v01(
        &config->metadata,
        config->metadata_provider,
        config->metadata_context,
        &collector->context
    );
    if (metadata_status != AMBIT_PROCESS_METADATA_OK) {
        collector->phase = AMBIT_PROCESS_COLLECTOR_ABORTED;
        return AMBIT_PROCESS_COLLECTOR_METADATA;
    }
    stream_status = config->record_output_fd != 0
        ? ambit_process_stream_writer_open_pipe_v01(&collector->writer, config->record_output_fd)
        : ambit_process_stream_writer_open_v01(
        &collector->writer,
        config->output_directory,
        config->partial_name,
        config->final_name
    );
    if (stream_status != AMBIT_PROCESS_STREAM_OK) {
        collector->phase = AMBIT_PROCESS_COLLECTOR_ABORTED;
        return AMBIT_PROCESS_COLLECTOR_STREAM;
    }
    stream_status = ambit_process_stream_writer_context_v01(
        &collector->writer, &collector->context.record
    );
    if (stream_status != AMBIT_PROCESS_STREAM_OK) {
        abort_collector(collector, 0);
        return AMBIT_PROCESS_COLLECTOR_STREAM;
    }
    scope_status = map_scope(config->metadata.scope_match, &runtime_scope);
    if (scope_status != AMBIT_PROCESS_COLLECTOR_OK) {
        abort_collector(collector, 0);
        return scope_status;
    }
    memset(&runtime_config, 0, sizeof(runtime_config));
    runtime_config.object_path = config->bpf_object_path;
    runtime_config.target_cgroup_path =
        collector->context.record.target_cgroup_path;
    runtime_config.target_cgroup_id =
        collector->context.record.target_cgroup_id;
    runtime_config.scope_match = runtime_scope;
    runtime_config.ring_buffer_capacity_bytes =
        collector->context.record.ring_buffer_capacity_bytes;
    runtime_config.record = receive_record;
    runtime_config.record_context = collector;
    runtime_status = collector->runtime_ops->start(
        &runtime_config, &collector->runtime
    );
    if (runtime_status != AMBIT_PROCESS_BPF_RUNTIME_OK) {
        abort_collector(collector, 0);
        return AMBIT_PROCESS_COLLECTOR_RUNTIME_START;
    }
    collector->runtime_active = 1;

    memset(&kernel_counters, 0, sizeof(kernel_counters));
    health_status = ambit_process_build_health_v01(
        &collector->writer,
        AMBIT_PROCESS_HEALTH_STARTED,
        collector->context.record.started_boot_ns,
        &kernel_counters,
        &collector->counters,
        NULL,
        &health
    );
    if (health_status != AMBIT_PROCESS_HEALTH_BUILD_OK) {
        abort_collector(collector, 1);
        return AMBIT_PROCESS_COLLECTOR_HEALTH;
    }
    stream_status = ambit_process_stream_writer_started_v01(
        &collector->writer, &health
    );
    if (stream_status != AMBIT_PROCESS_STREAM_OK) {
        abort_collector(collector, 1);
        return AMBIT_PROCESS_COLLECTOR_STREAM;
    }
    collector->phase = AMBIT_PROCESS_COLLECTOR_ACTIVE;
    return AMBIT_PROCESS_COLLECTOR_OK;
}


enum ambit_process_collector_status_v01 ambit_process_collector_poll_v01(
    struct ambit_process_collector_v01 *collector,
    int timeout_milliseconds
)
{
    enum ambit_process_bpf_runtime_status_v01 runtime_status;

    if (collector == NULL)
        return AMBIT_PROCESS_COLLECTOR_NULL_ARGUMENT;
    if (collector->phase != AMBIT_PROCESS_COLLECTOR_ACTIVE)
        return AMBIT_PROCESS_COLLECTOR_STATE;
    if (timeout_milliseconds < 0)
        return AMBIT_PROCESS_COLLECTOR_CONFIGURATION;
#ifdef AMBIT_DELIVERY_BATCH_V01
    timeout_milliseconds = ambit_delivery_wait(&collector->writer.delivery, timeout_milliseconds);
#endif
    runtime_status = collector->runtime_ops->poll(
        &collector->runtime, timeout_milliseconds
    );
#ifdef AMBIT_DELIVERY_BATCH_V01
    if (ambit_delivery_tick(&collector->writer.delivery, ambit_delivery_fd, &collector->writer.data_fd) != 0) {
        collector->writer.userspace_write_failures++;
        abort_collector(collector, 1);
        return AMBIT_PROCESS_COLLECTOR_STREAM;
    }
#endif
    if (runtime_status == AMBIT_PROCESS_BPF_RUNTIME_OK)
        return AMBIT_PROCESS_COLLECTOR_OK;
    if (collector->callback_failure == AMBIT_PROCESS_COLLECTOR_DECODE)
        return stop_and_seal(collector, AMBIT_PROCESS_COLLECTOR_DECODE);
    if (collector->callback_failure == AMBIT_PROCESS_COLLECTOR_STREAM) {
        abort_collector(collector, 1);
        return AMBIT_PROCESS_COLLECTOR_STREAM;
    }
    return stop_and_seal(collector, AMBIT_PROCESS_COLLECTOR_RUNTIME_POLL);
}


enum ambit_process_collector_status_v01 ambit_process_collector_stop_v01(
    struct ambit_process_collector_v01 *collector
)
{
    if (collector == NULL)
        return AMBIT_PROCESS_COLLECTOR_NULL_ARGUMENT;
    if (collector->phase != AMBIT_PROCESS_COLLECTOR_ACTIVE)
        return AMBIT_PROCESS_COLLECTOR_STATE;
    return stop_and_seal(collector, AMBIT_PROCESS_COLLECTOR_OK);
}
