"""Compile the native handoff and exercise real pipes, threads and byte custody."""
import json
from pathlib import Path
import shutil
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[2]
HARNESS = r'''
#define _POSIX_C_SOURCE 200809L
#include "src/ambit/sensors/collector_async_output_v01.h"
#include <assert.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <sys/wait.h>

struct sink { int fd, mode, calls, entered, release; };
static ssize_t sink_write(void *opaque, const void *data, size_t size) {
    struct sink *s = opaque;
    sigset_t mask;
    assert(pthread_sigmask(SIG_SETMASK, NULL, &mask) == 0);
    assert(sigismember(&mask, SIGTERM) == 1 && sigismember(&mask, SIGINT) == 1);
    s->calls++;
    if ((s->mode == 1 || s->mode == 8) && s->calls == 1) {
        char token;
        assert(write(s->entered, "1", 1) == 1);
        assert(read(s->release, &token, 1) == 1);
    }
    if (s->mode == 2 && s->calls == 1) { errno = EINTR; return -1; }
    if (s->mode == 3) {
        if (s->calls > 1) { errno = ENOSPC; return -1; }
        size = 5;
    }
    if (s->mode == 4) return 0;
    if ((s->mode == 2 || s->mode == 9) && size > 3) size = 3;
    return write(s->fd, data, size);
}
int main(int argc, char **argv) {
    struct ambit_async_output_v01 q;
    struct sink sink;
    unsigned char payload[16], output[1024], fill[4096];
    int stream[2], entered[2], release[2], mode, original;
    size_t length = 0;
    ssize_t got;
    char token;
    sigset_t mask_before, mask_after;
    unsigned int index, block;
    assert(argc == 2); mode = atoi(argv[1]);
    assert(pipe(stream) == 0 && pipe(entered) == 0 && pipe(release) == 0);
    assert(signal(SIGPIPE, SIG_IGN) != SIG_ERR);
    memset(&sink, 0, sizeof(sink));
    sink.fd = stream[1]; sink.mode = mode;
    sink.entered = entered[1]; sink.release = release[0];
    original = fcntl(stream[1], F_GETFL); assert(original >= 0);
    if (mode == 5) { close(stream[0]); stream[0] = -1; }
    if (mode == 6) {
        memset(fill, 1, sizeof(fill));
        assert(fcntl(stream[1], F_SETFL, original | O_NONBLOCK) == 0);
        while (write(stream[1], fill, sizeof(fill)) > 0) { }
        assert(errno == EAGAIN || errno == EWOULDBLOCK);
        assert(fcntl(stream[1], F_SETFL, original) == 0);
    }
    assert(pthread_sigmask(SIG_SETMASK, NULL, &mask_before) == 0);
    assert(ambit_async_start_v01(&q, stream[1], 16, mode == 9 ? 67U : 64U,
        mode == 6 ? 40U : 5000U, sink_write, &sink) == 0);
    assert(pthread_sigmask(SIG_SETMASK, NULL, &mask_after) == 0);
    assert(sigismember(&mask_before, SIGTERM) == sigismember(&mask_after, SIGTERM));
    assert(sigismember(&mask_before, SIGINT) == sigismember(&mask_after, SIGINT));
    assert(fcntl(stream[1], F_GETFL) & O_NONBLOCK);
    for (index = 0; index < 16; index++) payload[index] = (unsigned char)index;
    assert(ambit_async_append_v01(&q, payload, 16) == 0);
    if (mode == 1) {
        /* Writer is definitely inside a held sink. Producer admission must
         * proceed without waiting for that sink, up to the declared bound. */
        assert(read(entered[0], &token, 1) == 1);
        for (index = 0; index < 3; index++) assert(ambit_async_append_v01(&q, payload, 16) == 0);
        assert(ambit_async_append_v01(&q, payload, 16) == -1);
        assert(q.overflow_failures == 1);
        assert(write(release[1], "1", 1) == 1);
    }
    if (mode == 8) {
        /* A held 16-byte write plus48 one-byte admissions must fill64 actual
         * bytes, not exhaust a fixed slot count after a handful of requests. */
        assert(read(entered[0], &token, 1) == 1);
        for (index = 0; index < 48; index++)
            assert(ambit_async_append_v01(&q, payload + index % 16, 1) == 0);
        assert(q.high_water_bytes == 64);
        assert(ambit_async_append_v01(&q, payload, 1) == -1);
        assert(q.overflow_failures == 1);
        assert(write(release[1], "1", 1) == 1);
    }
    if (mode == 7 || mode == 9) {
        /* Wrap repeatedly while retaining distinct bytes. Mode9 uses a67-byte
         * ring so both admission and writes cross unaligned wrap boundaries.
         * Receiving each block supplies deterministic pacing, not a sleep. */
        for (block = 0; block < 32; block++) {
            size_t received = 0;
            while (received < 16) {
                got = read(stream[0], output + length, 16 - received);
                assert(got > 0); received += (size_t)got; length += (size_t)got;
            }
            if (block < 31) {
                for (index = 0; index < 16; index++) payload[index] = (unsigned char)(block + 1 + index);
                assert(ambit_async_append_v01(&q, payload, 16) == 0);
            }
        }
    }
    assert(ambit_async_finish_v01(&q) == 0);
    /* Darwin may add an internal flag on F_SETFL. Check the transport flags
     * that this API owns, rather than assuming every kernel bit is immutable. */
    assert((fcntl(stream[1], F_GETFL) & (O_NONBLOCK | O_ACCMODE))
        == (original & (O_NONBLOCK | O_ACCMODE)));
    assert(ambit_async_append_v01(&q, payload, 16) == -1);
    assert(ambit_async_finish_v01(&q) == -1);
    assert(q.high_water_bytes <= 64);
    close(stream[1]);
    if (stream[0] >= 0) {
        if (mode == 6) {
            /* The full pipe belongs to the test; its preload is not evidence. */
            while (read(stream[0], fill, sizeof(fill)) > 0) { }
        } else {
            while ((got = read(stream[0], output + length, sizeof(output) - length)) > 0)
                length += (size_t)got;
            assert(got == 0);
        }
        close(stream[0]);
    }
    if (mode == 0 || mode == 1 || mode == 2 || mode == 7 || mode == 8 || mode == 9) {
        assert(q.write_failed == 0 && q.shutdown_timeouts == 0);
        assert(length == (mode == 1 || mode == 8 ? 64U : mode == 7 || mode == 9 ? 512U : 16U));
        for (index = 0; index < length; index++)
            assert(output[index] == (mode == 7 || mode == 9 ? (unsigned char)(index / 16 + index % 16) : payload[index % 16]));
    } else {
        assert(q.write_failed == 1);
        if (mode == 3) { assert(length == 5 && memcmp(output, payload, 5) == 0); }
        if (mode == 4 || mode == 5 || mode == 6) assert(q.bytes_written == 0);
        if (mode == 6) {
            assert(q.shutdown_timeouts == 1);
            assert(q.poll_wait_calls > 0 && q.poll_wait_nanoseconds > 0 && q.poll_clock_errors == 0);
        }
    }
    assert(q.bytes_written == (mode == 6 ? 0 : length));
    printf("{\"accepted_bytes\":%llu,\"written_bytes\":%llu,\"overflow\":%llu,\"failed\":%d,\"timeouts\":%llu}\n",
        (unsigned long long)q.accepted_bytes, (unsigned long long)q.bytes_written,
        (unsigned long long)q.overflow_failures, q.write_failed,
        (unsigned long long)q.shutdown_timeouts);
    ambit_async_destroy_v01(&q);
    close(entered[0]); close(entered[1]); close(release[0]); close(release[1]);
    /* Invalid startup never changes an existing descriptor. */
    assert(pipe(stream) == 0);
    original = fcntl(stream[1], F_GETFL);
    assert(ambit_async_start_v01(&q, stream[0], 16, 64, 40, sink_write, &sink) == -1);
    assert(ambit_async_start_v01(&q, stream[1], 16, 8, 40, sink_write, &sink) == -1);
    assert(fcntl(stream[1], F_GETFL) == original);
    close(stream[0]); close(stream[1]);
    return 0;
}
'''


@pytest.fixture(scope='module', params=['-O0', '-O2'])
def native_handoff(tmp_path_factory, request):
    compiler = shutil.which('cc')
    if compiler is None:
        pytest.skip('C compiler required')
    directory = tmp_path_factory.mktemp('native-handoff')
    source = directory / 'harness.c'
    source.write_text(HARNESS)
    binary = directory / 'harness'
    result = subprocess.run([compiler, '-std=c11', request.param, '-pthread', '-Wall', '-Wextra',
        '-Werror', '-pedantic', '-I', str(ROOT), str(source), '-o', str(binary)],
        capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    return binary


@pytest.mark.parametrize('mode', range(10), ids=['clean', 'held-sink-and-overflow',
    'short-writes-and-eintr', 'partial-enospc', 'zero-write', 'reader-disappears',
    'stalled-shutdown', 'wraparound-order', 'small-batches-use-byte-budget', 'unaligned-wrap-and-short-writes'])
def test_native_queue_preserves_prefix_order_and_refuses_hidden_loss(native_handoff, mode):
    result = subprocess.run([str(native_handoff), str(mode)], capture_output=True, text=True, timeout=5)
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report['accepted_bytes'] == (64 if mode in (1, 8) else 512 if mode in (7, 9) else 16)
    assert report['overflow'] == (1 if mode in (1, 8) else 0)
    assert report['failed'] == int(mode in (3, 4, 5, 6))
