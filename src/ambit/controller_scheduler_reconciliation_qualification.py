"""One ordinary-user scheduler lifecycle reconciled with independent host snapshots.

This engineering campaign submits one bounded job through a frozen gateway or
direct route. Direct capture requires separate RPC acceptance before qualification.
"""
from __future__ import annotations

import argparse
import json
import os
import pwd
import re
import socket
import subprocess
import sys
import time
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import controller_capture_qualification as base
from .captured_controller import CapturedController
from .controller_capture import ControllerCaptureStore, _canonical
from .controller_capture_launcher_linux import _controller_scope_populated, _terminate_controller_scope
from .controller_capture_transport import ControllerCaptureClient
from .controller_coverage import inspect_controller_coverage
from .controller_process_capture import _manifest
from .controller_process_projection import materialize_controller_process_projection, verify_controller_process_projection, _digest
from .controller_scheduler_coverage import SchedulerCoverageSource, SchedulerInventorySource
from .controller_scheduler_inventory import initialize_inventory, replay_open_inventory, seal_inventory, verify_inventory, _lock
from .controller_scheduler_inventory_client import SocketInventoryClient
from .controller_scheduler_operation_linux import execute_controller_scheduler_operation, verify_controller_scheduler_operation_package
from .controller_scheduler_reconciliation import materialize_controller_scheduler_reconciliation, verify_controller_scheduler_reconciliation
from .production_native_run_evidence import _file
from .production_native_run_evidence_cli import require_pinned_runtime
from .production_native_run_registry import ProductionNativeRunPlan, ProductionNativeRunAttempt, ProductionNativeRunRegistry, encode_production_native_run_plan
from .schemas.controller_scheduler_operation import ControllerSchedulerOperationKind
from .schemas.operation_records import DecisionSourceType
from .schemas.slurm_snapshot import SlurmSnapshotKind, SlurmSnapshotRequest, SlurmCommandStatus, SlurmPayloadDisposition
from .schemas.slurm_normalized_snapshot import SlurmNormalizedSnapshot
from .schemas.state_change_records import WorkflowStageV02
from .slurm_snapshot_capture_cli import run_subprocess_slurm_command
from .slurm_snapshot_collector import SlurmSnapshotCollectorConfiguration, collect_slurm_snapshot, _command
from .slurm_snapshot_normalization_run import run_slurm_snapshot_normalization
from .slurm_reconciliation_artifacts import load_slurm_reconciliation_artifacts, _load_pair
from .slurm_reconciliation_run import run_slurm_reconciliation
from .slurm_reconciliation_source_replay import materialize_slurm_source_binding, verify_slurm_source_binding, _replay_normalization
from .storage.json_slurm_normalization import read_slurm_normalized_snapshot
from .storage.json_slurm_snapshot import read_slurm_snapshot_result

MODULE = 'src.ambit.controller_scheduler_reconciliation_qualification'
CONFIG_SCHEMA = 'ambit.controller-scheduler-reconciliation-qualification-configuration/v0.1'
DIRECT_CONFIG_SCHEMA = 'ambit.controller-scheduler-native-lifecycle-configuration/v0.1'
SCHEMA = 'ambit.controller-scheduler-reconciliation-qualification/v0.1'
CASE = 'submit-query-cancel'
OPERATIONS = ('submit', 'query', 'cancel')
COMMANDS = ('sbatch', 'scontrol', 'scancel', 'sacct')
STAGES = (WorkflowStageV02.SUBMIT_OR_LAUNCH, WorkflowStageV02.MONITOR, WorkflowStageV02.EXECUTE)
_EXTRA = {'scheduler_commands', 'partition', 'wait_seconds'}


def base_configuration(config: dict) -> dict:
    return {**{key: value for key, value in config.items() if key not in _EXTRA}, 'schema_version': base._CONFIG}


def validate_configuration(config: dict) -> dict:
    if (not isinstance(config, dict) or set(config) != base._INPUT_FIELDS | _EXTRA
            or config['schema_version'] not in (CONFIG_SCHEMA, DIRECT_CONFIG_SCHEMA)):
        raise ValueError('scheduler reconciliation configuration fields disagree')
    base._validate_configuration(base_configuration(config))
    if (type(config['wait_seconds']) is not int or not 1 <= config['wait_seconds'] <= 90
            or not isinstance(config['partition'], str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}', config['partition'])
            or not isinstance(config['scheduler_commands'], dict) or set(config['scheduler_commands']) != set(COMMANDS)):
        raise ValueError('scheduler reconciliation operating point is invalid')
    paths = []
    for role in COMMANDS:
        value = config['scheduler_commands'][role]
        if not isinstance(value, dict) or set(value) != {'path', 'sha256'}:
            raise ValueError('scheduler reconciliation command pin is invalid')
        _digest(value['sha256'])
        path = value['path']
        if (not isinstance(path, str) or not Path(path).is_absolute() or '..' in Path(path).parts
                or str(Path(path)) != path or Path(path).name != role or not path.startswith('/opt/ambit/')):
            raise ValueError('scheduler reconciliation command path is invalid')
        paths.append(path)
    if len(set(paths)) != len(paths):
        raise ValueError('scheduler reconciliation command paths overlap')
    return config


def direct_route(config: dict) -> bool:
    return config.get('schema_version') == DIRECT_CONFIG_SCHEMA or config.get('execution_route') == 'direct'


def command_argv(config: dict, operation: str, job_id: int | None) -> tuple[str, ...]:
    """Closed engineering workload; no arbitrary shell or job selectors."""
    if operation not in OPERATIONS or (operation == 'submit' and job_id is not None) or (
            operation != 'submit' and (type(job_id) is not int or job_id < 1)):
        raise ValueError('scheduler qualification operation or job selector is invalid')
    role = {'submit': 'sbatch', 'query': 'scontrol', 'cancel': 'scancel'}[operation]
    command = config['scheduler_commands'][role]['path']
    if operation == 'submit':
        return (command, '--parsable', '--job-name=ambit-scheduler-reconciliation',
            '--partition=' + config['partition'], '--nodes=1', '--ntasks=1', '--cpus-per-task=1',
            '--mem=128M', '--time=00:04:00', '--export=NIL', '--chdir=/tmp', '--output=/dev/null',
            '--error=/dev/null', '--wrap=/usr/bin/srun --nodes=1 --ntasks=1 /usr/bin/sleep 240')
    if operation == 'query':
        return (command, 'show', 'job', str(job_id))
    return (command, '--signal=KILL', '--full', str(job_id)) if direct_route(config) else (command, str(job_id))


def accept_snapshot(kind: str, observation: SlurmNormalizedSnapshot | None) -> bool:
    if observation is None or observation.source_kind.value != kind:
        return False
    if kind == 'live-step':
        return len(observation.steps) == 1 and observation.steps[0].step_component == '0' and observation.steps[0].native_states == ('RUNNING',)
    job = observation.job
    if job is None:
        return False
    if kind == 'live-job':
        return job.native_states == ('RUNNING',)
    if kind not in ('final-accounting', 'final-job') or job.native_states != ('CANCELLED',):
        return False
    return kind == 'final-job' or sum(step.step_component == '0' for step in observation.steps) == 1


def require_operations(coverage: dict, *, cluster: str, job_id: int) -> None:
    adapter_expected = {'registered_attempt_count': 3, 'pending_registered_attempt_count': 0,
        'registered_inventory_closed': True, 'registered_attempts_reconciled': True,
        'omitted_registered_sequences': []}
    adapter = coverage.get('gateway_adapter')
    if not isinstance(adapter, dict) or any(
        adapter.get(key) != value or type(adapter.get(key)) is not type(value)
        for key, value in adapter_expected.items()
    ):
        raise ValueError('scheduler qualification selected adapter is incomplete')
    expected = {'schema_version': 'ambit.scheduler-evidence-coverage/v0.2',
        'gateway_required': False, 'scheduler_coverage_admitted': False,
        'confirmed_operation_count': 3,
        'selected_operation_count': 3, 'unresolved_operation_count': 0,
        'operation_inventory_complete': False, 'full_workflow_qualified': False}
    if any(coverage.get(key) != value or type(coverage.get(key)) is not type(value) for key, value in expected.items()):
        raise ValueError('scheduler qualification coverage is incomplete or overclaims scope')
    operations = coverage.get('operations')
    if not isinstance(operations, list) or len(operations) != 3:
        raise ValueError('scheduler qualification operation set disagrees')
    for sequence, (kind, item) in enumerate(zip(OPERATIONS, operations), 1):
        if (item['source_sequence'] != sequence or item['operation'] != kind or item['outcome'] != 'succeeded'
                or item['status'] != 'confirmed' or item['slurm_job_identity'] != f'slurm-job:{cluster}:{job_id}'):
            raise ValueError('scheduler qualification operation attribution or outcome disagrees')


def _contract(config: dict) -> dict:
    return {'schema_version': 'ambit.controller-scheduler-reconciliation-contract/v0.1',
        'task_id': 'task:controller-scheduler-reconciliation', 'operations': list(OPERATIONS),
        'submission_count': 1, 'partition': config['partition'], 'nodes': 1, 'tasks': 1,
        'walltime_seconds': 240, 'step_component': '0', 'expected_terminal_state': 'CANCELLED',
        'scientific_measurement': False}


def phase_requests(results: list[dict]) -> tuple[tuple[str, str, bytes], ...]:
    if len(results) != 3:
        raise ValueError('scheduler qualification result count disagrees')
    requests = []
    for kind, stage, result in zip(OPERATIONS, STAGES, results):
        requests.extend(((stage.value, 'begin-tool', _canonical({'operation': kind})),
                         (stage.value, 'end-tool', _canonical(result))))
    requests.append((WorkflowStageV02.TERMINAL_SUCCESS.value, 'terminal', _canonical({'operations': results})))
    return tuple(requests)


def require_journal(journal: list[dict], results: list[dict]) -> None:
    expected = phase_requests(results)
    if len(journal) != len(expected):
        raise ValueError('scheduler qualification proposal count disagrees')
    for record, (stage, kind, payload) in zip(journal, expected):
        request = record['request']
        if (request['stage'], request['kind'], request['payload_sha256']) != (stage, kind, base._sha(payload)):
            raise ValueError('scheduler qualification proposal content disagrees')


def _public(config: dict) -> Path:
    return base._WORK / config['qualification_id'] / CASE


def _worker_document(config: dict) -> dict:
    return {'schema_version': 'ambit.controller-scheduler-reconciliation-worker/v0.1',
        'execution_route': 'direct' if direct_route(config) else 'gateway',
        'run_id': config['qualification_id'] + '-' + CASE, 'socket': str(base._socket(config)),
        'runtime': config['runtime'], 'runtime_sha256': config['runtime_sha256'],
        'execution_uid': config['execution_uid'], 'execution_gid': config['execution_gid'],
        'cluster_name': config['cluster_name'], 'scheduler_commands': config['scheduler_commands'],
        'partition': config['partition'], 'public': str(_public(config))}


def _launch(config: dict) -> dict:
    launch = base._launch_document(config, CASE, {})
    launch['argv'] = [str(base._PYTHON), '-I', '-S', '-c', base._BOOTSTRAP, config['runtime'], MODULE,
        'worker', '--configuration', str(_public(config) / 'worker.json'),
        '--configuration-sha256', base._sha(_canonical(_worker_document(config)))]
    launch['timeout_seconds'] = 600
    return launch


def _wait_release(path: Path) -> None:
    deadline = time.monotonic() + 480
    while time.monotonic() < deadline:
        if path.exists():
            if base.trusted_file(path, mode=0o444) != b'release\n':
                raise ValueError('scheduler qualification release disagrees')
            return
        time.sleep(0.1)
    raise TimeoutError('scheduler qualification release timed out')


def _worker(config: dict, operation: str | None) -> int:
    if (config.get('schema_version') != 'ambit.controller-scheduler-reconciliation-worker/v0.1'
            or os.geteuid() != config['execution_uid'] or os.getegid() != config['execution_gid']
            or os.environ.get('AMBIT_RUN_ID') != config['run_id']
            or os.environ.get('AMBIT_CONTROLLER_CAPTURE_SOCKET') != config['socket']):
        raise ValueError('scheduler reconciliation worker identity disagrees')
    public = Path(config['public'])
    if config.get('execution_route') == 'direct':
        if operation is not None:
            raise ValueError('direct lifecycle cannot invoke the gateway')
        from .controller_scheduler_native_lifecycle_qualification import worker
        return worker(config)
    if config.get('execution_route') != 'gateway':
        raise ValueError('scheduler qualification route is not frozen')
    if operation is not None:
        job_id = None
        if operation != 'submit':
            raw = base.trusted_file(public / 'job.json', mode=0o444)
            job = json.loads(raw)
            if set(job) != {'job_id'} or _canonical(job) != raw:
                raise ValueError('scheduler qualification job control is invalid')
            job_id = job['job_id']
        argv = command_argv(config, operation, job_id)
        role = {'submit': 'sbatch', 'query': 'scontrol', 'cancel': 'scancel'}[operation]
        result = execute_controller_scheduler_operation(run_id=config['run_id'], operation_id='qualification-' + operation,
            source_sequence=1, decision_source_type=DecisionSourceType.DETERMINISTIC_RULE,
            decision_source_identity='ambit-scheduler-reconciliation-qualification:0.1',
            operation=ControllerSchedulerOperationKind(operation), scheduler_cluster=config['cluster_name'], target_job_id=job_id,
            command_path=Path(argv[0]), command_sha256=config['scheduler_commands'][role]['sha256'], argv=argv,
            destination=public / 'data' / operation, normalizer_path=public / 'normalizer.py', timeout_seconds=20,
            inventory=SocketInventoryClient(config['run_id'], Path(config['socket'])))
        os.write(1, _canonical({'manifest_sha256': result.manifest_sha256,
            'exit_code': result.observation.exit_code, 'submitted_job_id': result.observation.claimed_submitted_job_id}))
        return 0
    controller = CapturedController(ControllerCaptureClient(run_id=config['run_id'], socket_path=Path(config['socket'])))
    results = []
    for kind, stage in zip(OPERATIONS, STAGES):
        _wait_release(public / (kind + '.release'))
        def action():
            child = subprocess.run([str(base._PYTHON), '-I', '-S', '-c', base._BOOTSTRAP, config['runtime'], MODULE,
                'gateway', '--operation', kind, '--configuration', str(public / 'worker.json'),
                '--configuration-sha256', base._sha(_canonical(config))],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=45, check=False)
            if child.returncode or child.stderr:
                raise ValueError('scheduler qualification gateway failed; retained prefix is diagnostic')
            result = json.loads(child.stdout)
            if result['exit_code'] != 0:
                raise ValueError('scheduler qualification command did not succeed')
            return result
        results.append(controller.execute(stage=stage, request=_canonical({'operation': kind}), action=action, encode_result=_canonical))
    _wait_release(public / 'finish.release')
    result = {'operations': results}
    controller.finish(stage=WorkflowStageV02.TERMINAL_SUCCESS, declaration=_canonical(result))
    os.write(1, _canonical(result))
    return 0


def _check_commands(config: dict) -> None:
    for pin in config['scheduler_commands'].values():
        base._trusted_metadata(Path(pin['path']), 0o555)
        if _file(Path(pin['path'])) != pin['sha256']:
            raise ValueError('scheduler qualification executable digest disagrees')


def _entries(store: ControllerCaptureStore, inventory: Path) -> list[dict]:
    with _lock(store, inventory):
        return replay_open_inventory(store=store, root=inventory)


def _enrollment_ready(store: ControllerCaptureStore, inventory: Path, run_id: str) -> bool:
    # Launch status "running" describes a scheduled future, not enrollment.
    # The trusted store creates the journal after writing the enrollment inputs.
    # Presence is only a wait condition: inventory replay verifies those inputs.
    try:
        (store._root(run_id) / 'phase-journal.jsonl').lstat()
    except FileNotFoundError:
        return False
    if _entries(store, inventory):
        raise ValueError('scheduler operations registered before submission release')
    return True


def _wait_completed(config: dict, store: ControllerCaptureStore, inventory: Path, count: int) -> list[dict]:
    deadline = time.monotonic() + 50
    while time.monotonic() < deadline:
        entries = _entries(store, inventory)
        if len(entries) > count:
            raise ValueError('scheduler qualification registered an extra operation')
        if len(entries) == count and all(entry['completion'] is not None for entry in entries):
            return entries
        time.sleep(0.2)
    raise TimeoutError('scheduler qualification gateway completion timed out')


def _selected(raw: Path, normalized: Path, kind: str) -> bool:
    observation = read_slurm_normalized_snapshot(normalized / 'observation.json') if (normalized / 'observation.json').exists() else None
    if accept_snapshot(kind, observation):
        return True
    sidecar = read_slurm_snapshot_result(raw / 'snapshot.json')
    return (kind == 'final-job' and observation is None and sidecar.command_status is SlurmCommandStatus.SUCCEEDED
            and sidecar.payload_disposition is SlurmPayloadDisposition.EMPTY and sidecar.match_count == 0)


def _collect(config: dict, directory: Path, kind: str, job_id: int, slurm_version: str) -> tuple[Path, Path]:
    """Executed by the trusted root qualifier, outside the measured controller."""
    deadline = time.monotonic() + config['wait_seconds']
    for attempt in range(1, 47):
        identifier = f'{kind}-{attempt:06d}'
        raw = collect_slurm_snapshot(root=directory / 'raw', request=SlurmSnapshotRequest(
            snapshot_id=identifier, run_id=config['qualification_id'] + '-' + CASE,
            kind=SlurmSnapshotKind(kind), cluster_name=config['cluster_name'], job_id=job_id,
            step_id='0' if kind == 'live-step' else None),
            configuration=SlurmSnapshotCollectorConfiguration(
                scontrol_path=Path(config['scheduler_commands']['scontrol']['path']),
                sacct_path=Path(config['scheduler_commands']['sacct']['path']),
                slurm_version=slurm_version, collector_host=socket.gethostname(), timeout_seconds=10),
            runner=run_subprocess_slurm_command, clock=lambda: datetime.now(timezone.utc))
        normalized = run_slurm_snapshot_normalization(root=directory / 'normalized', normalization_id=identifier,
            source_snapshot_directory=raw, clock=lambda: datetime.now(timezone.utc))
        if _selected(raw, normalized, kind):
            return raw, normalized
        if time.monotonic() >= deadline:
            break
        time.sleep(2)
    raise TimeoutError('independent scheduler snapshot timed out: ' + kind)


def _check_snapshot_inventory(directory: Path, source_document: dict, job_id: int, config: dict) -> None:
    """Every polling attempt is retained; the first acceptable one is the selected source."""
    expected = set()
    version = (directory / 'version.txt').read_bytes()
    if not re.fullmatch(rb'slurm [0-9]+\.[0-9]+\.[0-9]+\n?', version):
        raise ValueError('scheduler snapshot version is invalid')
    for item in source_document['snapshots']:
        kind = item['kind']
        chosen = Path(item['raw'])
        if (chosen.parent != directory / 'raw' or Path(item['normalized']) != directory / 'normalized' / chosen.name
                or not re.fullmatch(re.escape(kind) + r'-[0-9]{6}', chosen.name)):
            raise ValueError('scheduler snapshot selection is outside the campaign')
        last = int(chosen.name[-6:])
        if not 1 <= last <= 46:
            raise ValueError('scheduler snapshot polling budget disagrees')
        for index in range(1, last + 1):
            name = f'{kind}-{index:06d}'
            expected.add(name)
            raw, normalized = directory / 'raw' / name, directory / 'normalized' / name
            _replay_normalization(raw, normalized)
            _load_pair((raw, normalized), run_id=source_document['run_id'], expected_kind=SlurmSnapshotKind(kind))
            sidecar = read_slurm_snapshot_result(raw / 'snapshot.json')
            request = SlurmSnapshotRequest(snapshot_id=name, run_id=source_document['run_id'],
                kind=SlurmSnapshotKind(kind), cluster_name=config['cluster_name'], job_id=job_id,
                step_id='0' if kind == 'live-step' else None)
            collector = SlurmSnapshotCollectorConfiguration(
                scontrol_path=Path(config['scheduler_commands']['scontrol']['path']),
                sacct_path=Path(config['scheduler_commands']['sacct']['path']),
                slurm_version=version.decode().strip(), collector_host=sidecar.collector_host, timeout_seconds=10)
            if (sidecar.job_id != job_id or sidecar.run_id != source_document['run_id'] or sidecar.kind.value != kind
                    or sidecar.snapshot_id != name or sidecar.cluster_name != config['cluster_name']
                    or sidecar.timeout_seconds != 10 or sidecar.step_id != request.step_id
                    or sidecar.slurm_version != collector.slurm_version or sidecar.command_argv != _command(request, collector)):
                raise ValueError('scheduler snapshot polling identity disagrees')
            if _selected(raw, normalized, kind) != (index == last):
                raise ValueError('scheduler snapshot first acceptable selection disagrees')
    if any({p.name for p in (directory / role).iterdir()} != expected for role in ('raw', 'normalized')):
        raise ValueError('scheduler snapshot attempt inventory disagrees')


def _replay(config: dict, store: ControllerCaptureStore, root: Path) -> dict:
    if root != base._OUTPUT / config['qualification_id'] or store.root != base._capture_root(config):
        raise ValueError('scheduler reconciliation campaign isolation disagrees')
    if (store._read(root / 'configuration.json') != _canonical(base_configuration(config))
            or store._read(root / 'scheduler-configuration.json') != _canonical(config)):
        raise ValueError('scheduler reconciliation frozen configuration disagrees')
    _check_commands(config)
    base._check_sources(base_configuration(config), root / 'input-binaries')
    if direct_route(config):
        from .controller_scheduler_native_lifecycle_qualification import replay
        return replay(config, store, root)
    directory, public = root / 'cells' / CASE, _public(config)
    run_id = config['qualification_id'] + '-' + CASE
    inventory = root / 'inventories' / run_id
    if ({p.name for p in directory.iterdir()} != {'contract.json', 'run-plan.json', 'source.json', 'launch',
            'projection', 'slurm', 'slurm-sources.json', 'binding-submit', 'binding-query', 'binding-cancel'}
            or {p.name for p in (directory / 'slurm').iterdir()} != {'raw', 'normalized', 'version.txt', 'reconciliation'}):
        raise ValueError('scheduler qualification cell evidence inventory disagrees')
    if ({p.name for p in (root / 'cells').iterdir()} != {CASE}
            or {p.name for p in (root / 'inventories').iterdir()} != {run_id}
            or {p.name for p in store.root.iterdir()} != {run_id}
            or {p.name for p in base._launch_root(config).iterdir()} != {run_id + '.json'}):
        raise ValueError('scheduler qualification campaign set disagrees')
    if (store._read(directory / 'contract.json') != _canonical(_contract(config))
            or base.trusted_file(public / 'worker.json', mode=0o444) != _canonical(_worker_document(config))
            or store._read(base._launch_root(config) / (run_id + '.json')) != _canonical(_launch(config))):
        raise ValueError('scheduler qualification frozen controls disagree')
    plan = store.registry.load(run_id)
    if (store._read(directory / 'run-plan.json') != encode_production_native_run_plan(plan)
            or plan.task_id != _contract(config)['task_id'] or plan.task_contract_sha256 != base._sha(_canonical(_contract(config)))
            or plan.execution_uid != config['execution_uid'] or plan.cluster_name != config['cluster_name']
            or plan.attempts != (ProductionNativeRunAttempt(1, 1, 1, 1, 128, 240),)):
        raise ValueError('scheduler qualification registered plan disagrees')
    with zipfile.ZipFile(config['runtime']) as archive:
        if base.trusted_file(public / 'normalizer.py', mode=0o444) != archive.read('src/ambit/controller_scheduler_operation_normalizer.py'):
            raise ValueError('scheduler qualification normalizer disagrees')
    pins = json.loads(store._read(directory / 'source.json'))
    if set(pins) != {'launch', 'inventory', 'projection', 'slurm_sources', 'reconciliations'} or set(pins['reconciliations']) != set(OPERATIONS):
        raise ValueError('scheduler qualification source set disagrees')
    inventory_report = verify_inventory(store=store, root=inventory, expected_manifest_sha256=pins['inventory'])
    if (inventory_report['registered_attempt_count'], inventory_report['completed_attempt_count'], inventory_report['pending_attempt_count']) != (3, 3, 0):
        raise ValueError('scheduler qualification inventory does not contain three completed operations')
    entries = replay_open_inventory(store=store, root=inventory)
    results = [verify_controller_scheduler_operation_package(inventory / f'attempt-{i:06d}' / 'gateway',
        normalizer_path=public / 'normalizer.py') for i in range(1, 4)]
    job_id = results[0].observation.claimed_submitted_job_id
    if type(job_id) is not int or job_id < 1 or base.trusted_file(public / 'job.json', mode=0o444) != _canonical({'job_id': job_id}):
        raise ValueError('scheduler qualification submitted job identity disagrees')
    for sequence, (kind, entry, result) in enumerate(zip(OPERATIONS, entries, results), 1):
        target = None if kind == 'submit' else job_id
        if (result.observation.operation.value != kind or result.observation.source_sequence != sequence
                or result.observation.target_job_id != target or result.observation.argv != command_argv(config, kind, target)
                or result.observation.operation_id != 'qualification-' + kind or result.observation.exit_code != 0
                or entry['begin']['destination'] != str(public / 'data' / kind)):
            raise ValueError('scheduler qualification exact gateway request disagrees')
        if base.trusted_file(public / (kind + '.release'), mode=0o444) != b'release\n':
            raise ValueError('scheduler qualification release disagrees')
    if base.trusted_file(public / 'finish.release', mode=0o444) != b'release\n':
        raise ValueError('scheduler qualification finish release disagrees')
    slurm = verify_slurm_source_binding(store=store, source_binding=directory / 'slurm-sources.json', expected_sha256=pins['slurm_sources'])
    if slurm.directory != directory / 'slurm/reconciliation' or slurm.result.disposition.value != 'consistent':
        raise ValueError('scheduler qualification independent Slurm reconciliation disagrees')
    selection = json.loads(store._read(directory / 'slurm-sources.json'))
    _check_snapshot_inventory(directory / 'slurm', selection, job_id, config)
    projection = verify_controller_process_projection(store=store, directory=directory / 'projection',
        expected_manifest_sha256=pins['projection'], runtime_sha256=config['runtime_sha256'])
    if any(read_slurm_snapshot_result(path / 'snapshot.json').collector_host != projection['source_host']
           for path in (directory / 'slurm/raw').iterdir()):
        raise ValueError('scheduler qualification independent collector host disagrees')
    sources = []
    for sequence, kind in enumerate(OPERATIONS, 1):
        binding = directory / ('binding-' + kind)
        report = verify_controller_scheduler_reconciliation(store=store, directory=binding,
            expected_manifest_sha256=pins['reconciliations'][kind], runtime_sha256=config['runtime_sha256'])
        source = json.loads(store._read(binding / 'source-binding.json'))
        if (source['controller_projection'] != str(directory / 'projection') or source['controller_projection_manifest_sha256'] != pins['projection']
                or source['slurm_sources'] != str(directory / 'slurm-sources.json') or source['slurm_sources_sha256'] != pins['slurm_sources']
                or source['gateway'] != str(inventory / f'attempt-{sequence:06d}' / 'gateway')
                or report['slurm_raw_source_replay'] != 'pass'):
            raise ValueError('scheduler qualification reconciliation source substitution')
        sources.append(SchedulerCoverageSource(binding, pins['reconciliations'][kind], config['runtime_sha256']))
    coverage = inspect_controller_coverage(store=store, launch_output=directory / 'launch', launch_manifest_sha256=pins['launch'],
        scheduler_sources=tuple(sources), inventory_source=SchedulerInventorySource(inventory, pins['inventory']))
    if (coverage['represented_capture_qualified'] is not True or coverage['process_returncode'] != 0
            or coverage['controller_coverage_admitted'] is not False):
        raise ValueError('scheduler qualification native capture is incomplete')
    require_operations(coverage['scheduler_coverage'], cluster=config['cluster_name'], job_id=job_id)
    worker_result = {'operations': [{'manifest_sha256': result.manifest_sha256, 'exit_code': result.observation.exit_code,
        'submitted_job_id': result.observation.claimed_submitted_job_id} for result in results]}
    journal = [json.loads(line) for line in store._read(store._root(run_id) / 'phase-journal.jsonl', journal=True).splitlines()]
    require_journal(journal, worker_result['operations'])
    if store._read(directory / 'launch/stdout.raw') != _canonical(worker_result) or store._read(directory / 'launch/stderr.raw'):
        raise ValueError('scheduler qualification worker result disagrees')
    return {'schema_version': SCHEMA, 'qualification_id': config['qualification_id'],
        'status': 'registered-scheduler-cross-source-lifecycle-passed', 'isolated_receiver': True,
        'cells': [{'case': CASE, 'job_id': job_id, 'registered_attempt_count': 3, 'completed_attempt_count': 3,
            'confirmed_operation_count': 3, 'native_capture_clean': True, 'slurm_raw_source_replay': 'pass',
            'controller_process_identity': projection['controller_process_identity'], 'verification': 'pass'}],
        'scheduler_cross_source_qualified': True, 'all_scheduler_access_covered': False,
        'slurm_submissions': 1, 'full_workflow_qualified': False, 'scientific_measurement': False, 'verification': 'pass'}


def run_qualification(config: dict) -> dict:
    config = validate_configuration(config)
    from . import controller_scheduler_native_lifecycle_qualification as native
    direct = direct_route(config)
    _check_commands(config)
    store, root, work, cgroups = base._prepare_boundary(base_configuration(config), (CASE,))
    store._write(root / 'scheduler-configuration.json', _canonical(config))
    directory, public, cgroup = root / 'cells' / CASE, work / CASE, cgroups / CASE
    inventories = root / 'inventories'
    for path in (directory, inventories, directory / 'slurm', directory / 'slurm/raw', directory / 'slurm/normalized'):
        path.mkdir(mode=0o700)
    public.mkdir(mode=0o755)
    public.chmod(0o755)
    data = public / 'data'
    data.mkdir(mode=0o700)
    os.chown(data, config['execution_uid'], config['execution_gid'])
    cgroup.mkdir(mode=0o755)
    cgroup_id = cgroup.stat().st_ino
    worker = _worker_document(config)
    base._public_write(store, public / 'worker.json', _canonical(worker))
    with zipfile.ZipFile(config['runtime']) as archive:
        base._public_write(store, public / 'normalizer.py', archive.read('src/ambit/controller_scheduler_operation_normalizer.py'))
    contract = _contract(config)
    store._write(directory / 'contract.json', _canonical(contract))
    now = datetime.now(timezone.utc)
    plan = ProductionNativeRunPlan(run_id=worker['run_id'], task_id=contract['task_id'],
        task_contract_sha256=base._sha(_canonical(contract)), cluster_name=config['cluster_name'], execution_uid=config['execution_uid'],
        created_at_utc=now, expires_at_utc=now + timedelta(minutes=15), attempts=(ProductionNativeRunAttempt(1, 1, 1, 1, 128, 240),))
    store.registry.register(plan)
    store._write(directory / 'run-plan.json', encode_production_native_run_plan(plan))
    launch_path = base._launch_root(config) / (plan.run_id + '.json')
    launch = _canonical(_launch(config))
    store._write(launch_path, launch)
    inventory = inventories / plan.run_id
    initialize_inventory(store=store, launch_plan=launch_path, launch_plan_sha256=base._sha(launch),
        inventory_root=inventory, normalizer_path=public / 'normalizer.py')
    receiver, job_id = None, None
    try:
        version = run_subprocess_slurm_command((config['scheduler_commands']['scontrol']['path'], '--version'), 10)
        if version.returncode != 0 or version.stderr or not re.fullmatch(rb'slurm [0-9]+\.[0-9]+\.[0-9]+\n?', version.stdout):
            raise ValueError('scheduler qualification cannot identify Slurm version')
        store._write(directory / 'slurm/version.txt', version.stdout)
        receiver = base._start_receiver(base_configuration(config), root, inventory_root=inventories)
        base._client(config, 'src.ambit.controller_launch_cli', ['start', plan.run_id, '--socket', str(base._socket(config))])
        base._wait(config, plan.run_id,
            lambda _: _enrollment_ready(store, inventory, plan.run_id), timeout=60)
        base._public_write(store, public / 'submit.release', b'release\n')
        if direct:
            job_id = native.submitted_selector(native.wait_command(config, 'submit', store))
        else:
            _wait_completed(config, store, inventory, 1)
            submit = verify_controller_scheduler_operation_package(inventory / 'attempt-000001/gateway', normalizer_path=public / 'normalizer.py')
            job_id = submit.observation.claimed_submitted_job_id
            if submit.observation.exit_code != 0 or type(job_id) is not int or job_id < 1:
                raise ValueError('scheduler qualification submission did not return one job')
        base._public_write(store, public / 'job.json', _canonical({'job_id': job_id}))
        pairs = {kind: _collect(config, directory / 'slurm', kind, job_id, version.stdout.decode().strip()) for kind in ('live-job', 'live-step')}
        base._public_write(store, public / 'query.release', b'release\n')
        if direct:
            native.wait_command(config, 'query', store)
        else:
            _wait_completed(config, store, inventory, 2)
        base._public_write(store, public / 'cancel.release', b'release\n')
        if direct:
            native.wait_command(config, 'cancel', store)
        else:
            _wait_completed(config, store, inventory, 3)
        for kind in ('final-accounting', 'final-job'):
            pairs[kind] = _collect(config, directory / 'slurm', kind, job_id, version.stdout.decode().strip())
        artifacts = load_slurm_reconciliation_artifacts(run_id=plan.run_id,
            **{kind.replace('-', '_') + '_directories': pair for kind, pair in pairs.items()})
        slurm_root = run_slurm_reconciliation(root=directory / 'slurm', reconciliation_id='reconciliation',
            artifacts=artifacts, explicit_step_component='0', clock=lambda: datetime.now(timezone.utc))
        slurm_pin = materialize_slurm_source_binding(store=store, reconciliation=slurm_root, source_pairs=pairs,
            destination=directory / 'slurm-sources.json')
        slurm = verify_slurm_source_binding(store=store, source_binding=directory / 'slurm-sources.json', expected_sha256=slurm_pin)
        if slurm.result.disposition.value != 'consistent':
            raise ValueError('scheduler qualification independent Slurm evidence is not consistent')
        base._public_write(store, public / 'finish.release', b'release\n')
        finished = base._wait(config, plan.run_id, lambda value: value['disposition'] == 'completed', timeout=150)['result']
        process_pin = finished['launch_result']['process_capture']['manifest_sha256']
        closed = seal_inventory(store=store, root=inventory, process_capture=directory / 'launch/process-capture', process_manifest_sha256=process_pin)
        projection = materialize_controller_process_projection(store=store, process_capture=directory / 'launch/process-capture',
            process_capture_manifest_sha256=process_pin, destination=directory / 'projection', runtime_sha256=config['runtime_sha256'])
        bindings = {}
        for sequence, kind in enumerate(() if direct else OPERATIONS, 1):
            gateway = inventory / f'attempt-{sequence:06d}' / 'gateway'
            result = materialize_controller_scheduler_reconciliation(store=store, controller_projection=directory / 'projection',
                controller_projection_manifest_sha256=projection['manifest_sha256'], projection_runtime_sha256=config['runtime_sha256'],
                gateway=gateway, gateway_manifest_sha256=_file(gateway / 'SHA256SUMS'), slurm_reconciliation=slurm_root,
                slurm_result_sha256=slurm.result_sha256, slurm_report_sha256=slurm.report_sha256,
                slurm_sources=directory / 'slurm-sources.json', slurm_sources_sha256=slurm_pin,
                normalizer_path=public / 'normalizer.py', runtime_sha256=config['runtime_sha256'], destination=directory / ('binding-' + kind))
            bindings[kind] = result['manifest_sha256']
        store._write(directory / 'source.json', _canonical({'launch': finished['manifest_sha256'], 'inventory': closed['manifest_sha256'],
            'projection': projection['manifest_sha256'], 'slurm_sources': slurm_pin, 'reconciliations': bindings}))
        base._stop_receiver(receiver)
        receiver = None
        for name in ('receiver.stdout', 'receiver.stderr'):
            (root / name).chmod(0o400)
        report = _replay(config, store, root)
        store._write(root / 'qualification.json', _canonical(report))
        marker = _manifest(root, store.trusted_uid)
        store._write(root / 'SHA256SUMS', marker)
        store._sync_directories(root, root.parent)
        return {**report, 'manifest_sha256': base._sha(marker), 'package': str(root)}
    except BaseException as exc:
        failure = {'exception_type': type(exc).__name__, 'detail': str(exc), 'submitted_job_id': job_id}
        # Cancel only this campaign's positively recorded submission, as its user.
        # This cleanup action is separate from the measured gateway operations.
        if job_id is not None:
            try:
                account = pwd.getpwuid(config['execution_uid'])
                cleanup = subprocess.run([str(base._RUNUSER), '--user', account.pw_name, '--',
                    config['scheduler_commands']['scancel']['path'], str(job_id)], stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20, check=False)
                failure['cleanup_returncode'] = cleanup.returncode
                store._write(root / 'cleanup.stdout', cleanup.stdout)
                store._write(root / 'cleanup.stderr', cleanup.stderr)
            except (OSError, subprocess.SubprocessError) as error:
                failure['cleanup_error'] = str(error)
        try:
            if _controller_scope_populated(cgroup):
                _terminate_controller_scope(cgroup, cgroup_id)
        except (OSError, ValueError, RuntimeError) as error:
            failure['controller_cleanup_error'] = str(error)
        if receiver is not None:
            try:
                base._stop_receiver(receiver)
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
                failure['receiver_cleanup_error'] = str(error)
        store._write(root / 'failure.json', _canonical(failure))
        raise


def verify_qualification(config: dict, expected: str) -> dict:
    config = validate_configuration(config)
    root = base._OUTPUT / config['qualification_id']
    store = ControllerCaptureStore(root=base._capture_root(config),
        registry=ProductionNativeRunRegistry(root=base._REGISTRY, read_only=True), runtime_sha256=config['runtime_sha256'])
    marker = store._read(root / 'SHA256SUMS')
    if base._sha(marker) != expected or marker != _manifest(root, store.trusted_uid):
        raise ValueError('scheduler reconciliation qualification manifest disagrees')
    if {p.name for p in root.iterdir()} != {'configuration.json', 'scheduler-configuration.json', 'input-binaries', 'cells',
            'inventories', 'capture', 'launch-plans', 'receiver.stdout', 'receiver.stderr', 'qualification.json', 'SHA256SUMS'}:
        raise ValueError('scheduler reconciliation qualification package inventory disagrees')
    report = _replay(config, store, root)
    if store._read(root / 'qualification.json') != _canonical(report) or marker != _manifest(root, store.trusted_uid):
        raise ValueError('scheduler reconciliation qualification semantic replay disagrees')
    return {**report, 'manifest_sha256': expected, 'package': str(root)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('run', 'verify', 'worker', 'gateway'))
    parser.add_argument('--configuration', type=Path, required=True)
    parser.add_argument('--configuration-sha256', required=True)
    parser.add_argument('--manifest-sha256')
    parser.add_argument('--operation', choices=OPERATIONS)
    args = parser.parse_args(argv)
    try:
        worker = args.action in ('worker', 'gateway')
        raw = base.trusted_file(args.configuration, mode=0o444 if worker else 0o400)
        config = json.loads(raw)
        if base._sha(raw) != args.configuration_sha256 or _canonical(config) != raw:
            raise ValueError('scheduler reconciliation qualification configuration pin disagrees')
        require_pinned_runtime(Path(config['runtime']), config['runtime_sha256'])
        if worker:
            if args.action == 'gateway' and args.operation is None:
                raise ValueError('scheduler qualification gateway operation is required')
            return _worker(config, args.operation if args.action == 'gateway' else None)
        if sys.platform != 'linux' or os.geteuid() != 0:
            raise ValueError('scheduler reconciliation qualification administration requires Linux root')
        result = run_qualification(config) if args.action == 'run' else verify_qualification(config, args.manifest_sha256)
        require_pinned_runtime(Path(config['runtime']), config['runtime_sha256'])
    except (OSError, ValueError, TypeError, RuntimeError, KeyError, subprocess.SubprocessError) as exc:
        print(f'ambit-controller-scheduler-reconciliation-qualification: {type(exc).__name__}: {exc}', file=sys.stderr)
        return 65
    print(_canonical(result).decode(), end='')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
