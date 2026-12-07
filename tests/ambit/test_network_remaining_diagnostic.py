"""Real fork/pipe/socket stimuli without fake native map or collector claims."""
import importlib.util
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import json
from dataclasses import replace
from types import SimpleNamespace

import pytest


SOURCE = Path(__file__).resolve().parents[2]/'deploy/ansible/files/network_remaining_diagnostic_v01.py'
spec = importlib.util.spec_from_file_location('network_remaining_diagnostic', SOURCE)
diagnostic = importlib.util.module_from_spec(spec)
spec.loader.exec_module(diagnostic)


@pytest.mark.skipif(not hasattr(os, 'fork'), reason='POSIX fork fixture')
@pytest.mark.parametrize('case', diagnostic.CASES)
@pytest.mark.environment_dependent
def test_actual_fixture_preserves_failed_send_and_blocked_read_continuation(case):
    pipe_read, pipe_write = os.pipe()
    witness_read, witness_write = os.pipe()
    pid = None
    reaped = False
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock, \
             socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
            sock.bind(('127.0.0.1', 0))
            pid = os.fork()
            if pid == 0:
                try:
                    os.close(witness_read)
                    diagnostic.child_call(case, pipe_read, sock, witness_write)
                    os._exit(0)
                except BaseException:
                    os._exit(126)
            os.close(witness_write); witness_write = -1
            if case != 'unconnected-send':
                # No invented workload completion before a read can receive data.
                with pytest.raises(TimeoutError):
                    diagnostic.witness_from(witness_read, 0.05)
                assert os.waitpid(pid, os.WNOHANG) == (0, 0)
                if case == 'blocked-pipe-read':
                    os.write(pipe_write, b'X')
                else:
                    sender.sendto(b'X', sock.getsockname())
            witness = diagnostic.witness_from(witness_read, 3)
            assert diagnostic.wait_child(pid, 3) == 0
            reaped = True
            assert witness['pid'] == pid
            assert witness['fd'] == (pipe_read if case == 'blocked-pipe-read' else sock.fileno())
            assert witness['started'] <= witness['finished']
            if case == 'unconnected-send':
                assert witness['errno'] > 0 and witness['result'] is None
            else:
                assert witness['errno'] == 0 and witness['result'] == '58'
    finally:
        if pid is not None and not reaped:
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
        for fd in (pipe_read, pipe_write, witness_read, witness_write):
            if fd >= 0: os.close(fd)


def test_diagnostic_help_needs_no_cluster_imports_root_or_native_libraries(tmp_path):
    result = subprocess.run([sys.executable, '-I', '-S', str(SOURCE), '--help'],
        cwd=tmp_path, capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr
    assert '--configuration-sha256' in result.stdout


def test_relative_inputs_are_refused_before_access():
    with pytest.raises(ValueError, match='path'):
        diagnostic.trusted_read(Path('relative'), 0o400, 4096)


def correction_fixture():
    from src.ambit.network_socket_peerless_failure_v01 import encode_network_socket_peerless_failure_record_v01
    from tests.ambit.test_network_peerless_failure import failure
    from tests.ambit.test_network_sensor_records import context
    from tests.ambit.test_network_connect_qualification_capture import terminal
    value=failure(result_errno=89)
    raw=encode_network_socket_peerless_failure_record_v01(value)
    ctx=replace(context(),target_cgroup_id=30,started_boot_ns=1)
    actor=SimpleNamespace(pid=100,uid=1000,cgroup_id=30)
    report=dict(case='unconnected-send',recorder_returncode=0,terminal=json.loads(terminal()),
        actor_gid=1000,actor_network_namespace_inode=40,
        witness=dict(pid=100,fd=3,socket_cookie=50,errno=89,started=10,finished=20))
    return report,ctx,raw,actor


def test_correction_assessment_replays_actual_codecs_without_inventing_a_peer():
    result=diagnostic.assess_corrected_case(*correction_fixture())
    assert result['verification']=='pass'
    value,=result['normalized_records']
    assert value['payload']['outcome']=='failed'
    assert value['payload']['remote_endpoint'] is None


@pytest.mark.parametrize('change',['errno','cookie','namespace','gid','actor','loss'])
def test_correction_assessment_rejects_mismatched_native_facts(change):
    report,ctx,raw,actor=correction_fixture()
    if change=='errno': report['witness']['errno']=0
    elif change=='cookie': report['witness']['socket_cookie']=999
    elif change=='namespace': report['actor_network_namespace_inode']=999
    elif change=='gid': report['actor_gid']=999
    elif change=='actor': actor.pid=101
    else: report['terminal']['pending_misses']=1
    with pytest.raises(ValueError): diagnostic.assess_corrected_case(report,ctx,raw,actor)


def test_genuine_open_socket_must_remain_incomplete_without_other_hidden_loss():
    report,ctx,_,actor=correction_fixture()
    report.update(case='blocked-socket-read',recorder_returncode=1)
    terminal=report['terminal']
    for key in terminal:
        if isinstance(terminal[key],int): terminal[key]=0
    terminal.update(disposition='detected-incomplete',runtime_status=80,syscall_entries_observed=1)
    assert diagnostic.assess_corrected_case(report,ctx,b'',actor)['verification']=='pass'
    terminal['pending_misses']=1
    with pytest.raises(ValueError): diagnostic.assess_corrected_case(report,ctx,b'',actor)
