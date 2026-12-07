"""Real C/socket/process controls for a nonblocking observer transport boundary.

These are transport controls, not Slurm-hook or native collector qualification.
"""
from pathlib import Path
import errno
import shutil
import socket
import subprocess
import tempfile

import pytest


ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope='module')
def notice_caller(tmp_path_factory):
    compiler = shutil.which('cc')
    if compiler is None:
        pytest.skip('C compiler is unavailable')
    folder = tmp_path_factory.mktemp('observer-notice-c')
    driver = folder / 'caller.c'
    driver.write_text(r'''
#include "observer_notice_v01.h"
#include <errno.h>
#include <stdio.h>
#include <string.h>
int main(int argc, char **argv)
{
    int diagnostic_errno = 0;
    enum ambit_observer_notice_result result;
    FILE *work;
    if (argc != 4)
        return 20;
    errno = EDOM;
    result = ambit_observer_notice_send(argv[1], argv[3], strlen(argv[3]),
                                        &diagnostic_errno);
    if (errno != EDOM)
        return 23;
    /* A real side effect after observer failure; its result is independent. */
    work = fopen(argv[2], "wx");
    if (work == NULL)
        return 21;
    if (fputs("actual-work-result\n", work) < 0 || fclose(work) != 0)
        return 22;
    printf("%d %d\n", (int)result, diagnostic_errno);
    return 0;
}
''')
    executable = folder / 'caller'
    source = ROOT / 'src/ambit/slurm_spank'
    built = subprocess.run([compiler, '-std=c11', '-Wall', '-Wextra', '-Werror',
        '-pedantic', '-I', str(source), str(driver), str(source / 'observer_notice_v01.c'),
        '-o', str(executable)], capture_output=True, text=True)
    assert built.returncode == 0, built.stderr
    return executable


@pytest.fixture
def endpoint():
    # Avoid pytest's potentially long paths exceeding sockaddr_un.sun_path.
    with tempfile.TemporaryDirectory(prefix='aon-') as folder:
        yield str(Path(folder) / 's')


def run_caller(executable, endpoint, result_file, payload):
    result = subprocess.run([str(executable), endpoint, str(result_file), payload],
                            capture_output=True, text=True, timeout=3)
    assert result.returncode == 0, result.stderr
    assert result_file.read_bytes() == b'actual-work-result\n'
    return tuple(int(value) for value in result.stdout.split())


def test_actual_work_finishes_without_receiver_or_acknowledgement(notice_caller, endpoint, tmp_path):
    status, diagnostic_errno = run_caller(notice_caller, endpoint, tmp_path / 'work', 'fixture')
    assert status == 1 and diagnostic_errno == errno.ENOENT


@pytest.mark.environment_dependent
def test_one_exact_notice_is_queued_without_waiting_for_reader(notice_caller, endpoint, tmp_path):
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as receiver:
        receiver.bind(endpoint)
        payload = '{"event":"fixture","sequence":1}\n'
        # No reader or responder runs until the caller has already completed.
        assert run_caller(notice_caller, endpoint, tmp_path / 'work', payload) == (0, 0)
        receiver.settimeout(0.1)
        assert receiver.recv(65536) == payload.encode()
        with pytest.raises(socket.timeout):
            receiver.recv(65536)  # No hidden retry/duplicate.


@pytest.mark.environment_dependent
def test_full_receiver_queue_does_not_hold_or_fail_work(notice_caller, endpoint, tmp_path):
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as receiver:
        receiver.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
        receiver.bind(endpoint)
        payload = b'fixture'
        queued = 0
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as filler:
            filler.setblocking(False)
            for _ in range(10000):
                try:
                    # Fill with the caller's exact message size; a smaller
                    # caller message must not fit in leftover byte capacity.
                    assert filler.sendto(payload, endpoint) == len(payload)
                    queued += 1
                except OSError as error:
                    if error.errno not in {errno.EAGAIN, errno.EWOULDBLOCK, errno.ENOBUFS}:
                        raise
                    break
            else:
                pytest.fail('could not establish the queue-full fault stimulus')
        assert queued > 0
        receiver.settimeout(0.2)
        assert receiver.recv(65536, socket.MSG_PEEK) == payload
        status, diagnostic_errno = run_caller(notice_caller, endpoint, tmp_path / 'work', 'fixture')
        assert status == 1
        assert diagnostic_errno in {errno.EAGAIN, errno.EWOULDBLOCK, errno.ENOBUFS}
        # Draining the receiver must restore delivery. This distinguishes the
        # injected overload from a broken endpoint or generic permission error.
        receiver.setblocking(False)
        drained = 0
        while True:
            try:
                assert receiver.recv(65536) == payload
                drained += 1
            except BlockingIOError:
                break
        assert drained == queued
        assert run_caller(notice_caller, endpoint, tmp_path / 'work-after-drain', 'fixture') == (0, 0)
        receiver.settimeout(0.1)
        assert receiver.recv(65536) == payload


@pytest.mark.environment_dependent
def test_oversized_notice_is_not_truncated_or_sent(notice_caller, endpoint, tmp_path):
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as receiver:
        receiver.bind(endpoint)
        assert run_caller(notice_caller, endpoint, tmp_path / 'work', 'x' * 61441) == (1, errno.EMSGSIZE)
        receiver.settimeout(0.1)
        with pytest.raises(socket.timeout):
            receiver.recv(65536)


def test_wrong_endpoint_type_does_not_stop_work(notice_caller, endpoint, tmp_path):
    Path(endpoint).write_bytes(b'not-a-socket')
    status, diagnostic_errno = run_caller(notice_caller, endpoint, tmp_path / 'work', 'fixture')
    assert status == 1 and diagnostic_errno != 0
    assert Path(endpoint).read_bytes() == b'not-a-socket'
