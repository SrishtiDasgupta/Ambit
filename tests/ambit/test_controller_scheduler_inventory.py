from __future__ import annotations

import hashlib
import itertools
import json
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit import controller_scheduler_inventory as inventory
from src.ambit.controller_capture import _canonical
from src.ambit.storage.json_controller_scheduler_operation import decode_controller_scheduler_operation
from tests.ambit.test_controller_capture import store, subject
from tests.ambit.test_controller_capture_launcher import profile
from tests.ambit.test_controller_scheduler_reconciliation import GatewaySystem
from tests.ambit.test_controller_scheduler_operation_linux import executable
from src.ambit.controller_scheduler_operation_linux import execute_controller_scheduler_operation, ControllerSchedulerCommandResult
from src.ambit.schemas.controller_scheduler_operation import ControllerSchedulerOperationKind
from src.ambit.schemas.operation_records import DecisionSourceType

NORMALIZER = Path('src/ambit/controller_scheduler_operation_normalizer.py').resolve()


def live_profile(value):
    value = {**value, 'schema_version': 'ambit.controller-launch-plan/v0.6',
             'credential_classification': '/var/lib/classification.json', 'credential_classification_sha256': 'c' * 64}
    for role in ('filesystem', 'executable', 'network'):
        value[role + '_capture_profile'] = '/var/lib/' + role + '.json'
        value[role + '_capture_profile_sha256'] = 'c' * 64
    return value


def fixture(tmp_path):
    captured, frozen = store(tmp_path)
    captured.runtime_sha256 = 'd' * 64
    launch = live_profile({**profile(), 'run_id': frozen.run_id})
    path = tmp_path / 'launch.json'
    captured._write(path, _canonical(launch))
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    parent = tmp_path / 'inventories'
    parent.mkdir(mode=0o700)
    root = parent / frozen.run_id
    inventory.initialize_inventory(store=captured, launch_plan=path, launch_plan_sha256=digest,
        inventory_root=root, normalizer_path=NORMALIZER, clock=lambda: 1, observer=lambda pid: subject())
    captured.enroll(run_id=frozen.run_id, subject=subject(), requester_uid=captured.trusted_uid, launch_plan_sha256=digest)
    gateway = subject(pid=2345, ticks=4250)
    gateway = replace(gateway, proc_stat=gateway.proc_stat.replace(b') S 0 ', b') S 1234 ', 1))
    observations = {1234: subject(), 2345: gateway}
    ticks = itertools.count(20, 10)
    def call(payload):
        return inventory.handle_inventory_request(store=captured, root=root, peer_pid=2345,
            peer_uid=frozen.execution_uid, payload=payload, observer=lambda pid: observations[pid], clock=lambda: next(ticks))
    return captured, frozen, root, call


def execute(tmp_path, frozen, client, *, fail=False, times=(15, 25), returncode=0):
    command, digest = executable(tmp_path)
    runtime = GatewaySystem(ControllerSchedulerCommandResult(returncode, b'14149\n' if returncode == 0 else b'', b''), times=times)
    if fail:
        runtime.result = OSError('interrupted command')
    return execute_controller_scheduler_operation(run_id=frozen.run_id, operation_id='attempt-a', source_sequence=99,
        decision_source_type=DecisionSourceType.DETERMINISTIC_RULE, decision_source_identity='fixture',
        operation=ControllerSchedulerOperationKind.SUBMIT, scheduler_cluster=frozen.cluster_name,
        target_job_id=None, command_path=command, command_sha256=digest, argv=(str(command), '--parsable', 'batch'),
        destination=tmp_path / 'operation', normalizer_path=NORMALIZER, timeout_seconds=10, system=runtime,
        inventory=client)


def test_gateway_registers_before_execution_and_receives_trusted_sequence(tmp_path):
    captured, frozen, root, call = fixture(tmp_path)
    client = inventory.LocalInventoryClient(frozen.run_id, call)
    result = execute(tmp_path, frozen, client)
    assert result.observation.source_sequence == 1
    entries = inventory.replay_open_inventory(store=captured, root=root)
    assert len(entries) == 1 and entries[0]['completion'] is not None
    assert entries[0]['request']['operation_id'] == 'attempt-a'


def test_interrupted_attempt_remains_pending_and_duplicate_id_is_rejected(tmp_path):
    captured, frozen, root, call = fixture(tmp_path)
    with pytest.raises(OSError): execute(tmp_path, frozen, inventory.LocalInventoryClient(frozen.run_id, call), fail=True)
    entries = inventory.replay_open_inventory(store=captured, root=root)
    assert entries[0]['completion'] is None
    request = decode_controller_scheduler_operation((tmp_path / 'operation.partial/request.json').read_bytes())
    with pytest.raises(ValueError, match='already registered'):
        inventory.LocalInventoryClient(frozen.run_id, call).begin(request, tmp_path / 'retry')


def test_unacknowledged_registration_never_runs_scheduler(tmp_path):
    _captured, frozen, _root, _call = fixture(tmp_path)
    def reject(payload): raise ValueError('registration refused')
    with pytest.raises(ValueError, match='registration refused'):
        execute(tmp_path, frozen, inventory.LocalInventoryClient(frozen.run_id, reject))
    assert not (tmp_path / 'operation.partial').exists()


def test_inventory_cannot_be_initialized_after_controller_enrollment(tmp_path):
    captured, frozen, root, call = fixture(tmp_path)
    header = json.loads((root / 'header.json').read_bytes())
    with pytest.raises(ValueError, match='before enrollment'):
        inventory.initialize_inventory(store=captured, launch_plan=Path(header['launch_plan']),
            launch_plan_sha256=header['launch_plan_sha256'], inventory_root=root.parent / 'late',
            normalizer_path=NORMALIZER, clock=lambda: 100)


def test_replay_detects_deleted_begin_record_and_unregistered_completion(tmp_path):
    captured, frozen, root, call = fixture(tmp_path)
    execute(tmp_path, frozen, inventory.LocalInventoryClient(frozen.run_id, call))
    (root / 'attempt-000001/begin.json').unlink()
    with pytest.raises((ValueError, FileNotFoundError)):
        inventory.replay_open_inventory(store=captured, root=root)


@pytest.mark.parametrize('completed_attempt', [False, True])
def test_close_and_independent_replay_require_empty_scope_and_exact_registered_coverage(tmp_path, monkeypatch, completed_attempt):
    from tests.ambit.test_controller_process_capture import fixture as process_fixture, enroll_and_finish, ControllerSystem
    from src.ambit.controller_process_capture import activate_controller_process_capture
    captured, frozen, _profile, options = process_fixture(tmp_path, monkeypatch)
    captured.runtime_sha256 = 'd' * 64
    launch_path = options['launch_plan_path']
    launch_path.chmod(0o600)
    launch_path.write_bytes(_canonical(live_profile(json.loads(launch_path.read_bytes()))))
    launch_path.chmod(0o400)
    options['launch_plan_sha256'] = hashlib.sha256(launch_path.read_bytes()).hexdigest()
    parent = tmp_path / 'inventories'
    parent.mkdir(mode=0o700)
    root = parent / frozen.run_id
    inventory.initialize_inventory(store=captured, launch_plan=options['launch_plan_path'],
        launch_plan_sha256=options['launch_plan_sha256'], inventory_root=root,
        normalizer_path=NORMALIZER, clock=lambda: 1, observer=lambda pid: subject())
    session = activate_controller_process_capture(**options, system=ControllerSystem())
    enroll_and_finish(captured, frozen, options)
    if completed_attempt:
        gateway = subject(pid=2345, ticks=4250)
        gateway = replace(gateway, proc_stat=gateway.proc_stat.replace(b') S 0 ', b') S 1234 ', 1))
        times = iter((140, 150))
        def exchange(payload):
            return inventory.handle_inventory_request(store=captured, root=root, peer_pid=2345,
                peer_uid=frozen.execution_uid, payload=payload, clock=lambda: next(times),
                observer=lambda pid: gateway if pid == 2345 else subject())
        execute(tmp_path, frozen, inventory.LocalInventoryClient(frozen.run_id, exchange), times=(135, 145))
    receipt = session.stop(controller_finished_boottime_ns=180)
    arguments = dict(store=captured, root=root, process_capture=options['output_directory'],
                     process_manifest_sha256=receipt['manifest_sha256'], clock=lambda: 200)
    with pytest.raises(ValueError, match='not empty'):
        inventory.seal_inventory(**arguments, scope_empty=lambda *args: False)
    assert not (root / 'SHA256SUMS').exists()
    sealed = inventory.seal_inventory(**arguments, scope_empty=lambda *args: True)
    assert sealed['registered_inventory_closed'] is True
    assert sealed['registered_attempt_count'] == int(completed_attempt)
    assert sealed['not_applicable_established'] is False
    assert sealed['all_scheduler_access_covered'] is False
    assert inventory.verify_inventory(store=captured, root=root, expected_manifest_sha256=sealed['manifest_sha256']) == sealed
    from src.ambit.controller_scheduler_coverage import replay_scheduler_coverage, SchedulerInventorySource
    actor = captured._load(frozen.run_id)[0].subject
    coverage = replay_scheduler_coverage(store=captured, sources=(), run_id=frozen.run_id, task_id=frozen.task_id,
        process_capture_manifest_sha256=receipt['manifest_sha256'], controller_process_identity=actor.process_identity,
        source_host=actor.source_host, clock_domain_id='linux-boottime:' + actor.boot_id,
        inventory_source=SchedulerInventorySource(root, sealed['manifest_sha256']))
    assert coverage['registered_inventory_closed'] is True
    assert coverage['omitted_registered_sequences'] == ([1] if completed_attempt else [])
    assert coverage['registered_attempts_reconciled'] is (not completed_attempt)
    assert coverage['applicability'] == 'unresolved'


def test_missing_entire_last_attempt_is_detected_by_durable_head(tmp_path):
    import shutil
    captured, frozen, root, call = fixture(tmp_path)
    with pytest.raises(OSError): execute(tmp_path, frozen, inventory.LocalInventoryClient(frozen.run_id, call), fail=True)
    shutil.rmtree(root / 'attempt-000001')
    with pytest.raises(ValueError, match='omitted'):
        inventory.replay_open_inventory(store=captured, root=root)


def test_completed_inventory_replays_preserved_bytes_after_user_output_is_removed(tmp_path):
    import shutil
    captured, frozen, root, call = fixture(tmp_path)
    result = execute(tmp_path, frozen, inventory.LocalInventoryClient(frozen.run_id, call))
    snapshot = root / 'attempt-000001/gateway'
    assert (snapshot / 'SHA256SUMS').read_bytes() == (result.destination / 'SHA256SUMS').read_bytes()
    shutil.rmtree(result.destination)
    assert inventory.replay_open_inventory(store=captured, root=root)[0]['completion']['manifest_sha256'] == result.manifest_sha256


def test_same_uid_unrelated_gateway_cannot_register(tmp_path):
    captured, frozen, root, _call = fixture(tmp_path)
    def rejected(payload):
        return inventory.handle_inventory_request(store=captured, root=root, peer_pid=2345,
            peer_uid=frozen.execution_uid, payload=payload,
            observer=lambda pid: subject(pid=pid, ticks=4250 if pid == 2345 else 4242), clock=lambda: 20)
    with pytest.raises(ValueError, match='outside the enrolled'):
        execute(tmp_path, frozen, inventory.LocalInventoryClient(frozen.run_id, rejected))
    assert inventory.replay_open_inventory(store=captured, root=root) == []
    assert not (tmp_path / 'operation.partial').exists()


def test_failed_command_has_a_completed_capture_without_becoming_success(tmp_path):
    captured, frozen, root, call = fixture(tmp_path)
    result = execute(tmp_path, frozen, inventory.LocalInventoryClient(frozen.run_id, call), returncode=1)
    assert result.observation.outcome.value == 'failed'
    assert result.observation.exit_code == 1
    assert inventory.replay_open_inventory(store=captured, root=root)[0]['completion'] is not None
