#include "event_jsonl_v01.h"

#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>


struct json_builder {
    char *output;
    size_t capacity;
    size_t length;
    int overflow;
};


static void append_bytes(
    struct json_builder *builder,
    const char *bytes,
    size_t count
)
{
    if (count > SIZE_MAX - builder->length) {
        builder->overflow = 1;
        return;
    }
    if (builder->length + count < builder->capacity)
        memcpy(builder->output + builder->length, bytes, count);
    builder->length += count;
}


static void append_literal(struct json_builder *builder, const char *literal)
{
    append_bytes(builder, literal, strlen(literal));
}


static void append_u64(struct json_builder *builder, ambit_u64 value)
{
    char number[32];
    int length = snprintf(number, sizeof(number), "%" PRIu64, (uint64_t)value);

    if (length < 0 || (size_t)length >= sizeof(number)) {
        builder->overflow = 1;
        return;
    }
    append_bytes(builder, number, (size_t)length);
}


static void append_i32(struct json_builder *builder, ambit_i32 value)
{
    char number[16];
    int length = snprintf(number, sizeof(number), "%" PRId32, (int32_t)value);

    if (length < 0 || (size_t)length >= sizeof(number)) {
        builder->overflow = 1;
        return;
    }
    append_bytes(builder, number, (size_t)length);
}


static void append_json_string(struct json_builder *builder, const char *value)
{
    static const char hex[] = "0123456789abcdef";
    const unsigned char *cursor = (const unsigned char *)value;

    append_literal(builder, "\"");
    while (*cursor != 0U) {
        unsigned char byte = *cursor++;
        char escaped[6];

        switch (byte) {
        case '"': append_literal(builder, "\\\""); break;
        case '\\': append_literal(builder, "\\\\"); break;
        case '\b': append_literal(builder, "\\b"); break;
        case '\f': append_literal(builder, "\\f"); break;
        case '\n': append_literal(builder, "\\n"); break;
        case '\r': append_literal(builder, "\\r"); break;
        case '\t': append_literal(builder, "\\t"); break;
        default:
            if (byte < 0x20U) {
                escaped[0] = '\\';
                escaped[1] = 'u';
                escaped[2] = '0';
                escaped[3] = '0';
                escaped[4] = hex[(byte >> 4U) & 0x0fU];
                escaped[5] = hex[byte & 0x0fU];
                append_bytes(builder, escaped, sizeof(escaped));
            } else {
                append_bytes(builder, (const char *)&byte, 1U);
            }
            break;
        }
    }
    append_literal(builder, "\"");
}


static void append_base64_byte_object(
    struct json_builder *builder,
    const ambit_u8 *bytes,
    size_t count
)
{
    static const char alphabet[] =
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    size_t index;

    append_literal(builder, "{\"data\":\"");
    for (index = 0U; index + 3U <= count; index += 3U) {
        ambit_u32 triple = ((ambit_u32)bytes[index] << 16U)
            | ((ambit_u32)bytes[index + 1U] << 8U)
            | (ambit_u32)bytes[index + 2U];
        char encoded[4] = {
            alphabet[(triple >> 18U) & 0x3fU],
            alphabet[(triple >> 12U) & 0x3fU],
            alphabet[(triple >> 6U) & 0x3fU],
            alphabet[triple & 0x3fU]
        };
        append_bytes(builder, encoded, sizeof(encoded));
    }
    if (index < count) {
        ambit_u32 triple = (ambit_u32)bytes[index] << 16U;
        size_t remaining = count - index;
        char encoded[4];

        if (remaining == 2U)
            triple |= (ambit_u32)bytes[index + 1U] << 8U;
        encoded[0] = alphabet[(triple >> 18U) & 0x3fU];
        encoded[1] = alphabet[(triple >> 12U) & 0x3fU];
        encoded[2] = remaining == 2U
            ? alphabet[(triple >> 6U) & 0x3fU]
            : '=';
        encoded[3] = '=';
        append_bytes(builder, encoded, sizeof(encoded));
    }
    append_literal(builder, "\",\"encoding\":\"base64\"}");
}


static void append_common(
    struct json_builder *builder,
    const struct ambit_process_decoded_common_v01 *common,
    const char *sensor_instance_id,
    ambit_u64 sequence
)
{
    append_literal(builder, "{\"boot_ns\":");
    append_u64(builder, common->boot_ns);
    append_literal(builder, ",\"cgroup_id\":");
    append_u64(builder, common->cgroup_id);
    append_literal(builder, ",\"comm\":");
    append_base64_byte_object(builder, common->comm, common->comm_len);
    append_literal(builder, ",\"cpu\":");
    append_u64(builder, common->cpu);
    append_literal(builder, ",\"gid\":");
    append_u64(builder, common->gid);
    append_literal(builder, ",\"pid\":");
    append_u64(builder, common->pid);
    append_literal(builder, ",\"sensor_instance_id\":");
    append_json_string(builder, sensor_instance_id);
    append_literal(builder, ",\"sequence\":");
    append_u64(builder, sequence);
    append_literal(builder, ",\"tgid\":");
    append_u64(builder, common->tgid);
    append_literal(builder, ",\"uid\":");
    append_u64(builder, common->uid);
    append_literal(builder, "}");
}


static void append_fork(
    struct json_builder *builder,
    const struct ambit_process_decoded_fork_v01 *event
)
{
    append_literal(builder, "{\"child_comm\":");
    append_base64_byte_object(builder, event->child_comm, event->child_comm_len);
    append_literal(builder, ",\"child_pid\":");
    append_u64(builder, event->child_pid);
    append_literal(builder, ",\"parent_comm\":");
    append_base64_byte_object(builder, event->parent_comm, event->parent_comm_len);
    append_literal(builder, ",\"parent_pid\":");
    append_u64(builder, event->parent_pid);
    append_literal(builder, "}");
}


static void append_exec(
    struct json_builder *builder,
    const struct ambit_process_decoded_exec_v01 *event
)
{
    append_literal(builder, "{\"filename\":");
    append_base64_byte_object(builder, event->filename, event->filename_len);
    append_literal(builder, ",\"filename_truncated\":");
    append_literal(builder, event->filename_truncated ? "true" : "false");
    append_literal(builder, ",\"old_pid\":");
    append_u64(builder, event->old_pid);
    append_literal(builder, ",\"pid\":");
    append_u64(builder, event->pid);
    append_literal(builder, "}");
}


static void append_exit(
    struct json_builder *builder,
    const struct ambit_process_decoded_exit_v01 *event
)
{
    append_literal(builder, "{\"comm\":");
    append_base64_byte_object(builder, event->comm, event->comm_len);
    append_literal(builder, ",\"pid\":");
    append_u64(builder, event->pid);
    append_literal(builder, ",\"priority\":");
    append_i32(builder, event->priority);
    append_literal(builder, "}");
}


static enum ambit_process_event_jsonl_status_v01 validate_event(
    const struct ambit_process_decoded_event_v01 *event
)
{
    if (
        event->common.comm_len == 0U
        || event->common.comm_len > AMBIT_PROCESS_COMM_CAPACITY
    )
        return AMBIT_PROCESS_EVENT_JSONL_VALUE;
    switch (event->record_type) {
    case AMBIT_PROCESS_RECORD_FORK:
        if (
            event->event.fork.parent_comm_len == 0U
            || event->event.fork.parent_comm_len > AMBIT_PROCESS_COMM_CAPACITY
            || event->event.fork.child_comm_len == 0U
            || event->event.fork.child_comm_len > AMBIT_PROCESS_COMM_CAPACITY
        )
            return AMBIT_PROCESS_EVENT_JSONL_VALUE;
        return AMBIT_PROCESS_EVENT_JSONL_OK;
    case AMBIT_PROCESS_RECORD_EXEC:
        if (
            event->event.exec.filename_len == 0U
            || event->event.exec.filename_len
                > AMBIT_PROCESS_EXEC_FILENAME_CAPACITY
            || event->event.exec.filename_truncated > 1U
        )
            return AMBIT_PROCESS_EVENT_JSONL_VALUE;
        return AMBIT_PROCESS_EVENT_JSONL_OK;
    case AMBIT_PROCESS_RECORD_EXIT:
        if (
            event->event.exit.comm_len == 0U
            || event->event.exit.comm_len > AMBIT_PROCESS_COMM_CAPACITY
        )
            return AMBIT_PROCESS_EVENT_JSONL_VALUE;
        return AMBIT_PROCESS_EVENT_JSONL_OK;
    default:
        return AMBIT_PROCESS_EVENT_JSONL_RECORD_TYPE;
    }
}


enum ambit_process_event_jsonl_status_v01 ambit_process_event_jsonl_v01(
    const struct ambit_process_decoded_event_v01 *event,
    const char *sensor_instance_id,
    ambit_u64 sequence,
    char *output,
    size_t output_capacity,
    size_t *output_length
)
{
    struct json_builder builder;
    enum ambit_process_event_jsonl_status_v01 status;
    const char *event_kind;

    if (
        event == NULL || sensor_instance_id == NULL || output == NULL
        || output_length == NULL
    )
        return AMBIT_PROCESS_EVENT_JSONL_NULL_ARGUMENT;
    *output_length = 0U;
    if (output_capacity > 0U)
        output[0] = '\0';
    if (sensor_instance_id[0] == '\0')
        return AMBIT_PROCESS_EVENT_JSONL_SENSOR_ID;
    if (sequence == 0U)
        return AMBIT_PROCESS_EVENT_JSONL_SEQUENCE;
    status = validate_event(event);
    if (status != AMBIT_PROCESS_EVENT_JSONL_OK)
        return status;

    builder.output = output;
    builder.capacity = output_capacity;
    builder.length = 0U;
    builder.overflow = 0;
    append_literal(&builder, "{\"payload\":{\"common\":");
    append_common(&builder, &event->common, sensor_instance_id, sequence);
    append_literal(&builder, ",\"event\":");
    switch (event->record_type) {
    case AMBIT_PROCESS_RECORD_FORK:
        append_fork(&builder, &event->event.fork);
        event_kind = "fork";
        break;
    case AMBIT_PROCESS_RECORD_EXEC:
        append_exec(&builder, &event->event.exec);
        event_kind = "exec";
        break;
    case AMBIT_PROCESS_RECORD_EXIT:
        append_exit(&builder, &event->event.exit);
        event_kind = "exit";
        break;
    default:
        return AMBIT_PROCESS_EVENT_JSONL_RECORD_TYPE;
    }
    append_literal(&builder, ",\"event_kind\":\"");
    append_literal(&builder, event_kind);
    append_literal(
        &builder,
        "\"},\"record_kind\":\"event\",\"schema_version\":"
        "\"ambit.process-lifecycle-jsonl/v0.1\"}\n"
    );
    *output_length = builder.length;
    if (
        builder.overflow || output_capacity == 0U
        || builder.length >= output_capacity
    ) {
        if (output_capacity > 0U)
            output[0] = '\0';
        return AMBIT_PROCESS_EVENT_JSONL_BUFFER_TOO_SMALL;
    }
    output[builder.length] = '\0';
    return AMBIT_PROCESS_EVENT_JSONL_OK;
}
