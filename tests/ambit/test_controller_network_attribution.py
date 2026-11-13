from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.controller_capture import _canonical
from src.ambit.controller_process_capture import _manifest, activate_controller_process_capture
from src.ambit.controller_network_capture import activate_controller_network_capture
from src.ambit import controller_network_attribution as module
from tests.ambit.test_controller_process_capture import fixture, ControllerSystem, enroll_and_finish
from tests.ambit.test_network_dynamic_runtime import System, configuration
from tests.ambit.test_controller_capture import subject
from tests.ambit.test_network_socket_operation_v03 import record, ipv4
from src.ambit.network_socket_operation_v03 import encode_network_socket_operation_record_v03
from src.ambit.network_channel_capture import NetworkChannelComponentRole as Role
from src.ambit.schemas.network_sensor_records import NetworkOperation, NetworkOperationOutcome
from src.ambit.process_channel_runtime import ProcessChannelRuntimeError, _safe_input as validate_runtime_input


def cgroup_input_validator(logical_path: Path, backing_path: Path):
    """Map only the simulated kernel mount to a real test directory for stat."""
    def validate(path: Path, field_name: str, *, directory: bool = False) -> None:
        if path == logical_path and field_name == 'target cgroup' and directory:
            path = backing_path
        validate_runtime_input(path, field_name, directory=directory)
    return validate


@pytest.mark.parametrize('kind', ['directory', 'missing', 'file', 'symlink'])
def test_simulated_cgroup_still_uses_real_filesystem_safety_checks(tmp_path, kind):
    backing = tmp_path / 'cgroup'
    if kind == 'directory':
        backing.mkdir()
    elif kind == 'file':
        backing.write_bytes(b'not a directory')
    elif kind == 'symlink':
        target = tmp_path / 'actual-directory'
        target.mkdir()
        backing.symlink_to(target, target_is_directory=True)
    logical = Path('/sys/fs/cgroup/ambit/controller-a')
    validate = cgroup_input_validator(logical, backing)
    if kind == 'directory':
        validate(logical, 'target cgroup', directory=True)
    else:
        with pytest.raises(ProcessChannelRuntimeError, match='target cgroup is unavailable|target cgroup is unsafe'):
            validate(logical, 'target cgroup', directory=True)
    # Unrelated runtime inputs never inherit this mapping or skip validation.
    with pytest.raises(ProcessChannelRuntimeError, match='collector is unavailable'):
        validate(tmp_path / 'missing-collector', 'collector')


def inputs(tmp_path, monkeypatch, *, loss=False, empty=False, tid=1234, event_time=160,
           outcome=NetworkOperationOutcome.SUCCEEDED, native_errno=None, process_system=None):
    store, plan, _, process = fixture(tmp_path, monkeypatch)
    # Kernel and installation seams only; real enrollment, native encoders,
    # capture verifiers and derived-source replay run below.
    cgroup = Path('/sys/fs/cgroup/ambit/controller-a')
    backing_cgroup = process['target_cgroup']  # Created by the shared fixture.
    monkeypatch.setattr('src.ambit.process_channel_runtime._safe_input',
        cgroup_input_validator(cgroup, backing_cgroup))
    monkeypatch.setattr('src.ambit.controller_process_capture._CGROUP_ROOT', Path('/sys/fs/cgroup'))
    monkeypatch.setattr('src.ambit.controller_capture_launcher_linux._CONTROLLER_CGROUP_ROOT', Path('/sys/fs/cgroup'))
    monkeypatch.setattr('src.ambit.network_dynamic_runtime._artifacts', lambda value: None)
    profile = {k: v for k, v in configuration().items() if k in {
        'producers', 'dns_server_port', 'readiness_timeout_seconds', 'stop_timeout_seconds'}}
    profile['schema_version'] = 'ambit.controller-network-capture-profile/v0.1'
    profile_path = tmp_path / 'network-profile.json'
    store._write(profile_path, _canonical(profile))
    launch_path = process['launch_plan_path']
    launch = json.loads(launch_path.read_bytes())
    launch.update(schema_version='ambit.controller-launch-plan/v0.5', cgroup_directory=str(cgroup),
        network_capture_profile=str(profile_path), network_capture_profile_sha256=hashlib.sha256(profile_path.read_bytes()).hexdigest(),
        filesystem_capture_profile='/var/lib/filesystem.json', filesystem_capture_profile_sha256='a' * 64,
        executable_capture_profile='/var/lib/executable.json', executable_capture_profile_sha256='b' * 64)
    launch_path.chmod(0o600)
    launch_path.write_bytes(_canonical(launch))
    launch_path.chmod(0o400)
    process.update(target_cgroup=cgroup, launch_plan_sha256=hashlib.sha256(launch_path.read_bytes()).hexdigest())
    class NetworkSystem(System):
        def context(self, handle, config, started):
            return replace(super().context(handle, config, started),
                boot_id=subject().boot_id, node_name=subject().source_host)
    backend = NetworkSystem(failed_dns=loss)
    source = backend.producers[Role.SOCKET_CONNECT_SHUTDOWN.value]
    observed = record(entry_boot_ns=event_time - 10, exit_boot_ns=event_time, pid=tid, tgid=1234,
        cgroup_id=42, operation=NetworkOperation.CONNECT, remote_endpoint=ipv4(6817),
        result_errno=native_errno if native_errno is not None else
            111 if outcome is NetworkOperationOutcome.FAILED else 0)
    backend.producers[Role.SOCKET_CONNECT_SHUTDOWN.value] = replace(source,
        raw_payload=encode_network_socket_operation_record_v03(observed))
    if empty:
        for role, source in backend.producers.items():
            terminal = json.loads(source.terminal_payload)
            terminal = {key: 0 if type(value) is int else value for key, value in terminal.items()}
            backend.producers[role] = replace(source, raw_payload=b'', terminal_payload=_canonical(terminal))
    process_session = activate_controller_process_capture(**process, system=process_system or ControllerSystem())
    network_session = activate_controller_network_capture(store=store, run_id=plan.run_id,
        profile_path=profile_path, profile_sha256=launch['network_capture_profile_sha256'],
        launch_plan_path=launch_path, launch_plan_sha256=process['launch_plan_sha256'],
        target_cgroup=cgroup, target_cgroup_id=42, output_directory=tmp_path / 'network-capture', system=backend)
    enroll_and_finish(store, plan, process)
    process_report = process_session.stop(controller_finished_boottime_ns=180)
    backend.clock = 300
    network_report = network_session.stop(controller_finished_boottime_ns=180)
    return dict(store=store, process_capture=process['output_directory'],
        process_manifest_sha256=process_report['manifest_sha256'], network_capture=network_session.root,
        network_manifest_sha256=network_report['manifest_sha256'], runtime_sha256='e' * 64)


@pytest.mark.parametrize('stamp,confirmed', [(146, True), (150, False), (152, False)])
def test_network_attribution_retains_pre_handover_interval_and_excludes_gap(tmp_path, monkeypatch, stamp, confirmed):
    from src.ambit.schemas.process_sensor_records import ProcessLifecycleEvent, ProcessEventKind, ForkEvent, ExitEvent, ExecEvent
    from src.ambit.storage.jsonl_process_sensor_records import decode_process_sensor_stream, encode_process_sensor_record

    class HandoverSystem(ControllerSystem):
        def start_collector(self, request):
            handle = super().start_collector(request)
            records = decode_process_sensor_stream(request.final_output.read_bytes())
            first = records[2]
            events = [first]
            for sequence, stamp, kind, payload in (
                (2, 145, ProcessEventKind.FORK, ForkEvent(1234, 1235, b'leader', b'thread')),
                (3, 150, ProcessEventKind.EXIT, ExitEvent(1234, b'leader', 120)),
                (4, 155, ProcessEventKind.EXEC, ExecEvent(1234, 1235, b'/usr/bin/runtime', False)),
            ):
                events.append(ProcessLifecycleEvent(replace(first.common, sequence=sequence, boot_ns=stamp), kind, payload))
            terminal = replace(records[-1], kernel_events_observed=4, ring_events_submitted=4,
                               userspace_events_received=4, events_written=4)
            request.final_output.write_bytes(b''.join(encode_process_sensor_record(row)
                for row in (*records[:2], *events, terminal)))
            return handle

    options = inputs(tmp_path, monkeypatch, event_time=stamp, process_system=HandoverSystem())
    output = tmp_path / 'derived'
    module.materialize_network_attribution(**options, destination=output)
    rows = [json.loads(line) for line in (output / 'contacts.jsonl').read_bytes().splitlines()]
    contact = next(row for row in rows if row['producer_role'] == Role.SOCKET_CONNECT_SHUTDOWN.value)
    assert (contact['contract_task_id'] is not None) is confirmed


def test_native_network_attribution_replays_every_role_and_keeps_unknown_scheduler_semantics(tmp_path, monkeypatch):
    options = inputs(tmp_path, monkeypatch)
    destination = tmp_path / 'derived'
    report = module.materialize_network_attribution(**options, destination=destination)
    assert report['operation_count'] == 3
    assert report['confirmed_process_count'] == 1
    assert report['unresolved_process_count'] == 2
    assert report['scheduler_operation_coverage'] == 'not-established'
    assert report['full_workflow_qualified'] is False
    assert module.verify_network_attribution(store=options['store'], directory=destination,
        expected_manifest_sha256=report['manifest_sha256'], runtime_sha256='e' * 64) == report
    rows = [json.loads(line) for line in (destination / 'contacts.jsonl').read_bytes().splitlines()]
    assert len({(row['producer_role'], row['source_sequence']) for row in rows}) == 3
    selected = next(row for row in rows if row['operation'] == 'network.connect')
    assert selected['process_vertex_id'] == subject().process_identity
    assert selected['scheduler_operation'] is None and selected['scheduler_outcome'] == 'unknown'
    assert selected['network_outcome'] == 'succeeded'
    assert selected['remote_endpoint'] is not None
    assert selected['contract_task_id'] == report['task_id']


def test_failed_connection_is_not_promoted_to_blocked_scheduler_operation(tmp_path, monkeypatch):
    options = inputs(tmp_path, monkeypatch, outcome=NetworkOperationOutcome.FAILED)
    module.materialize_network_attribution(**options, destination=tmp_path / 'derived')
    rows = [json.loads(line) for line in (tmp_path / 'derived/contacts.jsonl').read_bytes().splitlines()]
    row = next(row for row in rows if row['operation'] == 'network.connect')
    assert row['network_outcome'] == 'failed'
    assert row['native_errno'] == 111
    assert row['scheduler_outcome'] == 'unknown' and row['scheduler_outcome_uncertain'] is True


def test_pending_connect_keeps_raw_return_but_not_failed_connection(tmp_path, monkeypatch):
    options = inputs(tmp_path, monkeypatch, native_errno=115)
    root = tmp_path / 'derived'
    report = module.materialize_network_attribution(**options, destination=root)
    rows = [json.loads(line) for line in (root / 'contacts.jsonl').read_bytes().splitlines()]
    row = next(row for row in rows if row['operation'] == 'network.connect')
    assert row['syscall_outcome'] == 'failed'
    assert row['connection_outcome'] == 'pending'
    assert row['operation_succeeded'] is None
    assert report['unknown_network_outcome_count'] == 1
    assert row['network_outcome_uncertain'] is True
    assert row['scheduler_outcome'] == 'unknown'
    assert module.verify_network_attribution(store=options['store'], directory=root,
        expected_manifest_sha256=report['manifest_sha256'], runtime_sha256='e' * 64) == report


@pytest.mark.parametrize('changes', [{'tid': 9999}, {'event_time': 100}])
def test_unknown_thread_or_pre_execution_event_keeps_uncertainty(tmp_path, monkeypatch, changes):
    options = inputs(tmp_path, monkeypatch, **changes)
    module.materialize_network_attribution(**options, destination=tmp_path / 'derived')
    rows = [json.loads(line) for line in (tmp_path / 'derived/contacts.jsonl').read_bytes().splitlines()]
    row = next(row for row in rows if row['operation'] == 'network.connect')
    assert row['thread_uncertain'] is True and row['contract_task_id'] is None
    assert row['scheduler_outcome_uncertain'] is True
    if 'event_time' in changes:
        assert row['process_uncertain'] is True
        assert row['reason'] == 'outside observed controller execution interval'
    else:
        assert row['binding_status'] == 'confirmed-process-only'


def test_network_loss_keeps_derived_destination_unpublished(tmp_path, monkeypatch):
    options = inputs(tmp_path, monkeypatch, loss=True)
    with pytest.raises(ValueError, match='clean'):
        module.materialize_network_attribution(**options, destination=tmp_path / 'derived')
    assert not (tmp_path / 'derived').exists()


def test_empty_clean_capture_cannot_establish_scheduler_non_applicability(tmp_path, monkeypatch):
    options = inputs(tmp_path, monkeypatch, empty=True)
    report = module.materialize_network_attribution(**options, destination=tmp_path / 'derived')
    assert report['operation_count'] == report['confirmed_process_count'] == 0
    assert report['scheduler_operation_coverage'] == 'not-established'
    assert report['scheduler_endpoint_identity'] == 'not-established'
    assert report['platform_qualified'] is report['full_workflow_qualified'] is False
    assert module.verify_network_attribution(store=options['store'], directory=tmp_path / 'derived',
        expected_manifest_sha256=report['manifest_sha256'], runtime_sha256='e' * 64) == report


@pytest.mark.parametrize('member', ['contacts.jsonl', 'summary.json'])
def test_resealed_derived_tampering_is_rejected(tmp_path, monkeypatch, member):
    options = inputs(tmp_path, monkeypatch)
    root = tmp_path / 'derived'
    module.materialize_network_attribution(**options, destination=root)
    path = root / member
    path.chmod(0o600)
    path.write_bytes(b'{}\n')
    path.chmod(0o400)
    marker = root / 'SHA256SUMS'
    marker.chmod(0o600)
    marker.write_bytes(_manifest(root, options['store'].trusted_uid))
    marker.chmod(0o400)
    with pytest.raises(ValueError, match='replay'):
        module.verify_network_attribution(store=options['store'], directory=root,
            expected_manifest_sha256=hashlib.sha256(marker.read_bytes()).hexdigest(), runtime_sha256='e' * 64)


def test_wrong_capture_pin_and_existing_destination_fail_without_overwrite(tmp_path, monkeypatch):
    options = inputs(tmp_path, monkeypatch)
    root = tmp_path / 'derived'
    with pytest.raises(ValueError, match='manifest'):
        module.materialize_network_attribution(**{**options, 'network_manifest_sha256': 'f' * 64}, destination=root)
    root.mkdir()
    (root / 'preserved').write_text('existing evidence')
    with pytest.raises(FileExistsError):
        module.materialize_network_attribution(**options, destination=root)
    assert (root / 'preserved').read_text() == 'existing evidence'


def test_foreign_network_capture_cannot_join_by_run_name(tmp_path, monkeypatch):
    first, second = tmp_path / 'first', tmp_path / 'second'
    first.mkdir(mode=0o700)
    second.mkdir(mode=0o700)
    options = inputs(first, monkeypatch)
    foreign = inputs(second, monkeypatch)
    monkeypatch.setattr('src.ambit.controller_process_capture._INSTALLED_ROOT', tmp_path)
    # Both fixtures deliberately share run and PID names, but have different
    # registered plans and frozen launch paths. Their manifests are valid.
    with pytest.raises(ValueError):
        module.materialize_network_attribution(**{**options,
            'network_capture': foreign['network_capture'],
            'network_manifest_sha256': foreign['network_manifest_sha256']}, destination=tmp_path / 'derived')
    assert not (tmp_path / 'derived').exists()


def test_cli_materializes_and_replays_same_native_sources(tmp_path, monkeypatch, capsys):
    from src.ambit import controller_capture_cli as cli
    options = inputs(tmp_path, monkeypatch)
    monkeypatch.setattr(cli, '_configuration', lambda arguments: options['store'])
    monkeypatch.setattr(cli, 'require_pinned_runtime', lambda *args: None)
    common = ['--registry-root', str(tmp_path / 'registry'), '--capture-root', str(options['store'].root),
        '--runtime', str(tmp_path / 'runtime.pyz'), '--runtime-sha256', 'e' * 64,
        '--python-sha256', 'a' * 64, '--capture-runtime-sha256', 'd' * 64]
    root = tmp_path / 'derived'
    assert cli.main(['attribute-network', *common, '--process-capture', str(options['process_capture']),
        '--process-manifest-sha256', options['process_manifest_sha256'], '--network-capture', str(options['network_capture']),
        '--network-manifest-sha256', options['network_manifest_sha256'], '--destination', str(root)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert cli.main(['verify-network-attribution', *common, '--directory', str(root),
        '--manifest-sha256', report['manifest_sha256']]) == 0
    assert json.loads(capsys.readouterr().out) == report


def test_scheduler_access_diagnostic_is_read_only_and_saves_private_local_report():
    import yaml
    play = yaml.safe_load(Path('deploy/ansible/controller_scheduler_access_diagnostic_v01.yml').read_text())[0]
    commands = [task['ansible.builtin.command']['argv'] for task in play['tasks'] if 'ansible.builtin.command' in task]
    assert commands == [['/usr/bin/scontrol', '--version'], ['/usr/bin/scontrol', 'show', 'config']]
    assert all(task['changed_when'] is False for task in play['tasks'] if 'ansible.builtin.command' in task)
    save = next(task for task in play['tasks'] if 'ansible.builtin.copy' in task)
    assert save['delegate_to'] == 'localhost' and save['become'] is False
    assert save['ansible.builtin.copy']['mode'] == '0600'
