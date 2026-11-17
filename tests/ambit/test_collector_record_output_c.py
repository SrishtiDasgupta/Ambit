"""Compile and execute the shared inherited-pipe transport, without eBPF."""
from pathlib import Path
import os
import shutil
import subprocess

import pytest


@pytest.fixture(scope='module')
def output_harness(tmp_path_factory):
    compiler = shutil.which('cc')
    if compiler is None:
        pytest.skip('C compiler unavailable')
    root = Path(__file__).resolve().parents[2]
    directory = tmp_path_factory.mktemp('collector-output-c')
    source = directory / 'transport.c'
    source.write_text(r'''
#define _POSIX_C_SOURCE 200809L
#include "collector_record_output_v01.h"
#include <stdio.h>
int main(int argc, char **argv) {
    int output=0, owned, ready=-1;
    const char bytes[]="record\nrecord\n";
    if (ambit_record_output_option_v01(&argc,argv,&output)!=0) return 64;
    if (argc!=2) return 65;
    if (strcmp(argv[1],"legacy")==0) return output==0 ? 0 : 66;
    if (output==0) return 67;
    if (strcmp(argv[1],"alias")==0) ready=output;
    owned=ambit_record_output_pipe_v01(output,ready);
    if (owned<0) return 68;
    if (ambit_record_output_sync_v01(owned,1)!=0) return 69;
    if (write(owned,bytes,sizeof(bytes)-1U)!=(ssize_t)(sizeof(bytes)-1U)) {
        (void)close(owned);
        return errno==EPIPE ? 70 : 71;
    }
    if (close(owned)!=0 || fcntl(output,F_GETFD)<0) return 72;
    return 0;
}
''')
    binary = directory / 'transport'
    result = subprocess.run([compiler, '-std=c11', '-Wall', '-Wextra', '-Werror', '-pedantic',
        '-I', str(root / 'src/ambit/sensors'), str(source), '-o', str(binary)],
        capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    return binary


def test_pipe_mode_emits_exact_records_and_keeps_original_descriptor(output_harness):
    read_fd, write_fd = os.pipe()
    try:
        result = subprocess.run([str(output_harness), 'pipe', '--record-output-fd', str(write_fd)],
            pass_fds=(write_fd,), timeout=5)
        assert result.returncode == 0
        os.close(write_fd)
        write_fd = -1
        assert os.read(read_fd, 1024) == b'record\nrecord\n'
        assert os.read(read_fd, 1024) == b''
    finally:
        os.close(read_fd)
        if write_fd >= 0:
            os.close(write_fd)


def test_broken_pipe_is_a_reportable_write_failure_not_signal_death(output_harness):
    read_fd, write_fd = os.pipe()
    os.close(read_fd)
    try:
        result = subprocess.run([str(output_harness), 'pipe', '--record-output-fd', str(write_fd)],
            pass_fds=(write_fd,), timeout=5)
        assert result.returncode == 70
    finally:
        os.close(write_fd)


@pytest.mark.parametrize('mode', ['alias', 'read-end', 'nonblocking', 'regular'])
def test_unsafe_output_endpoints_are_rejected(output_harness, tmp_path, mode):
    read_fd, write_fd = os.pipe()
    file_fd = os.open(tmp_path / 'not-a-pipe', os.O_CREAT | os.O_WRONLY, 0o600)
    try:
        target = read_fd if mode == 'read-end' else file_fd if mode == 'regular' else write_fd
        if mode == 'nonblocking':
            os.set_blocking(target, False)
        result = subprocess.run([str(output_harness), 'alias' if mode == 'alias' else 'pipe',
            '--record-output-fd', str(target)], pass_fds=(target,), timeout=5)
        assert result.returncode == 68
    finally:
        for descriptor in (read_fd, write_fd, file_fd):
            os.close(descriptor)


@pytest.mark.parametrize('value', ['0', '2', '-1', '+3', '03', ' 3', '3x', '999999999999999999999'])
def test_bad_fd_arguments_are_refused(output_harness, value):
    assert subprocess.run([str(output_harness), 'pipe', '--record-output-fd', value],
        timeout=5).returncode == 64


def test_duplicate_option_is_refused_and_legacy_is_unchanged(output_harness):
    assert subprocess.run([str(output_harness), 'legacy'], timeout=5).returncode == 0
    assert subprocess.run([str(output_harness), 'pipe', '--record-output-fd', '3',
        '--record-output-fd', '4'], timeout=5).returncode == 64
