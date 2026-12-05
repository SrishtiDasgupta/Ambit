"""Execute the production context writer on real files and pipes, without eBPF."""
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

from src.ambit.storage.json_trusted_successful_exec import decode_trusted_successful_exec_record


@pytest.fixture(scope='module', params=(False, True), ids=('direct', 'batched'))
def context_writer(tmp_path_factory, request):
    compiler = shutil.which('cc')
    if compiler is None:
        pytest.skip('C compiler unavailable')
    root = Path(__file__).resolve().parents[2]
    sensors = root / 'src/ambit/sensors'
    lifecycle = sensors / 'process_lifecycle'
    production = (lifecycle / 'successful_exec_collector_v01.c').read_text()
    # Compile the actual writer and its real serializer; only kernel startup is absent.
    options = production[production.index('struct options {'):production.index('struct collector {')]
    write_all = production[production.index('static int write_all('):production.index('static int publish_noreplace(')]
    append_context = production[production.index('static int append_stream('):production.index('static int valid_record(')]
    if request.param:
        write_all = ''
    directory = tmp_path_factory.mktemp('successful-exec-context-c')
    source = directory / 'context.c'
    source.write_text(r'''
#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
static unsigned int sync_calls;
static int sync_fail;
static int checked_sync(int descriptor) {
    ++sync_calls;
    if (sync_fail) { errno=EIO; return -1; }
    return fsync(descriptor);
}
#define fsync checked_sync
#include "collector_record_output_v01.h"
#ifdef AMBIT_DELIVERY_BATCH_V01
#include "collector_delivery_batch_v01.h"
#endif
#include "json_writer_v01.h"
#include "successful_exec_abi_v01.h"
#define AMBIT_SUCCESS_LINE_CAPACITY 4096U
#define AMBIT_SUCCESS_SCHEMA "ambit.trusted-successful-exec/v0.2"
''' + options + r'''
struct collector {
    const struct options *options;
    int stream_fd;
#ifdef AMBIT_DELIVERY_BATCH_V01
    struct ambit_delivery_batch_v01 delivery;
#endif
    ambit_success_u64 target_cgroup_id;
};
''' + write_all + append_context + r'''
int main(int argc, char **argv) {
    struct options options={0};
    struct collector collector={0};
    int result;
    if (argc!=4) return 64;
    options.run_id="context-output-test";
    options.source_host="white-lion-node4";
    options.boot_id="11111111-1111-4111-8111-111111111111";
    options.producer_instance_id="22222222-2222-4222-8222-222222222222";
    options.target_cgroup="/sys/fs/cgroup";
    options.scope_match=AMBIT_SUCCESSFUL_EXEC_SCOPE_TARGET_AND_DESCENDANTS;
    options.record_output_fd=atoi(argv[2]) ? atoi(argv[1]) : 0;
    collector.options=&options;
    collector.target_cgroup_id=42U;
    collector.stream_fd=options.record_output_fd
        ? ambit_record_output_pipe_v01(options.record_output_fd,-1) : atoi(argv[1]);
    if (collector.stream_fd<0) return 65;
    sync_fail=atoi(argv[3]);
    result=append_context(&collector);
    fprintf(stderr,"sync_calls=%u\n",sync_calls);
    if (options.record_output_fd) (void)close(collector.stream_fd);
    return result==0 ? 0 : 73;
}
''')
    binary = directory / 'context'
    compiled = subprocess.run([compiler, '-std=c11', '-Wall', '-Wextra', '-Werror', '-pedantic',
        *(['-DAMBIT_DELIVERY_BATCH_V01'] if request.param else []), '-I', str(sensors), '-I', str(lifecycle), str(source),
        str(lifecycle / 'json_writer_v01.c'), '-o', str(binary)],
        capture_output=True, text=True, timeout=30)
    assert compiled.returncode == 0, compiled.stderr
    return binary


def test_success_context_pipe_and_file_have_identical_decodable_bytes(context_writer, tmp_path):
    path = tmp_path / 'context.jsonl'
    with path.open('xb') as output:
        file_result = subprocess.run([str(context_writer), str(output.fileno()), '0', '0'],
            pass_fds=(output.fileno(),), capture_output=True, timeout=5)
    assert file_result.returncode == 0, file_result.stderr
    assert file_result.stderr == b'sync_calls=1\n'
    read_fd, write_fd = os.pipe()
    try:
        pipe_result = subprocess.run([str(context_writer), str(write_fd), '1', '0'],
            pass_fds=(write_fd,), capture_output=True, timeout=5)
        assert pipe_result.returncode == 0, pipe_result.stderr
        assert pipe_result.stderr == b'sync_calls=0\n'
        os.close(write_fd)
        write_fd = -1
        payload = os.read(read_fd, 8192)
        assert os.read(read_fd, 8192) == b''
        assert payload == path.read_bytes()
        record = decode_trusted_successful_exec_record(payload)
        assert record.target_cgroup_id == 42
        assert json.loads(payload)['record_kind'] == 'context'
    finally:
        os.close(read_fd)
        if write_fd >= 0:
            os.close(write_fd)


def test_success_context_file_sync_failure_is_not_suppressed(context_writer, tmp_path):
    with (tmp_path / 'failed-sync.jsonl').open('xb') as output:
        result = subprocess.run([str(context_writer), str(output.fileno()), '0', '1'],
            pass_fds=(output.fileno(),), capture_output=True, timeout=5)
    assert result.returncode == 73
    assert result.stderr == b'sync_calls=1\n'


def test_success_context_broken_pipe_is_reported_without_signal_death(context_writer):
    read_fd, write_fd = os.pipe()
    os.close(read_fd)
    try:
        result = subprocess.run([str(context_writer), str(write_fd), '1', '0'],
            pass_fds=(write_fd,), capture_output=True, timeout=5)
        assert result.returncode == 73
        assert result.stderr == b'sync_calls=0\n'
    finally:
        os.close(write_fd)
