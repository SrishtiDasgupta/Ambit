#define _POSIX_C_SOURCE 200809L

#include "stream_writer_v01.h"
#include "../collector_record_output_v01.h"

#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>


static int valid_name(const char *name)
{
    return name != NULL
        && name[0] != '\0'
        && strcmp(name, ".") != 0
        && strcmp(name, "..") != 0
        && strchr(name, '/') == NULL;
}


static char *copy_string(const char *value)
{
    size_t length = strlen(value) + 1U;
    char *copy = malloc(length);

    if (copy != NULL)
        memcpy(copy, value, length);
    return copy;
}


static void release_strings(struct ambit_process_stream_writer_v01 *writer)
{
    free(writer->partial_name);
    free(writer->final_name);
    free(writer->sensor_instance_id);
    writer->partial_name = NULL;
    writer->final_name = NULL;
    writer->sensor_instance_id = NULL;
}


static void close_descriptors(struct ambit_process_stream_writer_v01 *writer)
{
    if (writer->data_fd >= 0) {
        (void)close(writer->data_fd);
        writer->data_fd = -1;
    }
    if (writer->directory_fd >= 0) {
        (void)close(writer->directory_fd);
        writer->directory_fd = -1;
    }
}


void ambit_process_stream_writer_init_v01(
    struct ambit_process_stream_writer_v01 *writer
)
{
    if (writer == NULL)
        return;
    memset(writer, 0, sizeof(*writer));
    writer->data_fd = -1;
    writer->directory_fd = -1;
    writer->state = AMBIT_PROCESS_STREAM_INITIAL;
}


enum ambit_process_stream_status_v01 ambit_process_stream_writer_open_v01(
    struct ambit_process_stream_writer_v01 *writer,
    const char *directory,
    const char *partial_name,
    const char *final_name
)
{
    struct stat existing;

    if (
        writer == NULL || directory == NULL
        || partial_name == NULL || final_name == NULL
    )
        return AMBIT_PROCESS_STREAM_NULL_ARGUMENT;
    if (writer->state != AMBIT_PROCESS_STREAM_INITIAL)
        return AMBIT_PROCESS_STREAM_STATE;
    if (
        directory[0] == '\0' || !valid_name(partial_name)
        || !valid_name(final_name) || strcmp(partial_name, final_name) == 0
    )
        return AMBIT_PROCESS_STREAM_NAME;

    writer->partial_name = copy_string(partial_name);
    writer->final_name = copy_string(final_name);
    if (writer->partial_name == NULL || writer->final_name == NULL) {
        release_strings(writer);
        return AMBIT_PROCESS_STREAM_IO;
    }
    writer->directory_fd = open(directory, O_RDONLY | O_CLOEXEC);
    if (writer->directory_fd < 0) {
        release_strings(writer);
        return AMBIT_PROCESS_STREAM_IO;
    }
    if (fstatat(writer->directory_fd, final_name, &existing, 0) == 0) {
        close_descriptors(writer);
        release_strings(writer);
        return AMBIT_PROCESS_STREAM_ALREADY_EXISTS;
    }
    if (errno != ENOENT) {
        close_descriptors(writer);
        release_strings(writer);
        return AMBIT_PROCESS_STREAM_IO;
    }
    writer->data_fd = openat(
        writer->directory_fd,
        partial_name,
        O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC,
        0600
    );
    if (writer->data_fd < 0) {
        enum ambit_process_stream_status_v01 status =
            errno == EEXIST
                ? AMBIT_PROCESS_STREAM_ALREADY_EXISTS
                : AMBIT_PROCESS_STREAM_IO;
        close_descriptors(writer);
        release_strings(writer);
        return status;
    }
    writer->state = AMBIT_PROCESS_STREAM_EXPECT_CONTEXT;
    return AMBIT_PROCESS_STREAM_OK;
}


enum ambit_process_stream_status_v01 ambit_process_stream_writer_open_pipe_v01(
    struct ambit_process_stream_writer_v01 *writer,
    int descriptor
)
{
    if (writer == NULL)
        return AMBIT_PROCESS_STREAM_NULL_ARGUMENT;
    if (writer->state != AMBIT_PROCESS_STREAM_INITIAL)
        return AMBIT_PROCESS_STREAM_STATE;
    writer->data_fd = ambit_record_output_pipe_v01(descriptor, -1);
    if (writer->data_fd < 0)
        return AMBIT_PROCESS_STREAM_IO;
    writer->pipe_output = 1;
    writer->state = AMBIT_PROCESS_STREAM_EXPECT_CONTEXT;
    return AMBIT_PROCESS_STREAM_OK;
}


static enum ambit_process_stream_status_v01 write_all(
    struct ambit_process_stream_writer_v01 *writer,
    const char *data,
    size_t length
)
{
    size_t offset = 0U;
#ifdef AMBIT_DELIVERY_BATCH_V01
    if (ambit_delivery_flush(&writer->delivery, ambit_delivery_fd, &writer->data_fd) < 0) {
        writer->userspace_write_failures++;
        writer->state = AMBIT_PROCESS_STREAM_IO_FAILED;
        return AMBIT_PROCESS_STREAM_IO;
    }
#endif

    while (offset < length) {
        ssize_t written = write(writer->data_fd, data + offset, length - offset);

        if (written < 0 && errno == EINTR)
            continue;
        if (written <= 0) {
            writer->userspace_write_failures++;
            writer->state = AMBIT_PROCESS_STREAM_IO_FAILED;
            return AMBIT_PROCESS_STREAM_IO;
        }
        offset += (size_t)written;
    }
    return AMBIT_PROCESS_STREAM_OK;
}


static enum ambit_process_stream_status_v01 serialize_context(
    const struct ambit_process_context_jsonl_v01 *context,
    char **line,
    size_t *line_length
)
{
    char probe[1];
    size_t required = 0U;
    enum ambit_process_control_jsonl_status_v01 status;

    status = ambit_process_context_jsonl_v01(
        context, probe, sizeof(probe), &required
    );
    if (status != AMBIT_PROCESS_CONTROL_JSONL_BUFFER_TOO_SMALL)
        return AMBIT_PROCESS_STREAM_SERIALIZE;
    if (required == SIZE_MAX)
        return AMBIT_PROCESS_STREAM_SERIALIZE;
    *line = malloc(required + 1U);
    if (*line == NULL)
        return AMBIT_PROCESS_STREAM_IO;
    status = ambit_process_context_jsonl_v01(
        context, *line, required + 1U, line_length
    );
    if (status != AMBIT_PROCESS_CONTROL_JSONL_OK) {
        free(*line);
        *line = NULL;
        return AMBIT_PROCESS_STREAM_SERIALIZE;
    }
    return AMBIT_PROCESS_STREAM_OK;
}


static enum ambit_process_stream_status_v01 serialize_health(
    const struct ambit_process_health_jsonl_v01 *health,
    char **line,
    size_t *line_length
)
{
    char probe[1];
    size_t required = 0U;
    enum ambit_process_control_jsonl_status_v01 status;

    status = ambit_process_health_jsonl_v01(
        health, probe, sizeof(probe), &required
    );
    if (status != AMBIT_PROCESS_CONTROL_JSONL_BUFFER_TOO_SMALL)
        return AMBIT_PROCESS_STREAM_SERIALIZE;
    if (required == SIZE_MAX)
        return AMBIT_PROCESS_STREAM_SERIALIZE;
    *line = malloc(required + 1U);
    if (*line == NULL)
        return AMBIT_PROCESS_STREAM_IO;
    status = ambit_process_health_jsonl_v01(
        health, *line, required + 1U, line_length
    );
    if (status != AMBIT_PROCESS_CONTROL_JSONL_OK) {
        free(*line);
        *line = NULL;
        return AMBIT_PROCESS_STREAM_SERIALIZE;
    }
    return AMBIT_PROCESS_STREAM_OK;
}


static enum ambit_process_stream_status_v01 serialize_event(
    const struct ambit_process_decoded_event_v01 *event,
    const char *sensor_instance_id,
    ambit_u64 sequence,
    char **line,
    size_t *line_length
)
{
    char probe[1];
    size_t required = 0U;
    enum ambit_process_event_jsonl_status_v01 status;

    status = ambit_process_event_jsonl_v01(
        event,
        sensor_instance_id,
        sequence,
        probe,
        sizeof(probe),
        &required
    );
    if (status != AMBIT_PROCESS_EVENT_JSONL_BUFFER_TOO_SMALL)
        return AMBIT_PROCESS_STREAM_SERIALIZE;
    if (required == SIZE_MAX)
        return AMBIT_PROCESS_STREAM_SERIALIZE;
    *line = malloc(required + 1U);
    if (*line == NULL)
        return AMBIT_PROCESS_STREAM_IO;
    status = ambit_process_event_jsonl_v01(
        event,
        sensor_instance_id,
        sequence,
        *line,
        required + 1U,
        line_length
    );
    if (status != AMBIT_PROCESS_EVENT_JSONL_OK) {
        free(*line);
        *line = NULL;
        return AMBIT_PROCESS_STREAM_SERIALIZE;
    }
    return AMBIT_PROCESS_STREAM_OK;
}


enum ambit_process_stream_status_v01 ambit_process_stream_writer_context_v01(
    struct ambit_process_stream_writer_v01 *writer,
    const struct ambit_process_context_jsonl_v01 *context
)
{
    char *line = NULL;
    char *sensor_id;
    size_t line_length = 0U;
    enum ambit_process_stream_status_v01 status;

    if (writer == NULL || context == NULL)
        return AMBIT_PROCESS_STREAM_NULL_ARGUMENT;
    if (writer->state != AMBIT_PROCESS_STREAM_EXPECT_CONTEXT)
        return AMBIT_PROCESS_STREAM_STATE;
    status = serialize_context(context, &line, &line_length);
    if (status != AMBIT_PROCESS_STREAM_OK)
        return status;
    sensor_id = copy_string(context->sensor_instance_id);
    if (sensor_id == NULL) {
        free(line);
        return AMBIT_PROCESS_STREAM_IO;
    }
    status = write_all(writer, line, line_length);
    free(line);
    if (status != AMBIT_PROCESS_STREAM_OK) {
        free(sensor_id);
        return status;
    }
    writer->sensor_instance_id = sensor_id;
    writer->started_boot_ns = context->started_boot_ns;
    writer->state = AMBIT_PROCESS_STREAM_EXPECT_STARTED;
    return AMBIT_PROCESS_STREAM_OK;
}


static void health_counters(
    const struct ambit_process_health_jsonl_v01 *health,
    ambit_u64 counters[7]
)
{
    counters[0] = health->kernel_events_observed;
    counters[1] = health->ring_events_submitted;
    counters[2] = health->ring_reservation_failures;
    counters[3] = health->userspace_events_received;
    counters[4] = health->abi_records_rejected;
    counters[5] = health->events_written;
    counters[6] = health->userspace_write_failures;
}


static enum ambit_process_stream_status_v01 check_health(
    const struct ambit_process_stream_writer_v01 *writer,
    const struct ambit_process_health_jsonl_v01 *health
)
{
    ambit_u64 counters[7];
    size_t index;

    if (
        health->sensor_instance_id == NULL
        || writer->sensor_instance_id == NULL
        || strcmp(health->sensor_instance_id, writer->sensor_instance_id) != 0
    )
        return AMBIT_PROCESS_STREAM_IDENTITY;
    if (health->boot_ns < writer->started_boot_ns)
        return AMBIT_PROCESS_STREAM_TIME;
    if (
        health->events_written != writer->events_written
        || health->userspace_write_failures
            != writer->userspace_write_failures
    )
        return AMBIT_PROCESS_STREAM_COUNTERS;
    health_counters(health, counters);
    if (writer->has_health) {
        for (index = 0U; index < 7U; ++index) {
            if (counters[index] < writer->previous_counters[index])
                return AMBIT_PROCESS_STREAM_COUNTERS;
        }
    }
    return AMBIT_PROCESS_STREAM_OK;
}


static void remember_health(
    struct ambit_process_stream_writer_v01 *writer,
    const struct ambit_process_health_jsonl_v01 *health
)
{
    health_counters(health, writer->previous_counters);
    writer->has_health = 1;
}


enum ambit_process_stream_status_v01 ambit_process_stream_writer_started_v01(
    struct ambit_process_stream_writer_v01 *writer,
    const struct ambit_process_health_jsonl_v01 *health
)
{
    char *line = NULL;
    size_t line_length = 0U;
    enum ambit_process_stream_status_v01 status;

    if (writer == NULL || health == NULL)
        return AMBIT_PROCESS_STREAM_NULL_ARGUMENT;
    if (writer->state != AMBIT_PROCESS_STREAM_EXPECT_STARTED)
        return AMBIT_PROCESS_STREAM_STATE;
    if (health->status != AMBIT_PROCESS_HEALTH_STARTED)
        return AMBIT_PROCESS_STREAM_STATE;
    status = check_health(writer, health);
    if (status != AMBIT_PROCESS_STREAM_OK)
        return status;
    status = serialize_health(health, &line, &line_length);
    if (status != AMBIT_PROCESS_STREAM_OK)
        return status;
    status = write_all(writer, line, line_length);
    free(line);
    if (status != AMBIT_PROCESS_STREAM_OK)
        return status;
    if (!writer->pipe_output && fdatasync(writer->data_fd) != 0) {
        writer->userspace_write_failures++;
        writer->state = AMBIT_PROCESS_STREAM_IO_FAILED;
        return AMBIT_PROCESS_STREAM_IO;
    }
    remember_health(writer, health);
    writer->state = AMBIT_PROCESS_STREAM_ACTIVE;
    return AMBIT_PROCESS_STREAM_OK;
}


enum ambit_process_stream_status_v01 ambit_process_stream_writer_event_v01(
    struct ambit_process_stream_writer_v01 *writer,
    const struct ambit_process_decoded_event_v01 *event,
    ambit_u64 sequence
)
{
    char *line = NULL;
    size_t line_length = 0U;
    enum ambit_process_stream_status_v01 status;

    if (writer == NULL || event == NULL)
        return AMBIT_PROCESS_STREAM_NULL_ARGUMENT;
    if (writer->state != AMBIT_PROCESS_STREAM_ACTIVE)
        return AMBIT_PROCESS_STREAM_STATE;
    if (sequence == 0U || sequence <= writer->last_sequence)
        return AMBIT_PROCESS_STREAM_SEQUENCE;
    if (event->common.boot_ns < writer->started_boot_ns)
        return AMBIT_PROCESS_STREAM_TIME;
    status = serialize_event(
        event,
        writer->sensor_instance_id,
        sequence,
        &line,
        &line_length
    );
    if (status != AMBIT_PROCESS_STREAM_OK)
        return status;
#ifdef AMBIT_DELIVERY_BATCH_V01
    status = ambit_delivery_append(&writer->delivery, line, line_length, ambit_delivery_fd, &writer->data_fd) == 0
        ? AMBIT_PROCESS_STREAM_OK : AMBIT_PROCESS_STREAM_IO;
    if (status != AMBIT_PROCESS_STREAM_OK) {
        writer->userspace_write_failures++;
        writer->state = AMBIT_PROCESS_STREAM_IO_FAILED;
    }
#else
    status = write_all(writer, line, line_length);
#endif
    free(line);
    if (status != AMBIT_PROCESS_STREAM_OK)
        return status;
    writer->last_sequence = sequence;
    writer->events_written++;
    return AMBIT_PROCESS_STREAM_OK;
}


enum ambit_process_stream_status_v01 ambit_process_stream_writer_snapshot_v01(
    struct ambit_process_stream_writer_v01 *writer,
    const struct ambit_process_health_jsonl_v01 *health
)
{
    char *line = NULL;
    size_t line_length = 0U;
    enum ambit_process_stream_status_v01 status;

    if (writer == NULL || health == NULL)
        return AMBIT_PROCESS_STREAM_NULL_ARGUMENT;
    if (writer->state != AMBIT_PROCESS_STREAM_ACTIVE)
        return AMBIT_PROCESS_STREAM_STATE;
    if (health->status != AMBIT_PROCESS_HEALTH_COUNTER_SNAPSHOT)
        return AMBIT_PROCESS_STREAM_STATE;
    status = check_health(writer, health);
    if (status != AMBIT_PROCESS_STREAM_OK)
        return status;
    status = serialize_health(health, &line, &line_length);
    if (status != AMBIT_PROCESS_STREAM_OK)
        return status;
    status = write_all(writer, line, line_length);
    free(line);
    if (status != AMBIT_PROCESS_STREAM_OK)
        return status;
    if (!writer->pipe_output && fdatasync(writer->data_fd) != 0) {
        writer->userspace_write_failures++;
        writer->state = AMBIT_PROCESS_STREAM_IO_FAILED;
        return AMBIT_PROCESS_STREAM_IO;
    }
    remember_health(writer, health);
    return AMBIT_PROCESS_STREAM_OK;
}


enum ambit_process_stream_status_v01 ambit_process_stream_writer_finish_v01(
    struct ambit_process_stream_writer_v01 *writer,
    const struct ambit_process_health_jsonl_v01 *health
)
{
    char *line = NULL;
    size_t line_length = 0U;
    enum ambit_process_stream_status_v01 status;

    if (writer == NULL || health == NULL)
        return AMBIT_PROCESS_STREAM_NULL_ARGUMENT;
    if (writer->state != AMBIT_PROCESS_STREAM_ACTIVE)
        return AMBIT_PROCESS_STREAM_STATE;
    if (
        health->status != AMBIT_PROCESS_HEALTH_STOPPED
        && health->status != AMBIT_PROCESS_HEALTH_FAILED
    )
        return AMBIT_PROCESS_STREAM_STATE;
    status = check_health(writer, health);
    if (status != AMBIT_PROCESS_STREAM_OK)
        return status;
    status = serialize_health(health, &line, &line_length);
    if (status != AMBIT_PROCESS_STREAM_OK)
        return status;
    status = write_all(writer, line, line_length);
    free(line);
    if (status != AMBIT_PROCESS_STREAM_OK)
        return status;
    if (!writer->pipe_output && fdatasync(writer->data_fd) != 0) {
        writer->userspace_write_failures++;
        writer->state = AMBIT_PROCESS_STREAM_IO_FAILED;
        return AMBIT_PROCESS_STREAM_IO;
    }
#ifdef AMBIT_DELIVERY_BATCH_V01
    ambit_delivery_report(&writer->delivery);
#endif
    if (close(writer->data_fd) != 0) {
        writer->data_fd = -1;
        writer->state = AMBIT_PROCESS_STREAM_IO_FAILED;
        return AMBIT_PROCESS_STREAM_IO;
    }
    writer->data_fd = -1;
    if (writer->pipe_output) {
        release_strings(writer);
        writer->state = AMBIT_PROCESS_STREAM_FINALIZED;
        return AMBIT_PROCESS_STREAM_OK;
    }
    if (linkat(
        writer->directory_fd,
        writer->partial_name,
        writer->directory_fd,
        writer->final_name,
        0
    ) != 0) {
        writer->state = AMBIT_PROCESS_STREAM_IO_FAILED;
        return errno == EEXIST
            ? AMBIT_PROCESS_STREAM_ALREADY_EXISTS
            : AMBIT_PROCESS_STREAM_IO;
    }
    if (fsync(writer->directory_fd) != 0) {
        writer->state = AMBIT_PROCESS_STREAM_IO_FAILED;
        return AMBIT_PROCESS_STREAM_IO;
    }
    if (unlinkat(writer->directory_fd, writer->partial_name, 0) != 0) {
        writer->state = AMBIT_PROCESS_STREAM_IO_FAILED;
        return AMBIT_PROCESS_STREAM_IO;
    }
    if (fsync(writer->directory_fd) != 0) {
        writer->state = AMBIT_PROCESS_STREAM_IO_FAILED;
        return AMBIT_PROCESS_STREAM_IO;
    }
    (void)close(writer->directory_fd);
    writer->directory_fd = -1;
    release_strings(writer);
    writer->state = AMBIT_PROCESS_STREAM_FINALIZED;
    return AMBIT_PROCESS_STREAM_OK;
}


enum ambit_process_stream_status_v01 ambit_process_stream_writer_abort_v01(
    struct ambit_process_stream_writer_v01 *writer
)
{
    int failed = 0;

    if (writer == NULL)
        return AMBIT_PROCESS_STREAM_NULL_ARGUMENT;
    if (
        writer->state == AMBIT_PROCESS_STREAM_INITIAL
        || writer->state == AMBIT_PROCESS_STREAM_FINALIZED
        || writer->state == AMBIT_PROCESS_STREAM_ABORTED
    )
        return AMBIT_PROCESS_STREAM_STATE;
    if (writer->data_fd >= 0) {
#ifdef AMBIT_DELIVERY_BATCH_V01
        if (ambit_delivery_flush(&writer->delivery, ambit_delivery_fd, &writer->data_fd) != 0)
            failed = 1;
        ambit_delivery_report(&writer->delivery);
#endif
        if (!writer->pipe_output && fdatasync(writer->data_fd) != 0)
            failed = 1;
        if (close(writer->data_fd) != 0)
            failed = 1;
        writer->data_fd = -1;
    }
    if (writer->directory_fd >= 0) {
        if (close(writer->directory_fd) != 0)
            failed = 1;
        writer->directory_fd = -1;
    }
    release_strings(writer);
    writer->state = AMBIT_PROCESS_STREAM_ABORTED;
    return failed ? AMBIT_PROCESS_STREAM_IO : AMBIT_PROCESS_STREAM_OK;
}
