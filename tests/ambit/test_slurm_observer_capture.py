"""Actual process/pipe/file lifecycle controls; these do not load Linux BPF."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import pytest

from src.ambit.slurm_observer_capture import decode_capture_profile, run_passive_node_capture


def artifact(path, content, executable=False):
    path.write_bytes(content)
    path.chmod(0o555 if executable else 0o444)
    return str(path), hashlib.sha256(content).hexdigest()


def profile(tmp_path, *, process_mode='normal', success_mode='normal', budget=1048576):
    # These programs implement only the native process/ready protocol. Their
    # deliberately non-sensor output must never establish valid kernel evidence.
    source = '''#!PYTHON
import os,signal,sys,time
from pathlib import Path
a=sys.argv
root=Path(a[a.index('--output-directory')+1])
partial=root/a[a.index('--partial-name')+1]
final=root/a[a.index('--final-name')+1]
fd=int(a[a.index('--ready-fd')+1])
stopped=False
def stop(*_):
    global stopped
    stopped=True
signal.signal(signal.SIGTERM,stop)
with partial.open('xb') as output:
    output.write(b'fixture-only-not-native-evidence\\n'); output.flush()
    if 'MODE' == 'fill-before-ready':
        output.write(b'x'*65536); output.flush()
        while not stopped: time.sleep(.01)
    elif 'MODE' == 'never-ready':
        while not stopped: time.sleep(.01)
    else:
        os.write(fd,b'TOKEN'); os.close(fd)
        if 'MODE' == 'exit-after-ready':
            while not (root.parent.parent/'release-test-fault').exists() and not stopped: time.sleep(.01)
            if not stopped: sys.exit(9)
        if 'MODE' == 'fill-budget':
            while not (root.parent.parent/'release-test-fault').exists() and not stopped: time.sleep(.01)
            if not stopped:
                output.write(b'x'*65536); output.flush()
        while not stopped: time.sleep(.01)
partial.rename(final)
'''
    result = dict(schema_version='ambit.slurm-observer-capture-profile/v0.1',
                  cluster_name='test-cluster', capture_cgroup=str(tmp_path / 'existing-cgroup'),
                  maximum_seconds=5, maximum_output_bytes=budget,
                  readiness_timeout_seconds=1, stop_timeout_seconds=2)
    Path(result['capture_cgroup']).mkdir()
    for role, mode, token in (('process_collector', process_mode, r'ambit-process-collector-ready-v0.1\n'),
                              ('successful_exec_collector', success_mode, r'ready\n')):
        payload = source.replace('PYTHON', sys.executable).replace('MODE', mode).replace('TOKEN', token).encode()
        result[role], result[role + '_sha256'] = artifact(tmp_path / role, payload, True)
    for role in ('process_bpf', 'successful_exec_bpf'):
        result[role], result[role + '_sha256'] = artifact(tmp_path / role, b'fixture BPF input')
    probe = ('#!' + sys.executable + '\nprint("ambit-cgroup-id-v0.1 123")\n').encode()
    result['cgroup_probe'], result['cgroup_probe_sha256'] = artifact(tmp_path / 'probe', probe, True)
    return decode_capture_profile((json.dumps(result, sort_keys=True, separators=(',', ':')) + '\n').encode())


def subject(path):
    return subprocess.Popen([sys.executable, '-I', '-S', '-c',
        'import pathlib,sys,time; p=pathlib.Path(sys.argv[1]); '
        'p.write_text("started"); time.sleep(.35); p.write_text("real-work-result")', str(path)])


def test_collectors_are_ready_before_notification_and_only_their_own_processes_are_stopped(tmp_path):
    config = profile(tmp_path)
    work = []
    destination = tmp_path / 'capture'
    def ready(binding):
        assert len(binding['collector_pids']) == 2
        assert all((destination / role / 'events.jsonl.partial').is_file() for role in ('process', 'success'))
        work.append(subject(tmp_path / 'work'))
    report = run_passive_node_capture(config, destination, session_id='native-control',
        trusted_uid=os.geteuid(), on_ready=ready,
        stop_requested=lambda: bool(work) and work[0].poll() is not None)
    assert work[0].wait(timeout=3) == 0
    assert (tmp_path / 'work').read_text() == 'real-work-result'
    assert report['collector_exit_codes'] == {'process': 0, 'success': 0}
    assert report['capture_lifecycle_complete'] is True
    assert report['measurement_complete'] is False
    assert report['source_semantic_verification'] == 'pending-independent-replay'
    assert report['workflow_attribution'] == 'not-established'
    assert report['capture_scope'] == 'target_and_descendants'
    assert (destination / 'SHA256SUMS').is_file()
    for line in (destination / 'SHA256SUMS').read_text().splitlines():
        digest, name = line.split('  ', 1)
        assert hashlib.sha256((destination / name).read_bytes()).hexdigest() == digest
    assert (destination / 'process/collector.stderr').read_bytes() == b''


def test_collector_exit_cannot_fail_or_cancel_independent_work_or_stop_its_peer_early(tmp_path):
    config = profile(tmp_path, success_mode='exit-after-ready')
    work = []
    started = time.monotonic()
    def ready(_):
        work.append(subject(tmp_path / 'work'))
        (tmp_path / 'release-test-fault').write_bytes(b'fault after subject release')
    report = run_passive_node_capture(config, tmp_path / 'capture', session_id='native-control',
        trusted_uid=os.geteuid(), on_ready=ready,
        stop_requested=lambda: bool(work) and work[0].poll() is not None)
    assert time.monotonic() - started >= .3
    assert work[0].wait(timeout=3) == 0
    assert (tmp_path / 'work').read_text() == 'real-work-result'
    assert report['collector_exit_codes'] == {'process': 0, 'success': 9}
    assert report['capture_lifecycle_complete'] is False
    assert report['collector_failures']['success']['returncode'] == 9
    assert (tmp_path / 'capture/success/events.jsonl.partial').exists()


def test_capture_storage_budget_stops_collectors_but_independent_work_finishes(tmp_path):
    config = profile(tmp_path, success_mode='fill-budget', budget=4096)
    work = []
    def ready(_):
        work.append(subject(tmp_path / 'work'))
        (tmp_path / 'release-test-fault').write_bytes(b'fault after subject release')
    report = run_passive_node_capture(config, tmp_path / 'capture', session_id='native-control',
        trusted_uid=os.geteuid(), on_ready=ready)
    assert work[0].wait(timeout=3) == 0
    assert (tmp_path / 'work').read_text() == 'real-work-result'
    assert report['stop_reason'] == 'capture-output-budget'
    assert report['capture_lifecycle_complete'] is False
    assert report['observed_output_bytes'] > 4096
    assert report['budget_enforcement'] == 'observer-polled-soft-limit'


def test_readiness_failure_cleans_up_only_started_collectors_and_never_notifies_ready(tmp_path):
    config = profile(tmp_path, success_mode='never-ready')
    notifications = []
    report = run_passive_node_capture(config, tmp_path / 'capture', session_id='native-control',
        trusted_uid=os.geteuid(), on_ready=lambda _: notifications.append(True))
    assert notifications == []
    assert report['stop_reason'] == 'setup-failed'
    assert report['capture_lifecycle_complete'] is False
    assert set(report['collector_exit_codes']) == {'process', 'success'}


def test_output_allowance_is_checked_while_waiting_for_readiness(tmp_path):
    config = profile(tmp_path, success_mode='fill-before-ready', budget=4096)
    notifications = []
    report = run_passive_node_capture(config, tmp_path / 'capture', session_id='native-control',
        trusted_uid=os.geteuid(), on_ready=lambda _: notifications.append(True))
    assert notifications == []
    assert report['setup_ready'] is False
    assert report['capture_lifecycle_complete'] is False
    assert report['budget_exceeded'] is True
    assert any('allowance' in error['detail'] for error in report['errors'])


def test_changed_artifact_is_refused_before_any_collector_or_ready_notification(tmp_path):
    config = profile(tmp_path)
    path = Path(config['successful_exec_bpf'])
    path.chmod(0o600)
    path.write_bytes(b'changed')
    path.chmod(0o444)
    with pytest.raises(ValueError, match='artifact'):
        run_passive_node_capture(config, tmp_path / 'capture', session_id='native-control',
                                 trusted_uid=os.geteuid())
    assert not (tmp_path / 'capture').exists()


def test_artifact_change_after_readiness_invalidates_capture_without_interfering_with_work(tmp_path):
    config = profile(tmp_path)
    work = []
    def ready(_):
        work.append(subject(tmp_path / 'work'))
        bpf = Path(config['successful_exec_bpf'])
        bpf.chmod(0o600)
        bpf.write_bytes(b'changed during independent work')
        bpf.chmod(0o444)
    report = run_passive_node_capture(config, tmp_path / 'capture', session_id='native-control',
        trusted_uid=os.geteuid(), on_ready=ready,
        stop_requested=lambda: bool(work) and work[0].poll() is not None)
    assert work[0].wait(timeout=3) == 0
    assert (tmp_path / 'work').read_text() == 'real-work-result'
    assert report['capture_lifecycle_complete'] is False
    assert any('artifact' in error['detail'] for error in report['errors'])


def test_existing_capture_is_never_replaced(tmp_path):
    config = profile(tmp_path)
    destination = tmp_path / 'capture'
    destination.mkdir()
    witness = destination / 'retained'
    witness.write_bytes(b'prior evidence')
    with pytest.raises(FileExistsError):
        run_passive_node_capture(config, destination, session_id='native-control', trusted_uid=os.geteuid())
    assert witness.read_bytes() == b'prior evidence'


@pytest.mark.parametrize('field,value', [('maximum_seconds', True), ('maximum_output_bytes', 0),
                                        ('capture_cgroup', '/sys/fs/cgroup/../escape')])
def test_invalid_profiles_cannot_start_observation(tmp_path, field, value):
    config = profile(tmp_path)
    config[field] = value
    with pytest.raises(ValueError):
        decode_capture_profile((json.dumps(config, sort_keys=True, separators=(',', ':')) + '\n').encode())


def test_permission_producer_cannot_be_added_to_the_closed_passive_profile(tmp_path):
    config = profile(tmp_path)
    config['executable_handoff_collector'] = '/opt/permission-producer'
    with pytest.raises(ValueError, match='schema'):
        decode_capture_profile((json.dumps(config, sort_keys=True, separators=(',', ':')) + '\n').encode())
