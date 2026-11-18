"""Compile the actual collector with a controlled runtime, using real output files.

This exercises userspace transport and shutdown, not Linux hook qualification.
"""
from pathlib import Path
import json
import os
import shutil
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[2]
COLLECTOR = ROOT / "src/ambit/sensors/filesystem/filesystem_collector_v01.c"


@pytest.mark.parametrize('variable,selection', [
    ('AMBIT_FILESYSTEM_COLLECTOR_OPTIMIZATION', value) for value in ['1', '3', '-O2', '2 -fanything']
] + [('AMBIT_FILESYSTEM_COLLECTOR_WRITE_TIMING', value) for value in ['yes', '2', '1 -fanything']]
  + [('AMBIT_FILESYSTEM_COLLECTOR_ASYNC_OUTPUT', value) for value in ['yes', '2', '1 -fanything']])
def test_build_rejects_unsupported_options_before_creating_artifacts(tmp_path, variable, selection):
    scripts = tmp_path / 'scripts'
    scripts.mkdir()
    script = scripts / 'prepare_filesystem_collector_v01.sh'
    shutil.copy2(ROOT / 'scripts' / script.name, script)
    result = subprocess.run([str(script), 'rejected-optimization'], capture_output=True,
        text=True, timeout=5, env={**os.environ, variable: selection})
    assert result.returncode == 2
    assert variable + ' must be ' in result.stderr
    assert not (tmp_path / 'build').exists()

HARNESS = r'''
#define _POSIX_C_SOURCE 200809L
#if defined(__APPLE__)
#define _DARWIN_C_SOURCE 1
#endif
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/wait.h>
#include <time.h>
static int data_fd = -1, calls, mode, gate_read = -1, gate_write = -1;
static size_t emitted_bytes;
#if defined(AMBIT_FILESYSTEM_WRITE_TIMING_V01)
static int test_clock_gettime(clockid_t clock_id, struct timespec *value) {
    if (mode == 10 || mode == 11) { errno = EINTR; return -1; }
    return clock_gettime(clock_id, value);
}
#define clock_gettime test_clock_gettime
#endif
static ssize_t counted_write(int fd, const void *data, size_t size) {
    ssize_t result;
    if (fd != data_fd) return write(fd, data, size);
    calls++;
    if (mode == 12 && calls == 1) {
        char token;
        /* Hold the native sink until the runtime has completed its tiny polls.
         * This cannot be implemented by sleeping the event-producing thread. */
        assert(read(gate_read, &token, 1) == 1);
    }
    if (mode == 9 && calls == 1) {
        /* Controlled off-CPU delay inside the test transport, followed by the
         * real pipe write. This tests clock accounting, not a kernel stall cause. */
        struct timespec hold = {0, 50000000L};
        assert(nanosleep(&hold, NULL) == 0);
    }
    if (mode == 1 && calls == 1) { errno = EINTR; return -1; }
    if (mode == 2 || mode == 11) {
        if (calls > 1) { errno = ENOSPC; return -1; }
        size = 672U + 13U;
    }
    if (mode == 3) { errno = EPIPE; return -1; }
    if (mode == 6) return 0;
    if (mode == 4 && size > 31U) size = 31U;
    result = write(fd, data, size);
    if (result > 0) emitted_bytes += (size_t)result;
    return result;
}
#define write counted_write
#define main collector_main
#include "COLLECTOR_PATH"
#undef main
#undef write
static struct ambit_filesystem_runtime_config_v01 selected;
static unsigned int offered;
static void emit(struct ambit_filesystem_runtime_v01 *state, unsigned int count) {
    unsigned int index;
    for (index = 0; index < count; index++) {
        struct ambit_filesystem_open_record_v01 record;
        memset(&record, 0, sizeof(record));
        record.abi_version = AMBIT_FILESYSTEM_ABI_VERSION_V01;
        record.record_type = AMBIT_FILESYSTEM_RECORD_OPEN_V01;
        record.record_size = sizeof(record);
        record.pid = record.tgid = ++offered;
        record.comm[0] = 'x'; record.comm_length = 1;
        if (mode == 5 && offered == 3U) record.abi_version = 0;
        state->userspace_events_received++;
        if (selected.record(selected.record_context, &record,
                mode == 7 && offered == 3U ? 1U : sizeof(record)) != 0) {
            state->callback_failed = 1; break;
        }
    }
}
enum ambit_filesystem_runtime_status_v01 ambit_filesystem_runtime_start_v01(
    const struct ambit_filesystem_runtime_config_v01 *config,
    struct ambit_filesystem_runtime_v01 *state) {
    selected = *config; memset(state, 0, sizeof(*state)); state->active = 1;
    data_fd = ((struct output_state *)config->record_context)->descriptor;
    return AMBIT_FILESYSTEM_RUNTIME_OK;
}
enum ambit_filesystem_runtime_status_v01 ambit_filesystem_runtime_poll_v01(
    struct ambit_filesystem_runtime_v01 *state, int timeout) {
    (void)timeout;
    if (mode == 12) {
        emit(state, 1U);
        if (offered == 2048U) stopping = 1;
        return state->callback_failed ? AMBIT_FILESYSTEM_RUNTIME_CALLBACK : AMBIT_FILESYSTEM_RUNTIME_OK;
    }
    /* 101 records force a full batch and a partial poll-boundary batch. */
    emit(state, 101U); stopping = 1;
    return state->callback_failed ? AMBIT_FILESYSTEM_RUNTIME_CALLBACK : AMBIT_FILESYSTEM_RUNTIME_OK;
}
enum ambit_filesystem_runtime_status_v01 ambit_filesystem_runtime_stop_v01(
    struct ambit_filesystem_runtime_v01 *state,
    struct ambit_filesystem_runtime_result_v01 *result) {
    struct ambit_filesystem_kernel_counters_v01 *kernel = &result->kernel;
    if (mode == 12) assert(write(gate_write, "1", 1) == 1);
    /* The runtime may deliver records after polling ends, while detaching/draining. */
    if (!state->callback_failed) emit(state, 3U);
    result->userspace_events_received = state->userspace_events_received;
    kernel->syscall_entries_observed = kernel->syscall_exits_observed = offered;
    kernel->kernel_operations_observed = kernel->ring_events_submitted = offered;
    state->active = 0;
    return state->callback_failed ? AMBIT_FILESYSTEM_RUNTIME_CALLBACK : AMBIT_FILESYSTEM_RUNTIME_OK;
}
int main(int argc, char **argv) {
    int ready[2], result, stream[2], gate[2], child_status, count = 10;
    pid_t child = -1;
    char fd_text[32], stream_text[32], token;
    char *args[] = {"collector", "/object", "/cgroup", "1", "exact",
        "4194304", "1000", NULL, NULL, fd_text, NULL, NULL, NULL};
    assert(argc == 4); mode = atoi(argv[1]); args[7] = argv[2]; args[8] = argv[3];
    if (mode == 12) {
        assert(pipe(gate) == 0); gate_read = gate[0]; gate_write = gate[1];
    }
    assert(pipe(ready) == 0);
    assert(snprintf(fd_text, sizeof(fd_text), "%d", ready[1]) > 0);
    if (mode == 8 || mode == 9 || mode == 12) {
        assert(pipe(stream) == 0); child = fork(); assert(child >= 0);
        if (child == 0) {
            unsigned char bytes[4096]; ssize_t received;
            int destination = open(argv[2], O_WRONLY | O_CREAT | O_EXCL, 0600);
            assert(destination >= 0); close(stream[1]);
            if (mode == 12) { close(gate_read); close(gate_write); }
            while ((received = read(stream[0], bytes, sizeof(bytes))) > 0) {
                size_t offset = 0U;
                while (offset < (size_t)received) {
                    ssize_t saved = write(destination, bytes + offset, (size_t)received - offset);
                    assert(saved > 0); offset += (size_t)saved;
                }
            }
            assert(received == 0); close(destination); close(stream[0]); _exit(0);
        }
        close(stream[0]); count = 12;
        assert(snprintf(stream_text, sizeof(stream_text), "%d", stream[1]) > 0);
        args[10] = "--record-output-fd"; args[11] = stream_text;
    }
    result = collector_main(count, args);
    if (mode == 12) { close(gate_read); close(gate_write); }
    if (child > 0) {
        close(stream[1]); assert(waitpid(child, &child_status, 0) == child);
        assert(WIFEXITED(child_status) && WEXITSTATUS(child_status) == 0);
    }
    assert(read(ready[0], &token, 1) == 1 && token == '1'); close(ready[0]);
    printf("%d %d %zu\n", result, calls, emitted_bytes);
    return 0;
}
'''


@pytest.fixture(scope="module", params=[("-O0", False, False), ("-O2", False, False),
                ("-O2", True, False), ("-O2", False, True), ("-O2", True, True)],
                ids=["unoptimized", "optimized", "diagnostic-timing", "native-queue", "native-queue-timing"])
def collector(tmp_path_factory, request):
    compiler = shutil.which("cc")
    if compiler is None:
        pytest.skip("C compiler required")
    directory = tmp_path_factory.mktemp("filesystem-collector-batch")
    optimization, timing, asynchronous = request.param
    source = directory / "harness.c"
    binary = directory / (("async-" if asynchronous else "") + ("timing-harness" if timing else "harness"))
    source.write_text(HARNESS.replace("COLLECTOR_PATH", str(COLLECTOR)))
    flags = ['-DAMBIT_FILESYSTEM_WRITE_TIMING_V01=1'] if timing else []
    if asynchronous:
        flags += ['-pthread', '-DAMBIT_FILESYSTEM_ASYNC_OUTPUT_V01=1']
    compiled = subprocess.run([compiler, "-std=c11", optimization, *flags, "-Wall", "-Wextra", "-Werror", "-pedantic",
                               str(source), "-o", str(binary)], capture_output=True, text=True)
    assert compiled.returncode == 0, compiled.stderr
    return binary


@pytest.mark.parametrize("mode", range(12), ids=["clean", "interrupted", "partial-enospc",
    "broken-pipe", "short-writes", "malformed", "zero-write", "short-record", "real-pipe", "held-pipe",
    "clock-failure", "clock-failure-with-enospc"])
def test_actual_collector_preserves_records_and_reports_transport_failures(collector, tmp_path, mode):
    raw, terminal = tmp_path / "records", tmp_path / "terminal.json"
    completed = subprocess.run([str(collector), str(mode), str(raw), str(terminal)],
                               check=True, capture_output=True, text=True, timeout=10)
    code, calls, byte_count = map(int, completed.stdout.splitlines()[-1].split())
    report = json.loads(terminal.read_bytes())
    payload = raw.read_bytes()
    timing_lines = [line for line in completed.stdout.splitlines()
                    if line.startswith('AMBIT_FILESYSTEM_WRITE_TIMING_V01 ')]
    assert bool(timing_lines) == collector.name.endswith('timing-harness')
    asynchronous = [json.loads(line.split(' ', 1)[1]) for line in completed.stdout.splitlines()
        if line.startswith('AMBIT_FILESYSTEM_ASYNC_OUTPUT_V01 ')]
    assert bool(asynchronous) == (collector.name.startswith('async-') and mode in (8, 9))
    if asynchronous:
        assert len(asynchronous) == 1
        queue = asynchronous[0]
        assert queue['accepted_bytes'] == queue['written_bytes'] == len(payload)
        assert queue['maximum_queued_bytes'] <= queue['capacity_bytes'] <= 16 * 1024**2
        assert queue['overflow_failures'] == queue['write_failed'] == queue['shutdown_timeouts'] == 0
        assert queue['memory_bytes_are_durable'] is False
    if timing_lines:
        assert len(timing_lines) == 1
        timing = json.loads(timing_lines[0].split(' ', 1)[1])
        assert timing['schema_version'] == 'ambit.filesystem-write-timing/v0.1'
        assert timing['write_calls'] == calls
        assert timing['completed_bytes'] == len(payload)
        if mode in (10, 11):
            assert timing['timed_calls'] == 0 and timing['clock_errors'] == calls
        else:
            assert timing['timed_calls'] == calls and timing['clock_errors'] == 0
        assert timing['clock_resolution_available'] is True
        allowance = timing['wall_clock_resolution_nanoseconds'] + timing['cpu_clock_resolution_nanoseconds']
        assert 0 <= timing['cpu_nanoseconds'] <= timing['wall_nanoseconds'] + allowance * calls
        assert 0 <= timing['cpu_nanoseconds_of_longest_write'] <= timing['maximum_write_wall_nanoseconds'] + allowance
        if mode == 9:
            assert timing['maximum_write_wall_nanoseconds'] >= 20_000_000
            assert timing['wall_nanoseconds'] - timing['cpu_nanoseconds'] >= 10_000_000
    assert len(payload) == byte_count
    assert report["events_written"] == len(payload) // 672
    if mode in (0, 1, 4, 8, 9, 10):
        assert code == 0 and report["disposition"] == "clean"
        assert report["events_written"] == 104
        if mode == 0:
            assert calls == 3  # 64, 37, then three stop/drain records
        if mode == 1:
            assert calls == 4
    else:
        assert code == 1 and report["disposition"] == "detected-incomplete"
        if mode in (2, 11):
            assert len(payload) == 685 and report["events_written"] == 1
            assert calls == 2 and report["userspace_write_failures"] == 1
        if mode in (3, 6):
            assert payload == b"" and calls == 1
            assert report["userspace_write_failures"] == 1
        if mode in (5, 7):
            assert report["abi_records_rejected"] == 1 and len(payload) == 1344


def test_batching_preserves_identical_bytes_across_short_and_interrupted_writes(collector, tmp_path):
    outputs = []
    for mode in (0, 1, 4, 8, 9):
        raw, terminal = tmp_path / f"raw-{mode}", tmp_path / f"terminal-{mode}"
        subprocess.run([str(collector), str(mode), str(raw), str(terminal)], check=True,
                       capture_output=True, timeout=10)
        outputs.append(raw.read_bytes())
    assert all(payload == outputs[0] for payload in outputs)
    import struct
    import sys
    order = "<" if sys.byteorder == "little" else ">"
    expected = bytearray()
    for pid in range(1, 105):
        record = bytearray(672)
        struct.pack_into(order + "HHI", record, 0, 1, 1, 672)
        struct.pack_into(order + "II", record, 76, pid, pid)
        record[135] = 1  # comm_length, followed by the fixed command buffer
        record[136] = ord("x")
        expected.extend(record)
    assert outputs[0] == expected


def test_native_handoff_accepts_thousands_of_tiny_polls_while_writer_is_held(collector, tmp_path):
    if not collector.name.startswith('async-'):
        pytest.skip('this control requires the explicitly asynchronous collector')
    raw, terminal = tmp_path / 'raw', tmp_path / 'terminal.json'
    result = subprocess.run([str(collector), '12', str(raw), str(terminal)],
        capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr
    code, _, written = map(int, result.stdout.splitlines()[-1].split())
    report = json.loads(terminal.read_bytes())
    queue = json.loads(next(line.split(' ', 1)[1] for line in result.stdout.splitlines()
        if line.startswith('AMBIT_FILESYSTEM_ASYNC_OUTPUT_V01 ')))
    assert code == 0 and report['disposition'] == 'clean'
    assert report['kernel_operations_observed'] == report['events_written'] == 2051
    assert written == queue['accepted_bytes'] == queue['written_bytes'] == 2051 * 672
    assert queue['overflow_failures'] == queue['write_failed'] == queue['shutdown_timeouts'] == 0
    import struct
    import sys
    order = '<' if sys.byteorder == 'little' else '>'
    expected = bytearray()
    for pid in range(1, 2052):
        record = bytearray(672)
        struct.pack_into(order + 'HHI', record, 0, 1, 1, 672)
        struct.pack_into(order + 'II', record, 76, pid, pid)
        record[135], record[136] = 1, ord('x')
        expected.extend(record)
    assert raw.read_bytes() == expected
