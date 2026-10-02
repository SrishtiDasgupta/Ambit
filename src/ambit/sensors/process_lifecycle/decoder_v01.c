#include "decoder_v01.h"

#include <string.h>


static int bytes_are_zero(const ambit_u8 *bytes, size_t count)
{
    size_t index;

    for (index = 0; index < count; ++index) {
        if (bytes[index] != 0U)
            return 0;
    }
    return 1;
}


static enum ambit_process_decode_status_v01 validate_bytes(
    const ambit_u8 *bytes,
    size_t length,
    size_t capacity
)
{
    if (length == 0U || length > capacity)
        return AMBIT_PROCESS_DECODE_LENGTH;
    if (!bytes_are_zero(bytes + length, capacity - length))
        return AMBIT_PROCESS_DECODE_UNUSED_BYTES;
    return AMBIT_PROCESS_DECODE_OK;
}


static enum ambit_process_decode_status_v01 validate_common(
    const struct ambit_process_event_header_v01 *header
)
{
    if (!bytes_are_zero(header->reserved, sizeof(header->reserved)))
        return AMBIT_PROCESS_DECODE_RESERVED;
    if (header->pid == 0U || header->tgid == 0U)
        return AMBIT_PROCESS_DECODE_VALUE;
    return validate_bytes(
        header->comm,
        header->comm_len,
        sizeof(header->comm)
    );
}


static void copy_common(
    const struct ambit_process_event_header_v01 *source,
    struct ambit_process_decoded_common_v01 *destination
)
{
    destination->boot_ns = source->boot_ns;
    destination->cgroup_id = source->cgroup_id;
    destination->cpu = source->cpu;
    destination->pid = source->pid;
    destination->tgid = source->tgid;
    destination->uid = source->uid;
    destination->gid = source->gid;
    destination->comm_len = source->comm_len;
    memcpy(destination->comm, source->comm, source->comm_len);
}


static enum ambit_process_decode_status_v01 decode_fork(
    const void *data,
    struct ambit_process_decoded_event_v01 *output
)
{
    struct ambit_process_fork_record_v01 record;
    enum ambit_process_decode_status_v01 status;

    memcpy(&record, data, sizeof(record));
    if (!bytes_are_zero(record.reserved, sizeof(record.reserved)))
        return AMBIT_PROCESS_DECODE_RESERVED;
    if (record.parent_pid == 0U || record.child_pid == 0U)
        return AMBIT_PROCESS_DECODE_VALUE;
    status = validate_bytes(
        record.parent_comm,
        record.parent_comm_len,
        sizeof(record.parent_comm)
    );
    if (status != AMBIT_PROCESS_DECODE_OK)
        return status;
    status = validate_bytes(
        record.child_comm,
        record.child_comm_len,
        sizeof(record.child_comm)
    );
    if (status != AMBIT_PROCESS_DECODE_OK)
        return status;

    copy_common(&record.header, &output->common);
    output->event.fork.parent_pid = record.parent_pid;
    output->event.fork.child_pid = record.child_pid;
    output->event.fork.parent_comm_len = record.parent_comm_len;
    output->event.fork.child_comm_len = record.child_comm_len;
    memcpy(
        output->event.fork.parent_comm,
        record.parent_comm,
        record.parent_comm_len
    );
    memcpy(
        output->event.fork.child_comm,
        record.child_comm,
        record.child_comm_len
    );
    return AMBIT_PROCESS_DECODE_OK;
}


static enum ambit_process_decode_status_v01 decode_exec(
    const void *data,
    struct ambit_process_decoded_event_v01 *output
)
{
    struct ambit_process_exec_record_v01 record;
    enum ambit_process_decode_status_v01 status;

    memcpy(&record, data, sizeof(record));
    if (!bytes_are_zero(record.reserved, sizeof(record.reserved)))
        return AMBIT_PROCESS_DECODE_RESERVED;
    if (record.pid == 0U || record.old_pid == 0U)
        return AMBIT_PROCESS_DECODE_VALUE;
    if (record.filename_truncated > 1U)
        return AMBIT_PROCESS_DECODE_VALUE;
    if (
        record.filename_truncated == 1U
        && record.filename_len != AMBIT_PROCESS_EXEC_FILENAME_CAPACITY
    )
        return AMBIT_PROCESS_DECODE_VALUE;
    status = validate_bytes(
        record.filename,
        record.filename_len,
        sizeof(record.filename)
    );
    if (status != AMBIT_PROCESS_DECODE_OK)
        return status;

    copy_common(&record.header, &output->common);
    output->event.exec.pid = record.pid;
    output->event.exec.old_pid = record.old_pid;
    output->event.exec.filename_len = record.filename_len;
    output->event.exec.filename_truncated = record.filename_truncated;
    memcpy(
        output->event.exec.filename,
        record.filename,
        record.filename_len
    );
    return AMBIT_PROCESS_DECODE_OK;
}


static enum ambit_process_decode_status_v01 decode_exit(
    const void *data,
    struct ambit_process_decoded_event_v01 *output
)
{
    struct ambit_process_exit_record_v01 record;
    enum ambit_process_decode_status_v01 status;

    memcpy(&record, data, sizeof(record));
    if (!bytes_are_zero(record.reserved, sizeof(record.reserved)))
        return AMBIT_PROCESS_DECODE_RESERVED;
    if (record.pid == 0U)
        return AMBIT_PROCESS_DECODE_VALUE;
    status = validate_bytes(record.comm, record.comm_len, sizeof(record.comm));
    if (status != AMBIT_PROCESS_DECODE_OK)
        return status;

    copy_common(&record.header, &output->common);
    output->event.exit.pid = record.pid;
    output->event.exit.priority = record.priority;
    output->event.exit.comm_len = record.comm_len;
    memcpy(output->event.exit.comm, record.comm, record.comm_len);
    return AMBIT_PROCESS_DECODE_OK;
}


enum ambit_process_decode_status_v01 ambit_process_decode_v01(
    const void *data,
    size_t data_size,
    struct ambit_process_decoded_event_v01 *output
)
{
    struct ambit_process_event_header_v01 header;
    size_t expected_size;
    enum ambit_process_decode_status_v01 status;

    if (output != NULL)
        memset(output, 0, sizeof(*output));
    if (data == NULL || output == NULL)
        return AMBIT_PROCESS_DECODE_NULL_ARGUMENT;
    if (data_size < sizeof(header))
        return AMBIT_PROCESS_DECODE_TOO_SHORT;

    memcpy(&header, data, sizeof(header));
    if (header.abi_version != AMBIT_PROCESS_ABI_VERSION)
        return AMBIT_PROCESS_DECODE_VERSION;

    switch (header.record_type) {
    case AMBIT_PROCESS_RECORD_FORK:
        expected_size = sizeof(struct ambit_process_fork_record_v01);
        break;
    case AMBIT_PROCESS_RECORD_EXEC:
        expected_size = sizeof(struct ambit_process_exec_record_v01);
        break;
    case AMBIT_PROCESS_RECORD_EXIT:
        expected_size = sizeof(struct ambit_process_exit_record_v01);
        break;
    default:
        return AMBIT_PROCESS_DECODE_RECORD_TYPE;
    }
    if (header.record_size != expected_size || data_size != expected_size)
        return AMBIT_PROCESS_DECODE_RECORD_SIZE;

    status = validate_common(&header);
    if (status != AMBIT_PROCESS_DECODE_OK)
        return status;

    output->record_type = header.record_type;
    switch (header.record_type) {
    case AMBIT_PROCESS_RECORD_FORK:
        status = decode_fork(data, output);
        break;
    case AMBIT_PROCESS_RECORD_EXEC:
        status = decode_exec(data, output);
        break;
    case AMBIT_PROCESS_RECORD_EXIT:
        status = decode_exit(data, output);
        break;
    default:
        status = AMBIT_PROCESS_DECODE_RECORD_TYPE;
        break;
    }
    if (status != AMBIT_PROCESS_DECODE_OK)
        memset(output, 0, sizeof(*output));
    return status;
}
