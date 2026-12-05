#ifndef AMBIT_COLLECTOR_ASYNC_OUTPUT_V01_H
#define AMBIT_COLLECTOR_ASYNC_OUTPUT_V01_H

/* Single producer, single writer. A collector can opt into waiting for space
 * inside its ring callback. Only the producer thread reads its stop flag. */
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <pthread.h>
#include <signal.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

struct ambit_async_output_v01 {
    pthread_mutex_t mutex;
    pthread_cond_t wake;
    pthread_t worker;
    unsigned char *data;
    size_t capacity_bytes, block_bytes, head, tail, queued_bytes, high_water_bytes;
    uint64_t accepted_bytes, bytes_written, overflow_failures, shutdown_timeouts;
    uint64_t poll_wait_calls, poll_wait_nanoseconds, poll_clock_errors;
    struct timespec close_at;
    unsigned int shutdown_ms;
    int descriptor, original_flags, closing, joined, write_failed;
    const volatile sig_atomic_t *stop_requested;
    uint64_t pressure_waits;
    int waiting_for_space, drain_started;
    clockid_t wake_clock;
    ssize_t (*sink)(void *, const void *, size_t);
    void *sink_context;
};

static inline int ambit_async_expired_v01(struct ambit_async_output_v01 *queue)
{
    struct timespec now, started;
    int closing;
    uint64_t elapsed;
    (void)pthread_mutex_lock(&queue->mutex);
    closing = queue->closing || queue->drain_started;
    started = queue->close_at;
    (void)pthread_mutex_unlock(&queue->mutex);
    if (!closing)
        return 0;
    if (clock_gettime(CLOCK_MONOTONIC, &now) != 0)
        return -1;
    elapsed = (uint64_t)now.tv_sec * 1000000000U + (uint64_t)now.tv_nsec
        - ((uint64_t)started.tv_sec * 1000000000U + (uint64_t)started.tv_nsec);
    return elapsed >= (uint64_t)queue->shutdown_ms * 1000000U ? 1 : 0;
}

static inline void *ambit_async_worker_v01(void *opaque)
{
    struct ambit_async_output_v01 *queue = opaque;
    for (;;) {
        size_t offset = 0U, size, index;
        int failed = 0;
        (void)pthread_mutex_lock(&queue->mutex);
        while (queue->queued_bytes == 0U && !queue->closing && !queue->write_failed)
            (void)pthread_cond_wait(&queue->wake, &queue->mutex);
        if (queue->write_failed || (queue->closing && queue->queued_bytes == 0U)) {
            (void)pthread_mutex_unlock(&queue->mutex);
            break;
        }
        index = queue->head;
        size = queue->queued_bytes;
        if (size > queue->block_bytes)
            size = queue->block_bytes;
        if (size > queue->capacity_bytes - index)
            size = queue->capacity_bytes - index;
        (void)pthread_mutex_unlock(&queue->mutex);
        /* In-flight bytes remain occupied until their complete prefix is
         * written. Producer copies into other free bytes, never this interval. */
        while (offset < size) {
            ssize_t written;
            int expired = ambit_async_expired_v01(queue);
            if (expired != 0) {
                if (expired > 0)
                    queue->shutdown_timeouts++;
                failed = 1;
                break;
            }
            written = queue->sink(queue->sink_context,
                queue->data + index + offset, size - offset);
            if (written < 0 && errno == EINTR)
                continue;
            if (written < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) {
                struct pollfd ready = {queue->descriptor, POLLOUT, 0};
                struct timespec before = {0, 0}, after = {0, 0};
                uint64_t start_ns, end_ns;
                int timed = clock_gettime(CLOCK_MONOTONIC, &before) == 0;
                int status = poll(&ready, 1U, 20);
                int saved_errno = errno;
                if (clock_gettime(CLOCK_MONOTONIC, &after) != 0)
                    timed = 0;
                start_ns = (uint64_t)before.tv_sec * 1000000000U + (uint64_t)before.tv_nsec;
                end_ns = (uint64_t)after.tv_sec * 1000000000U + (uint64_t)after.tv_nsec;
                queue->poll_wait_calls++;
                if (timed && end_ns >= start_ns)
                    queue->poll_wait_nanoseconds += end_ns - start_ns;
                else
                    queue->poll_clock_errors++;
                errno = saved_errno;
                if (status < 0 && saved_errno != EINTR) {
                    failed = 1;
                    break;
                }
                continue;
            }
            if (written <= 0 || (size_t)written > size - offset) {
                failed = 1;
                break;
            }
            offset += (size_t)written;
            queue->bytes_written += (uint64_t)written;
        }
        (void)pthread_mutex_lock(&queue->mutex);
        if (failed) {
            queue->write_failed = 1;
            (void)pthread_cond_broadcast(&queue->wake);
            (void)pthread_mutex_unlock(&queue->mutex);
            break;
        }
        queue->head = (queue->head + size) % queue->capacity_bytes;
        queue->queued_bytes -= size;
        if (queue->waiting_for_space)
            (void)pthread_cond_signal(&queue->wake);
        (void)pthread_mutex_unlock(&queue->mutex);
    }
    return NULL;
}

static inline int ambit_async_start_v01(struct ambit_async_output_v01 *queue,
    int descriptor, size_t block_bytes, size_t budget_bytes, unsigned int shutdown_ms,
    ssize_t (*sink)(void *, const void *, size_t), void *context)
{
    struct stat info;
    sigset_t blocked, previous;
    int flags;
    if (queue == NULL || sink == NULL || block_bytes == 0U || budget_bytes < block_bytes
        || budget_bytes > 64U * 1024U * 1024U
        || shutdown_ms == 0U || shutdown_ms > 5000U || fstat(descriptor, &info) != 0)
        return -1;
    flags = fcntl(descriptor, F_GETFL);
    if (flags < 0 || !S_ISFIFO(info.st_mode) || info.st_uid != geteuid()
        || (flags & O_ACCMODE) != O_WRONLY)
        return -1;
    memset(queue, 0, sizeof(*queue));
    queue->capacity_bytes = budget_bytes;
    queue->block_bytes = block_bytes;
    queue->shutdown_ms = shutdown_ms;
    queue->descriptor = descriptor;
    queue->original_flags = flags;
    queue->sink = sink;
    queue->sink_context = context;
    queue->data = malloc(budget_bytes);
    if (queue->data == NULL)
        goto allocation_failed;
    if (pthread_mutex_init(&queue->mutex, NULL) != 0)
        goto allocation_failed;
    pthread_condattr_t attr;
    if (pthread_condattr_init(&attr) != 0)
        goto mutex_failed;
    queue->wake_clock = CLOCK_REALTIME;
#if defined(__linux__)
    if (pthread_condattr_setclock(&attr, CLOCK_MONOTONIC) != 0) {
        (void)pthread_condattr_destroy(&attr);
        goto mutex_failed;
    }
    queue->wake_clock = CLOCK_MONOTONIC;
#endif
    flags = pthread_cond_init(&queue->wake, &attr);
    (void)pthread_condattr_destroy(&attr);
    if (flags != 0)
        goto mutex_failed;
    flags = queue->original_flags;
    if (fcntl(descriptor, F_SETFL, flags | O_NONBLOCK) != 0)
        goto condition_failed;
    (void)sigemptyset(&blocked);
    (void)sigaddset(&blocked, SIGTERM);
    (void)sigaddset(&blocked, SIGINT);
    if (pthread_sigmask(SIG_BLOCK, &blocked, &previous) != 0) {
        (void)fcntl(descriptor, F_SETFL, flags);
        goto condition_failed;
    }
    /* The existing stop handler belongs to the collector main thread. The
     * writer inherits these two signals blocked, then the caller restores its
     * original mask before returning. No workload signal mask is touched. */
    flags = pthread_create(&queue->worker, NULL, ambit_async_worker_v01, queue);
    (void)pthread_sigmask(SIG_SETMASK, &previous, NULL);
    if (flags != 0) {
        (void)fcntl(descriptor, F_SETFL, queue->original_flags);
        goto condition_failed;
    }
    return 0;
condition_failed:
    (void)pthread_cond_destroy(&queue->wake);
mutex_failed:
    (void)pthread_mutex_destroy(&queue->mutex);
allocation_failed:
    free(queue->data);
    return -1;
}

static inline int ambit_async_append_v01(struct ambit_async_output_v01 *queue,
    const void *data, size_t size)
{
    int result = -1;
    if (data == NULL || size == 0U || size > queue->block_bytes)
        return -1;
    (void)pthread_mutex_lock(&queue->mutex);
    while (queue->stop_requested && !queue->closing && !queue->write_failed
            && size > queue->capacity_bytes - queue->queued_bytes) {
        struct timespec until;
        int rc;
        if (!queue->waiting_for_space) {
            queue->waiting_for_space = 1;
            ++queue->pressure_waits;
        }
        /* The normal drain is signalled by the writer. Periodic wakeups also
         * let the main thread notice SIGTERM when the pipe is stalled. */
        if (*queue->stop_requested && !queue->drain_started) {
            if (clock_gettime(CLOCK_MONOTONIC, &queue->close_at) != 0) {
                queue->write_failed = 1;
                break;
            }
            queue->drain_started = 1;
        }
        if (clock_gettime(queue->wake_clock, &until) != 0) {
            queue->write_failed = 1;
            break;
        }
        until.tv_nsec += 20000000L;
        if (until.tv_nsec >= 1000000000L) {
            ++until.tv_sec;
            until.tv_nsec -= 1000000000L;
        }
        rc = pthread_cond_timedwait(&queue->wake, &queue->mutex, &until);
        if (rc != 0 && rc != ETIMEDOUT) {
            queue->write_failed = 1;
            break;
        }
    }
    queue->waiting_for_space = 0;
    if (!queue->closing && !queue->write_failed && queue->overflow_failures == 0U) {
        if (size > queue->capacity_bytes - queue->queued_bytes) {
            queue->overflow_failures++;
        } else {
            size_t first = queue->capacity_bytes - queue->tail;
            if (first > size)
                first = size;
            memcpy(queue->data + queue->tail, data, first);
            if (first < size)
                memcpy(queue->data, (const unsigned char *)data + first, size - first);
            queue->tail = (queue->tail + size) % queue->capacity_bytes;
            queue->queued_bytes += size;
            queue->accepted_bytes += size;
            if (queue->queued_bytes > queue->high_water_bytes)
                queue->high_water_bytes = queue->queued_bytes;
            (void)pthread_cond_signal(&queue->wake);
            result = 0;
        }
    }
    (void)pthread_mutex_unlock(&queue->mutex);
    return result;
}

static inline int ambit_async_finish_v01(struct ambit_async_output_v01 *queue)
{
    if (queue->joined)
        return -1;
    (void)pthread_mutex_lock(&queue->mutex);
    if (!queue->drain_started && clock_gettime(CLOCK_MONOTONIC, &queue->close_at) != 0)
        queue->write_failed = 1;
    queue->closing = 1;
    (void)pthread_cond_signal(&queue->wake);
    (void)pthread_mutex_unlock(&queue->mutex);
    if (pthread_join(queue->worker, NULL) != 0)
        return -1; /* Caller must exit without freeing possibly live state. */
    queue->joined = 1;
    return fcntl(queue->descriptor, F_SETFL, queue->original_flags) == 0 ? 0 : -1;
}

static inline void ambit_async_destroy_v01(struct ambit_async_output_v01 *queue)
{
    if (!queue->joined)
        return;
    (void)pthread_cond_destroy(&queue->wake);
    (void)pthread_mutex_destroy(&queue->mutex);
    free(queue->data);
}

#endif
