#ifndef AMBIT_PROCESS_LIFECYCLE_STREAM_WRITER_V01_H
#define AMBIT_PROCESS_LIFECYCLE_STREAM_WRITER_V01_H

#ifdef AMBIT_DELIVERY_BATCH_V01
#include "../collector_delivery_batch_v01.h"
#endif
#include "control_jsonl_v01.h"
#include "event_jsonl_v01.h"

enum ambit_process_stream_status_v01 {
    AMBIT_PROCESS_STREAM_OK = 0,
    AMBIT_PROCESS_STREAM_NULL_ARGUMENT = 1,
    AMBIT_PROCESS_STREAM_NAME = 2,
    AMBIT_PROCESS_STREAM_ALREADY_EXISTS = 3,
    AMBIT_PROCESS_STREAM_IO = 4,
    AMBIT_PROCESS_STREAM_STATE = 5,
    AMBIT_PROCESS_STREAM_SERIALIZE = 6,
    AMBIT_PROCESS_STREAM_IDENTITY = 7,
    AMBIT_PROCESS_STREAM_SEQUENCE = 8,
    AMBIT_PROCESS_STREAM_TIME = 9,
    AMBIT_PROCESS_STREAM_COUNTERS = 10
};

enum ambit_process_stream_state_v01 {
    AMBIT_PROCESS_STREAM_INITIAL = 0,
    AMBIT_PROCESS_STREAM_EXPECT_CONTEXT = 1,
    AMBIT_PROCESS_STREAM_EXPECT_STARTED = 2,
    AMBIT_PROCESS_STREAM_ACTIVE = 3,
    AMBIT_PROCESS_STREAM_IO_FAILED = 4,
    AMBIT_PROCESS_STREAM_FINALIZED = 5,
    AMBIT_PROCESS_STREAM_ABORTED = 6
};

struct ambit_process_stream_writer_v01 {
#ifdef AMBIT_DELIVERY_BATCH_V01
    struct ambit_delivery_batch_v01 delivery;
#endif

    int data_fd;
    int directory_fd;
    enum ambit_process_stream_state_v01 state;
    char *partial_name;
    char *final_name;
    char *sensor_instance_id;
    ambit_u64 started_boot_ns;
    ambit_u64 last_sequence;
    ambit_u64 events_written;
    ambit_u64 userspace_write_failures;
    ambit_u64 previous_counters[7];
    int has_health;
    int pipe_output;
};

void ambit_process_stream_writer_init_v01(
    struct ambit_process_stream_writer_v01 *writer
);

enum ambit_process_stream_status_v01 ambit_process_stream_writer_open_v01(
    struct ambit_process_stream_writer_v01 *writer,
    const char *directory,
    const char *partial_name,
    const char *final_name
);

/* Explicit inherited pipe mode; no native partial/final output file is made.
 * The caller must separately validate readiness/data-pipe separation. */
enum ambit_process_stream_status_v01 ambit_process_stream_writer_open_pipe_v01(
    struct ambit_process_stream_writer_v01 *writer,
    int descriptor
);

enum ambit_process_stream_status_v01 ambit_process_stream_writer_context_v01(
    struct ambit_process_stream_writer_v01 *writer,
    const struct ambit_process_context_jsonl_v01 *context
);

enum ambit_process_stream_status_v01 ambit_process_stream_writer_started_v01(
    struct ambit_process_stream_writer_v01 *writer,
    const struct ambit_process_health_jsonl_v01 *health
);

enum ambit_process_stream_status_v01 ambit_process_stream_writer_event_v01(
    struct ambit_process_stream_writer_v01 *writer,
    const struct ambit_process_decoded_event_v01 *event,
    ambit_u64 sequence
);

enum ambit_process_stream_status_v01 ambit_process_stream_writer_snapshot_v01(
    struct ambit_process_stream_writer_v01 *writer,
    const struct ambit_process_health_jsonl_v01 *health
);

enum ambit_process_stream_status_v01 ambit_process_stream_writer_finish_v01(
    struct ambit_process_stream_writer_v01 *writer,
    const struct ambit_process_health_jsonl_v01 *health
);

/* Close and synchronize the partial file without publishing or deleting it. */
enum ambit_process_stream_status_v01 ambit_process_stream_writer_abort_v01(
    struct ambit_process_stream_writer_v01 *writer
);

#endif /* AMBIT_PROCESS_LIFECYCLE_STREAM_WRITER_V01_H */
