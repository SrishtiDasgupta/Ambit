#ifndef AMBIT_PROCESS_LIFECYCLE_EVENT_JSONL_V01_H
#define AMBIT_PROCESS_LIFECYCLE_EVENT_JSONL_V01_H

#include <stddef.h>

#include "decoder_v01.h"

enum ambit_process_event_jsonl_status_v01 {
    AMBIT_PROCESS_EVENT_JSONL_OK = 0,
    AMBIT_PROCESS_EVENT_JSONL_NULL_ARGUMENT = 1,
    AMBIT_PROCESS_EVENT_JSONL_SENSOR_ID = 2,
    AMBIT_PROCESS_EVENT_JSONL_SEQUENCE = 3,
    AMBIT_PROCESS_EVENT_JSONL_RECORD_TYPE = 4,
    AMBIT_PROCESS_EVENT_JSONL_BUFFER_TOO_SMALL = 5,
    AMBIT_PROCESS_EVENT_JSONL_VALUE = 6
};

/*
 * Encode one already validated event using the exact D-041 JSONL representation.
 * output_length is the number of bytes through the terminating newline, excluding
 * the trailing C NUL. output_capacity must accommodate both. If the buffer is too
 * small, output_length receives the required byte count and output begins with NUL.
 */
enum ambit_process_event_jsonl_status_v01 ambit_process_event_jsonl_v01(
    const struct ambit_process_decoded_event_v01 *event,
    const char *sensor_instance_id,
    ambit_u64 sequence,
    char *output,
    size_t output_capacity,
    size_t *output_length
);

#endif /* AMBIT_PROCESS_LIFECYCLE_EVENT_JSONL_V01_H */
