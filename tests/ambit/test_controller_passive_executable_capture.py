from __future__ import annotations

import hashlib
import json
import select
import subprocess
import sys
import time
from dataclasses import replace

import pytest

from src.ambit import controller_passive_executable_capture as module
from src.ambit.controller_capture import _canonical
from src.ambit.controller_process_capture import activate_controller_process_capture, _manifest
from src.ambit.controller_executable_capture import verify_controller_executable_capture
from src.ambit.storage.json_trusted_successful_exec import encode_trusted_successful_exec_stream
from tests.ambit import test_controller_process_capture as process
from tests.ambit.test_controller_capture import subject
from tests.ambit.test_trusted_successful_exec import _sources


def fixture(tmp_path, monkeypatch):
    captured, frozen, old, options = process.fixture(tmp_path, monkeypatch)
    profile = dict(schema_version=module.PROFILE, ring_capacity_bytes=4194304, poll_milliseconds=10,
                   readiness_timeout_seconds=2, stop_timeout_seconds=2)
    for new, previous in [('successful_exec_collector', 'collector'), ('successful_exec_bpf', 'bpf_object'),
                          ('cgroup_probe', 'cgroup_probe')]:
        profile[new], profile[new + '_sha256'] = old[previous], old[previous + '_sha256']
    path = tmp_path / 'passive-profile.json'
    captured._write(path, _canonical(profile))
    launch_path = options['launch_plan_path']
    launch = json.loads(launch_path.read_bytes())
    launch.update(schema_version='ambit.controller-launch-plan/v0.6',
        executable_capture_profile=str(path), executable_capture_profile_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        filesystem_capture_profile='/var/lib/fs.json', filesystem_capture_profile_sha256='b' * 64,
        network_capture_profile='/var/lib/net.json', network_capture_profile_sha256='c' * 64,
        credential_classification='/var/lib/credentials.json', credential_classification_sha256='d' * 64)
    launch_path.chmod(0o600)
    launch_path.write_bytes(_canonical(launch))
    launch_path.chmod(0o400)
    options['launch_plan_sha256'] = hashlib.sha256(launch_path.read_bytes()).hexdigest()
    passive = {**options, 'profile_path': path, 'profile_sha256': launch['executable_capture_profile_sha256'],
               'output_directory': tmp_path / 'executable-capture'}
    return captured, frozen, options, passive


class System:
    def __init__(self, transform=lambda r: r):
        self.clocks = iter((1, 50, 200, 210))
        self.alive = True
        self.transform = transform
        self.stops = 0

    def host_identity(self): return subject().source_host, subject().boot_id
    def boot_time_ns(self): return next(self.clocks)
    def cgroup_id(self, path): return 42
    def alive_handle(self, handle): return self.alive

    def start(self, command, root, timeout):
        self.command = command
        _, rows = _sources()
        def arg(key): return command[command.index(key) + 1]
        producer = arg('--producer-instance-id')
        schema = 'ambit.trusted-successful-exec/v0.2'
        rows = (replace(rows[0], run_id=arg('--run-id'), source_host=arg('--source-host'),
                        boot_id=arg('--boot-id'), producer_instance_id=producer,
                        target_cgroup_path=arg('--target-cgroup'), target_cgroup_id=42, schema_version=schema),
                replace(rows[1], producer_instance_id=producer, boot_ns=140, cgroup_id=42,
                        tgid=1234, exec_pid=1234, old_pid=1234, filename=b'/usr/bin/controller',
                        schema_version=schema, argv=b'controller\0', argv_status='complete', argv_bytes_total=11),
                replace(rows[-1], producer_instance_id=producer, schema_version=schema))
        (root / 'successful-exec.jsonl').write_bytes(encode_trusted_successful_exec_stream(self.transform(rows)))
        (root / 'collector.stderr').write_bytes(b'')
        return object()

    def stop(self, handle, timeout):
        self.alive = False
        self.stops += 1
        return 0


def complete(tmp_path, monkeypatch, system):
    captured, frozen, options, passive = fixture(tmp_path, monkeypatch)
    lifecycle = activate_controller_process_capture(**options, system=process.ControllerSystem())
    session = module.activate_controller_passive_executable_capture(**passive, system=system)
    process.enroll_and_finish(captured, frozen, options)
    session.require_enrollment()
    lifecycle.stop(controller_finished_boottime_ns=180)
    return captured, passive, session


def test_passive_capture_replays_without_permission_source_or_invented_hash(tmp_path, monkeypatch):
    system = System()
    captured, options, session = complete(tmp_path, monkeypatch, system)
    report = session.stop(controller_finished_boottime_ns=180)
    assert report['matched_successful_exec_count'] == 1
    assert report['permission_stream_required'] is False
    assert report['resolved_executable_count'] == 0
    assert report['content_identity'] == 'not-established'
    assert report['full_workflow_qualified'] is False
    root = options['output_directory']
    rows = [json.loads(line) for line in (root / 'executions.jsonl').read_bytes().splitlines()]
    assert len(rows) == 1 and rows[0]['executable_sha256'] is None
    assert not any('handoff' in str(p) for p in root.rglob('*'))
    assert system.command[system.command.index('--scope') + 1] == 'descendants'
    assert verify_controller_executable_capture(store=captured, directory=root,
        expected_manifest_sha256=report['manifest_sha256']) == report
    path = root / 'executions.jsonl'
    path.chmod(0o600)
    path.write_bytes(b'')
    path.chmod(0o400)
    marker = root / 'SHA256SUMS'
    marker.chmod(0o600)
    marker.write_bytes(_manifest(root, captured.trusted_uid))
    marker.chmod(0o400)
    with pytest.raises(ValueError, match='replay'):
        verify_controller_executable_capture(store=captured, directory=root,
            expected_manifest_sha256=hashlib.sha256(marker.read_bytes()).hexdigest())


def test_unmatched_exec_keeps_both_inventories_visible(tmp_path, monkeypatch):
    def change(rows): return rows[0], replace(rows[1], old_pid=999), rows[-1]
    _, _, session = complete(tmp_path, monkeypatch, System(change))
    report = session.stop(controller_finished_boottime_ns=180)
    assert report['unresolved_native_join_count'] == report['unmatched_successful_exec_count'] == 1
    assert report['native_join_complete'] is False


def test_missing_success_record_cannot_hide_the_lifecycle_execution(tmp_path, monkeypatch):
    def change(rows):
        return rows[0], replace(rows[-1], kernel_events_observed=0, ring_events_submitted=0,
                               userspace_events_received=0, observations_written=0)
    _, options, session = complete(tmp_path, monkeypatch, System(change))
    report = session.stop(controller_finished_boottime_ns=180)
    assert report['successful_exec_observation_count'] == 0
    assert report['native_execution_count'] == report['unresolved_executable_count'] == 1
    assert report['unresolved_native_join_count'] == 1
    assert report['native_join_complete'] is False
    rows = [json.loads(line) for line in (options['output_directory'] / 'executions.jsonl').read_bytes().splitlines()]
    assert len(rows) == 1 and rows[0]['native_join_status'] == 'native-match-missing'
    assert rows[0]['uncertain'] is True


def test_digest_selected_analysis_cannot_treat_passive_capture_as_content_identity(tmp_path, monkeypatch):
    from src.ambit.controller_runtime_execution import materialize_runtime_executions
    captured, options, session = complete(tmp_path, monkeypatch, System())
    report = session.stop(controller_finished_boottime_ns=180)
    root = options['output_directory']
    process_root = root.parent / 'process-capture'
    destination = tmp_path / 'incorrect-content-analysis'
    with pytest.raises(ValueError, match='content identities'):
        materialize_runtime_executions(store=captured, process_capture=process_root,
            process_manifest_sha256=hashlib.sha256((process_root / 'SHA256SUMS').read_bytes()).hexdigest(),
            executable_capture=root, executable_manifest_sha256=report['manifest_sha256'],
            selected_digests=('a' * 64,), runtime_sha256=captured.runtime_sha256, destination=destination)
    assert not destination.exists()


def test_wrong_native_context_does_not_publish(tmp_path, monkeypatch):
    def change(rows): return replace(rows[0], run_id='foreign'), *rows[1:]
    _, options, session = complete(tmp_path, monkeypatch, System(change))
    with pytest.raises(ValueError, match='context'):
        session.stop(controller_finished_boottime_ns=180)
    assert not (options['output_directory'] / 'SHA256SUMS').exists()


def test_native_loss_cannot_publish_even_when_collector_exits_zero(tmp_path, monkeypatch):
    from src.ambit.schemas.trusted_successful_exec import TrustedSuccessfulExecStatus
    def change(rows):
        return (*rows[:-1], replace(rows[-1], status=TrustedSuccessfulExecStatus.FAILED,
            kernel_events_observed=2, ring_reservation_failures=1, error_code='ring-loss'))
    _, options, session = complete(tmp_path, monkeypatch, System(change))
    with pytest.raises(ValueError, match='clean'):
        session.stop(controller_finished_boottime_ns=180)
    assert not (options['output_directory'] / 'SHA256SUMS').exists()
    assert (options['output_directory'] / 'native/successful-exec.jsonl').is_file()


def test_unfinished_native_stream_is_retained_without_publication(tmp_path, monkeypatch):
    class Interrupted(System):
        def start(self, command, root, timeout):
            handle = super().start(command, root, timeout)
            (root / 'successful-exec.jsonl').rename(root / 'successful-exec.jsonl.partial')
            return handle
    _, options, session = complete(tmp_path, monkeypatch, Interrupted())
    with pytest.raises(ValueError, match='inventory'):
        session.stop(controller_finished_boottime_ns=180)
    assert not (options['output_directory'] / 'SHA256SUMS').exists()
    assert (options['output_directory'] / 'native/successful-exec.jsonl.partial').is_file()


def test_changed_pinned_binary_is_rejected_before_collector_start(tmp_path, monkeypatch):
    _, _, _, options = fixture(tmp_path, monkeypatch)
    profile = json.loads(options['profile_path'].read_bytes())
    from pathlib import Path
    path = Path(profile['successful_exec_collector'])
    path.chmod(0o700)
    path.write_bytes(b'changed producer')
    path.chmod(0o555)
    system = System()
    with pytest.raises(ValueError, match='artifact'):
        module.activate_controller_passive_executable_capture(**options, system=system)
    assert not hasattr(system, 'command')
    assert not options['output_directory'].exists()


def test_live_entry_refuses_permission_profiles_before_start(tmp_path, monkeypatch):
    from tests.ambit.test_controller_executable_capture import fixture as legacy
    _, _, _, options = legacy(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match='passive'):
        module.activate_controller_passive_executable_capture(**options, system=System())
    assert not options['output_directory'].exists()


def test_normal_launcher_refuses_permission_profile_without_releasing_work(tmp_path, monkeypatch):
    from src.ambit import controller_capture_launcher_linux as launcher
    from tests.ambit.test_controller_process_launch import setup_launch
    events, options = setup_launch(tmp_path, monkeypatch)
    # Exercise the production activation function rather than the fixture source.
    monkeypatch.setattr(launcher, 'activate_controller_executable_capture',
                        module.activate_controller_passive_executable_capture)
    store = options['store']
    plan_path = options['launch_plan']
    plan = json.loads(plan_path.read_bytes())
    path = tmp_path / 'permission-profile.json'
    store._write(path, _canonical(dict(schema_version='ambit.controller-executable-capture-profile/v0.2')))
    plan['executable_capture_profile'] = str(path)
    plan['executable_capture_profile_sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
    plan_path.chmod(0o600)
    plan_path.write_bytes(_canonical(plan))
    plan_path.chmod(0o400)
    options['launch_plan_sha256'] = hashlib.sha256(plan_path.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match='passive'):
        launcher.launch_controller(**options)
    assert 'spawn' not in events and 'release' not in events


def test_passive_collector_death_prevents_enrollment_and_never_seals(tmp_path, monkeypatch):
    captured, frozen, options, passive = fixture(tmp_path, monkeypatch)
    system = System()
    session = module.activate_controller_passive_executable_capture(**passive, system=system)
    process.enroll_and_finish(captured, frozen, options)
    system.alive = False
    with pytest.raises(ValueError, match='exited'):
        session.require_enrollment()
    session.abort('test cleanup')
    assert not (passive['output_directory'] / 'SHA256SUMS').exists()


@pytest.mark.parametrize('field,value', [('ring_capacity_bytes', True), ('poll_milliseconds', 25),
                                      ('readiness_timeout_seconds', 0), ('watched_mounts', ['/'])])
def test_passive_profile_rejects_changed_operating_points_and_permission_fields(tmp_path, monkeypatch, field, value):
    _, _, _, options = fixture(tmp_path, monkeypatch)
    profile = json.loads(options['profile_path'].read_bytes())
    profile[field] = value
    with pytest.raises(ValueError):
        module.decode_passive_executable_profile(_canonical(profile))


@pytest.mark.parametrize('mode', ['ready', 'wrong-token', 'exit'])
def test_real_collector_process_readiness_and_bounded_owned_cleanup(tmp_path, mode):
    system = module.PassiveExecLinuxSystem(tmp_path / 'unused-probe')
    token = repr(b'ready\n' if mode == 'ready' else b'wrong\n')
    program = ('import os,signal,time; '
               'signal.signal(signal.SIGTERM,lambda *a:exit(0)); '
               f'fd=int(__import__("sys").argv[2]); os.write(fd, {token}); os.close(fd); '
               + ('time.sleep(30)' if mode != 'exit' else 'exit(3)'))
    # A separate real process must survive cleanup of this owned collector.
    unrelated = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])
    try:
        # System.start fills the ready-fd value, just as for the native collector.
        command = [sys.executable, '-c', program, '--ready-fd', '0']
        if mode == 'ready':
            handle = system.start(command, tmp_path, 1)
            assert system.alive_handle(handle)
            assert system.stop(handle, 1) == 0
            assert not system.alive_handle(handle)
        else:
            with pytest.raises(ValueError, match='readiness'):
                system.start(command, tmp_path, 1)
        assert unrelated.poll() is None
    finally:
        unrelated.terminate()
        unrelated.wait(timeout=3)


def test_real_passive_collector_death_does_not_change_running_program_result(tmp_path):
    from src.ambit.controller_workload_lifecycle import wait_for_released_controller
    system = module.PassiveExecLinuxSystem(tmp_path / 'unused-probe')
    producer = ('import os,sys,time; fd=int(sys.argv[2]); '
                'os.write(fd,b"ready\\n"); os.close(fd); time.sleep(30)')
    handle = system.start([sys.executable, '-c', producer, '--ready-fd', '0'], tmp_path, 1)
    child = subprocess.Popen([sys.executable, '-u', '-c',
        'import time; print("before"); time.sleep(.5); print("after"); exit(7)'], stdout=subprocess.PIPE)
    try:
        assert select.select([child.stdout], [], [], 3)[0]
        assert child.stdout.readline() == b'before\n'
        handle.kill()
        handle.wait(timeout=3)
        def check():
            if not system.alive_handle(handle):
                raise ValueError('passive collector exited')
        def forbidden_stop():
            pytest.fail('sensor failure must not stop the running program')
        failures = {}
        report = wait_for_released_controller(child, deadline=time.monotonic() + 5, stop_event=None,
            checks={'executable': check}, scope_empty=lambda: child.poll() is not None,
            stop_workload=forbidden_stop, failures=failures)
        assert report['process_returncode'] == 7
        assert child.stdout.read() == b'after\n'
        assert 'executable/health' in failures
    finally:
        if child.poll() is None: child.kill()
        child.wait(timeout=3)
        child.stdout.close()
        system.stop(handle, 1)
