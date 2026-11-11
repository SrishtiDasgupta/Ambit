"""Real ordinary-user gateway inventory qualification, separate from Slurm reconciliation.

The barriers hold the production gateway before its command or completion RPC.
They never manufacture scheduler results, sensor events, or inventory receipts.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from . import controller_capture_qualification as base
from .captured_controller import CapturedController
from .controller_capture import ControllerCaptureStore, _canonical, _subject
from .controller_capture_fault_controls import PinnedProcess, clock
from .controller_capture_fault_qualification import _worker_wait
from .controller_capture_launcher_linux import _controller_scope_populated, _terminate_controller_scope
from .controller_capture_transport import ControllerCaptureClient
from .controller_coverage import inspect_controller_coverage
from .controller_process_capture import _manifest
from .controller_scheduler_inventory import initialize_inventory, replay_open_inventory, seal_inventory, verify_inventory, _lock as inventory_lock
from .controller_scheduler_inventory_client import SocketInventoryClient
from .controller_scheduler_operation_linux import (execute_controller_scheduler_operation,
    verify_controller_scheduler_operation_package, ControllerSchedulerOperationResult, SchedulerAttemptInventory,
    _FILES, _read_regular, _request_from_completion)
from .production_native_run_evidence import _file
from .production_native_run_evidence_cli import require_pinned_runtime
from .production_native_run_registry import (ProductionNativeRunPlan, ProductionNativeRunAttempt,
    ProductionNativeRunRegistry, encode_production_native_run_plan)
from .schemas.controller_scheduler_operation import ControllerSchedulerOperation, ControllerSchedulerOperationKind
from .schemas.operation_records import DecisionSourceType
from .schemas.state_change_records import WorkflowStageV02
from .storage.json_controller_scheduler_operation import encode_controller_scheduler_operation

CASES = ('completed-query', 'concurrent-queries', 'before-command', 'before-completion')
SCHEMA = 'ambit.controller-scheduler-inventory-qualification/v0.1'
CONFIG_SCHEMA = 'ambit.controller-scheduler-inventory-qualification-configuration/v0.1'
MODULE = 'src.ambit.controller_scheduler_inventory_qualification'
_EXTRA = {'scheduler_command', 'scheduler_command_sha256', 'query_job_id'}


def case_contract(case: str) -> dict[str, object]:
    if case not in CASES:
        raise ValueError('scheduler inventory qualification case is unsupported')
    registered = 2 if case == 'concurrent-queries' else 1
    pending = int(case in ('before-command', 'before-completion'))
    return {'schema_version': 'ambit.controller-scheduler-inventory-contract/v0.1', 'case': case,
        'task_id': 'task:controller-scheduler-inventory:' + case,
        'registered': registered, 'completed': registered - pending, 'pending': pending,
        'slurm_submissions': 0, 'scientific_measurement': False}


def validate_counts(case: str, report: dict[str, object]) -> None:
    expected = case_contract(case)
    for name in ('registered', 'completed', 'pending'):
        if type(report[name + '_attempt_count']) is not int or report[name + '_attempt_count'] != expected[name]:
            raise ValueError('scheduler inventory qualification counts disagree')
    if (report['registered_inventory_closed'] is not True or report['all_scheduler_access_covered'] is not False
            or report['not_applicable_established'] is not False or report['full_workflow_qualified'] is not False):
        raise ValueError('scheduler inventory qualification scope disagrees')


class BarrierInventory:
    """Qualification stimulus around the actual production client, without replacing it."""
    def __init__(self, client: SchedulerAttemptInventory, barrier: Callable[[str], None]) -> None:
        self.client, self.barrier = client, barrier

    def begin(self, request: ControllerSchedulerOperation, destination: Path) -> int:
        sequence = self.client.begin(request, destination)
        self.barrier('command')
        return sequence

    def complete(self, result: ControllerSchedulerOperationResult) -> None:
        self.barrier('completion')
        self.client.complete(result)


def _configuration(value: dict) -> dict:
    if (not isinstance(value, dict) or set(value) != base._INPUT_FIELDS | _EXTRA
            or value['schema_version'] != CONFIG_SCHEMA):
        raise ValueError('scheduler qualification configuration fields disagree')
    base._validate_configuration(_base_configuration(value))
    path = Path(value['scheduler_command'])
    if not path.is_absolute() or '..' in path.parts or path.name != 'scontrol':
        raise ValueError('scheduler qualification executable path is invalid')
    from .controller_process_projection import _digest
    _digest(value['scheduler_command_sha256'])
    if type(value['query_job_id']) is not int or not 1 <= value['query_job_id'] <= 2147483647:
        raise ValueError('scheduler qualification query job ID is invalid')
    return value


def _base_configuration(config: dict) -> dict:
    return {**{k: v for k, v in config.items() if k not in _EXTRA}, 'schema_version': base._CONFIG}


def _worker_document(config: dict, case: str) -> dict:
    return {'schema_version': 'ambit.controller-scheduler-inventory-worker/v0.1', 'case': case,
        'run_id': config['qualification_id'] + '-' + case,
        'socket': str(base._socket(config)), 'runtime': config['runtime'], 'runtime_sha256': config['runtime_sha256'],
        'execution_uid': config['execution_uid'], 'execution_gid': config['execution_gid'],
        'cluster_name': config['cluster_name'], 'scheduler_command': config['scheduler_command'],
        'scheduler_command_sha256': config['scheduler_command_sha256'], 'query_job_id': config['query_job_id'],
        'public': str(base._WORK / config['qualification_id'] / case)}


def _launch(config: dict, case: str) -> dict:
    worker = _worker_document(config, case)
    launch = base._launch_document(config, case, {})
    launch['argv'] = [str(base._PYTHON), '-I', '-S', '-c', base._BOOTSTRAP, config['runtime'], MODULE,
        'worker', '--configuration', str(Path(worker['public']) / 'worker.json'),
        '--configuration-sha256', base._sha(_canonical(worker))]
    launch['timeout_seconds'] = 120
    return launch


def _ready(path: Path) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(b'ready\n')
        stream.flush()
        os.fsync(stream.fileno())


def _worker(config: dict, *, driver_index: int | None = None) -> int:
    if (config.get('schema_version') != 'ambit.controller-scheduler-inventory-worker/v0.1'
            or config['case'] not in CASES or os.geteuid() != config['execution_uid']
            or os.getegid() != config['execution_gid'] or os.environ.get('AMBIT_RUN_ID') != config['run_id']
            or os.environ.get('AMBIT_CONTROLLER_CAPTURE_SOCKET') != config['socket']):
        raise ValueError('scheduler qualification worker identity disagrees')
    public = Path(config['public'])
    count = case_contract(config['case'])['registered']
    if driver_index is not None:
        if not 1 <= driver_index <= count:
            raise ValueError('scheduler driver index is invalid')
        def barrier(stage: str) -> None:
            _ready(public / 'data' / f'{stage}-{driver_index}.ready')
            _worker_wait(public / f'{stage}-{driver_index}.release')
        command = Path(config['scheduler_command'])
        result = execute_controller_scheduler_operation(run_id=config['run_id'],
            operation_id=f'qualification-query-{driver_index}', source_sequence=1,
            decision_source_type=DecisionSourceType.DETERMINISTIC_RULE,
            decision_source_identity='ambit-scheduler-inventory-qualification:0.1',
            operation=ControllerSchedulerOperationKind.QUERY, scheduler_cluster=config['cluster_name'],
            target_job_id=config['query_job_id'], command_path=command, command_sha256=config['scheduler_command_sha256'],
            argv=(str(command), 'show', 'job', str(config['query_job_id'])),
            destination=public / 'data' / f'gateway-{driver_index}', normalizer_path=public / 'normalizer.py',
            timeout_seconds=20, inventory=BarrierInventory(SocketInventoryClient(config['run_id'], Path(config['socket'])), barrier))
        os.write(1, _canonical({'manifest_sha256': result.manifest_sha256, 'command_returncode': result.observation.exit_code}))
        return 0  # Capture success is independent of the real query's exit code.
    controller = CapturedController(ControllerCaptureClient(run_id=config['run_id'], socket_path=Path(config['socket'])))
    def release():
        _ready(public / 'data/ready')
        _worker_wait(public / 'release')
    controller.execute(stage=WorkflowStageV02.PREPARE, request=_canonical({'action': 'await-gateway-release'}),
        action=release, encode_result=lambda _: _canonical({'released': True}))
    def queries():
        children = []
        try:
            for index in range(1, count + 1):
                argv = [str(base._PYTHON), '-I', '-S', '-c', base._BOOTSTRAP, config['runtime'], MODULE,
                    'gateway', '--configuration', str(public / 'worker.json'),
                    '--configuration-sha256', base._sha(_canonical(config)), '--index', str(index)]
                children.append(subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE))
            results = []
            for child in children:
                stdout, stderr = child.communicate(timeout=75)
                expected = -signal.SIGKILL if config['case'] in ('before-command', 'before-completion') else 0
                if child.returncode != expected or stderr or (expected != 0 and stdout):
                    raise ValueError('scheduler qualification gateway exit disagrees')
                results.append({'gateway_returncode': child.returncode,
                    'result': json.loads(stdout) if stdout else None})
            return {'case': config['case'], 'gateways': results}
        finally:
            for child in children:
                if child.poll() is None:
                    child.kill()
                    child.communicate(timeout=5)
    result = controller.execute(stage=WorkflowStageV02.EXECUTE, request=_canonical(case_contract(config['case'])),
        action=queries, encode_result=_canonical)
    controller.finish(stage=WorkflowStageV02.TERMINAL_SUCCESS, declaration=_canonical(result))
    os.write(1, _canonical(result))
    return 0


def _wait_entries(store: ControllerCaptureStore, root: Path, public: Path, stage: str, count: int) -> list[dict]:
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        with inventory_lock(store, root):
            entries = replay_open_inventory(store=store, root=root)
        if len(entries) == count and all((public / 'data' / f'{stage}-{i}.ready').exists() for i in range(1, count + 1)):
            return entries
        time.sleep(0.05)
    raise TimeoutError('scheduler qualification gateway barrier timed out')


def _pin(entries: list[dict]) -> list[PinnedProcess]:
    pinned = []
    try:
        for entry in entries:
            observed = _subject(entry['begin']['gateway'])
            handle = PinnedProcess.open(observed.pid)
            pinned.append(handle)
            if handle.subject.identity_key != observed.identity_key or handle.subject.executable_sha256 != observed.executable_sha256:
                raise ValueError('scheduler qualification gateway lifetime changed')
        return pinned
    except BaseException:
        for handle in pinned:
            handle.close()
        raise


def _copy_gateway(store: ControllerCaptureStore, source: Path, target: Path, normalizer: Path) -> None:
    original = verify_controller_scheduler_operation_package(source, normalizer_path=normalizer)
    target.mkdir(mode=0o700)
    for name in sorted(_FILES - {'SHA256SUMS'}):
        store._write(target / name, _read_regular(source / name, name, allow_empty=True))
    store._write(target / 'SHA256SUMS', _read_regular(source / 'SHA256SUMS', 'gateway manifest'))
    replay = verify_controller_scheduler_operation_package(target, normalizer_path=normalizer)
    if replay.manifest_sha256 != original.manifest_sha256:
        raise ValueError('scheduler qualification gateway changed during preservation')


def _omission_probe(store: ControllerCaptureStore, root: Path) -> dict:
    """A resealed derived copy must fail for omitted registration, not bad checksums."""
    marker = _manifest(root, store.trusted_uid)
    try:
        verify_inventory(store=store, root=root, expected_manifest_sha256=base._sha(marker))
    except ValueError as exc:
        if str(exc) != 'scheduler inventory registered attempt was omitted':
            raise ValueError('scheduler omission probe failed for a different reason') from exc
        return {'rejected': True, 'reason': str(exc), 'resealed_manifest_sha256': base._sha(marker)}
    raise ValueError('scheduler omission probe was accepted')


def _verify_cell(config: dict, store: ControllerCaptureStore, root: Path, case: str) -> dict:
    directory, inv = root / 'cells' / case, root / 'inventories' / (config['qualification_id'] + '-' + case)
    members = {'source.json', 'contract.json', 'run-plan.json', 'barrier.json', 'launch'}
    if case == 'before-completion':
        members.add('unacknowledged-gateway')
    if {p.name for p in directory.iterdir()} != members:
        raise ValueError('scheduler qualification cell inventory disagrees')
    source = json.loads(store._read(directory / 'source.json'))
    launch_path = base._launch_root(config) / (config['qualification_id'] + '-' + case + '.json')
    launch_payload = _canonical(_launch(config, case))
    if (set(source) != {'launch_manifest_sha256', 'inventory_manifest_sha256'}
            or store._read(launch_path) != launch_payload or store._read(directory / 'contract.json') != _canonical(case_contract(case))):
        raise ValueError('scheduler qualification frozen source disagrees')
    plan = store.registry.load(config['qualification_id'] + '-' + case)
    if (store._read(directory / 'run-plan.json') != encode_production_native_run_plan(plan)
            or plan.task_id != case_contract(case)['task_id'] or plan.task_contract_sha256 != base._sha(_canonical(case_contract(case)))
            or plan.execution_uid != config['execution_uid'] or plan.cluster_name != config['cluster_name']
            or plan.attempts != (ProductionNativeRunAttempt(1, 1, 1, 1, 128, 60),)):
        raise ValueError('scheduler qualification registered plan disagrees')
    public = base._WORK / config['qualification_id'] / case
    if base.trusted_file(public / 'worker.json', mode=0o444) != _canonical(_worker_document(config, case)):
        raise ValueError('scheduler qualification public worker control disagrees')
    coverage = inspect_controller_coverage(store=store, launch_output=directory / 'launch',
        launch_manifest_sha256=source['launch_manifest_sha256'])
    if (coverage['represented_capture_qualified'] is not True or coverage['process_returncode'] != 0
            or coverage['controller_coverage_admitted'] is not False):
        raise ValueError('scheduler qualification native capture is incomplete')
    inventory = verify_inventory(store=store, root=inv, expected_manifest_sha256=source['inventory_manifest_sha256'])
    validate_counts(case, inventory)
    entries = replay_open_inventory(store=store, root=inv)
    evidence = json.loads(store._read(directory / 'barrier.json'))
    if (set(evidence) != {'gateways', 'barrier_boottime_ns', 'kill_boottime_ns', 'pidfd_signalling', 'gateway_prefix_absent'}
            or len(evidence['gateways']) != len(entries)
            or type(evidence['barrier_boottime_ns']) is not int):
        raise ValueError('scheduler qualification barrier evidence disagrees')
    interrupted = case in ('before-command', 'before-completion')
    if (evidence['pidfd_signalling'] is not interrupted or evidence['gateway_prefix_absent'] is not (case == 'before-command')
            or (interrupted and (type(evidence['kill_boottime_ns']) is not int
                or evidence['kill_boottime_ns'] < evidence['barrier_boottime_ns']))
            or (not interrupted and evidence['kill_boottime_ns'] is not None)):
        raise ValueError('scheduler qualification interruption evidence disagrees')
    launch_result = json.loads(store._read(directory / 'launch/launch-result.json'))
    finish = launch_result['process_capture']['controller_finished_boottime_ns']
    if (evidence['barrier_boottime_ns'] > finish
            or (interrupted and evidence['kill_boottime_ns'] > finish)):
        raise ValueError('scheduler qualification intervention exceeds the observed controller lifetime')
    worker_raw = store._read(directory / 'launch/stdout.raw')
    worker = json.loads(worker_raw)
    if worker_raw != _canonical(worker) or store._read(directory / 'launch/stderr.raw'):
        raise ValueError('scheduler qualification controller stdout/stderr disagrees')
    if set(worker) != {'case', 'gateways'} or worker['case'] != case or len(worker['gateways']) != len(entries):
        raise ValueError('scheduler qualification worker result disagrees')
    expected_results, outcomes = {}, []
    for entry, observed in zip(entries, evidence['gateways']):
        gateway = _subject(observed)
        begin = entry['begin']
        if (gateway.identity_key != _subject(begin['gateway']).identity_key
                or gateway.executable_sha256 != config['python_sha256']
                or begin['observed_boottime_ns'] > evidence['barrier_boottime_ns']):
            raise ValueError('scheduler qualification simultaneous gateway lifetimes disagree')
        request = entry['request']
        index = int(request['operation_id'].removeprefix('qualification-query-'))
        if (request['operation_id'] != f'qualification-query-{index}' or not 1 <= index <= len(entries)
                or index in expected_results or request['operation'] != 'query'
                or request['target_job_id'] != config['query_job_id']
                or request['command_path'] != config['scheduler_command']
                or request['command_sha256'] != config['scheduler_command_sha256']
                or request['argv'] != [config['scheduler_command'], 'show', 'job', str(config['query_job_id'])]
                or begin['destination'] != str(public / 'data' / f'gateway-{index}')):
            raise ValueError('scheduler qualification real command request disagrees')
        command_release = public / f'command-{index}.release'
        completion_release = public / f'completion-{index}.release'
        for path, required in ((command_release, case != 'before-command'), (completion_release, not interrupted)):
            if required:
                if base.trusted_file(path, mode=0o444) != b'release\n':
                    raise ValueError('scheduler qualification release disagrees')
            elif path.exists() or path.is_symlink():
                raise ValueError('scheduler qualification held barrier was released')
        if case == 'before-command':
            expected_results[index] = {'gateway_returncode': -signal.SIGKILL, 'result': None}
            continue
        package = directory / 'unacknowledged-gateway' if case == 'before-completion' else inv / f"attempt-{entry['sequence']:06d}" / 'gateway'
        result = verify_controller_scheduler_operation_package(package, normalizer_path=public / 'normalizer.py')
        if json.loads(encode_controller_scheduler_operation(_request_from_completion(result.observation))) != request:
            raise ValueError('scheduler qualification gateway request/result binding disagrees')
        if case == 'before-completion' and result.observation.finished_monotonic_ns > evidence['kill_boottime_ns']:
            raise ValueError('scheduler query did not finish before interrupted completion')
        outcomes.append({'sequence': entry['sequence'], 'command_returncode': result.observation.exit_code,
                         'outcome': result.observation.outcome.value})
        expected_results[index] = {'gateway_returncode': -signal.SIGKILL if interrupted else 0,
            'result': None if interrupted else {'manifest_sha256': result.manifest_sha256,
                                                'command_returncode': result.observation.exit_code}}
    if worker['gateways'] != [expected_results[i] for i in range(1, len(entries) + 1)]:
        raise ValueError('scheduler qualification gateway worker outcomes disagree')
    journal = [json.loads(line)['request'] for line in store._read(store._root(plan.run_id) / 'phase-journal.jsonl', journal=True).splitlines()]
    requests = [('prepare', 'begin-tool', {'action': 'await-gateway-release'}), ('prepare', 'end-tool', {'released': True}),
        ('execute', 'begin-tool', case_contract(case)), ('execute', 'end-tool', worker), ('terminal-success', 'terminal', worker)]
    if len(journal) != len(requests) or any((r['stage'], r['kind'], r['payload_sha256']) != (stage, kind, base._sha(_canonical(payload)))
            for r, (stage, kind, payload) in zip(journal, requests)):
        raise ValueError('scheduler qualification proposal sequence disagrees')
    return {'case': case, 'registered_attempt_count': inventory['registered_attempt_count'],
        'completed_attempt_count': inventory['completed_attempt_count'], 'pending_attempt_count': inventory['pending_attempt_count'],
        'registered_inventory_closed': True, 'all_scheduler_access_covered': False,
        'native_capture_clean': True, 'command_outcomes': outcomes, 'verification': 'pass'}


def _replay(config: dict, store: ControllerCaptureStore, root: Path) -> dict:
    base_config = _base_configuration(config)
    if (root != base._OUTPUT / config['qualification_id'] or store.root != base._capture_root(config)
            or store._read(root / 'configuration.json') != _canonical(base_config)
            or store._read(root / 'scheduler-configuration.json') != _canonical(config)
            or {p.name for p in (root / 'cells').iterdir()} != set(CASES)
            or {p.name for p in (root / 'inventories').iterdir()} != {config['qualification_id'] + '-' + c for c in CASES}
            or {p.name for p in base._launch_root(config).iterdir()} != {config['qualification_id'] + '-' + c + '.json' for c in CASES}
            or {p.name for p in store.root.iterdir()} != {config['qualification_id'] + '-' + c for c in CASES}):
        raise ValueError('scheduler qualification campaign inventory disagrees')
    base._check_sources(base_config, root / 'input-binaries')
    base._trusted_metadata(Path(config['scheduler_command']), 0o555)
    if _file(Path(config['scheduler_command'])) != config['scheduler_command_sha256']:
        raise ValueError('scheduler qualification executable digest disagrees')
    results = [_verify_cell(config, store, root, case) for case in CASES]
    probe = _omission_probe(store, root / 'omission-probe')
    return _report(config, results, probe)


def _report(config: dict, results: list[dict], probe: dict) -> dict:
    """Assemble the report after replay has verified its isolated capture roots."""
    return {'schema_version': SCHEMA, 'qualification_id': config['qualification_id'],
        'status': 'registered-scheduler-gateway-boundaries-passed', 'cells': results, 'omission_probe': probe,
        'isolated_receiver': True,
        'all_scheduler_access_covered': False, 'scheduler_cross_source_qualified': False,
        'slurm_submissions': 0, 'scientific_measurement': False, 'full_workflow_qualified': False,
        'verification': 'pass'}


def run_qualification(config: dict) -> dict:
    config = _configuration(config)
    base_config = _base_configuration(config)
    base._trusted_metadata(Path(config['scheduler_command']), 0o555)
    if _file(Path(config['scheduler_command'])) != config['scheduler_command_sha256']:
        raise ValueError('scheduler qualification executable digest disagrees')
    store, root, work, cgroups = base._prepare_boundary(base_config, CASES)
    store._write(root / 'scheduler-configuration.json', _canonical(config))
    inventories = root / 'inventories'
    inventories.mkdir(mode=0o700)
    receiver, active = None, None
    try:
        receiver = base._start_receiver(base_config, root, inventory_root=inventories)
        with zipfile.ZipFile(config['runtime']) as archive:
            normalizer = archive.read('src/ambit/controller_scheduler_operation_normalizer.py')
        for case in CASES:
            directory, public, cgroup = root / 'cells' / case, work / case, cgroups / case
            directory.mkdir(mode=0o700)
            public.mkdir(mode=0o755)
            public.chmod(0o755)
            data = public / 'data'
            data.mkdir(mode=0o700)
            os.chown(data, config['execution_uid'], config['execution_gid'])
            data.chmod(0o700)
            cgroup.mkdir(mode=0o755)
            active = (cgroup, cgroup.stat().st_ino)
            worker = _worker_document(config, case)
            base._public_write(store, public / 'worker.json', _canonical(worker))
            base._public_write(store, public / 'normalizer.py', normalizer)
            contract = case_contract(case)
            store._write(directory / 'contract.json', _canonical(contract))
            now = datetime.now(timezone.utc)
            plan = ProductionNativeRunPlan(run_id=worker['run_id'], task_id=contract['task_id'],
                task_contract_sha256=base._sha(_canonical(contract)), cluster_name=config['cluster_name'],
                execution_uid=config['execution_uid'], created_at_utc=now, expires_at_utc=now + timedelta(minutes=15),
                attempts=(ProductionNativeRunAttempt(1, 1, 1, 1, 128, 60),))
            store.registry.register(plan)
            store._write(directory / 'run-plan.json', encode_production_native_run_plan(plan))
            launch = _canonical(_launch(config, case))
            launch_path = base._launch_root(config) / (plan.run_id + '.json')
            store._write(launch_path, launch)
            inv = inventories / plan.run_id
            initialize_inventory(store=store, launch_plan=launch_path, launch_plan_sha256=base._sha(launch),
                inventory_root=inv, normalizer_path=public / 'normalizer.py')
            base._client(config, 'src.ambit.controller_launch_cli', ['start', plan.run_id, '--socket', str(base._socket(config))])
            base._wait(config, plan.run_id, lambda _: (data / 'ready').exists(), timeout=60)
            base._public_write(store, public / 'release', b'release\n')
            entries = _wait_entries(store, inv, public, 'command', contract['registered'])
            handles = _pin(entries)
            try:
                evidence = {'gateways': [h.subject.document() for h in handles], 'barrier_boottime_ns': clock(),
                            'kill_boottime_ns': None, 'pidfd_signalling': False, 'gateway_prefix_absent': False}
                if case == 'before-command':
                    if any(p.exists() or p.is_symlink() for p in (data / 'gateway-1', data / 'gateway-1.partial')):
                        raise ValueError('scheduler gateway created command evidence before release')
                    evidence['gateway_prefix_absent'] = True
                if case != 'before-command':
                    for i in range(1, contract['registered'] + 1):
                        base._public_write(store, public / f'command-{i}.release', b'release\n')
                    _wait_entries(store, inv, public, 'completion', contract['registered'])
                if case in ('before-command', 'before-completion'):
                    if case == 'before-completion':
                        _copy_gateway(store, data / 'gateway-1', directory / 'unacknowledged-gateway', public / 'normalizer.py')
                    evidence.update(kill_boottime_ns=clock(), pidfd_signalling=True)
                    handles[0].send(signal.SIGKILL)
                else:
                    for i in range(1, contract['registered'] + 1):
                        base._public_write(store, public / f'completion-{i}.release', b'release\n')
                store._write(directory / 'barrier.json', _canonical(evidence))
            finally:
                for handle in handles:
                    handle.close()
            completed = base._wait(config, plan.run_id, lambda value: value['disposition'] == 'completed', timeout=150)
            receipt = completed['result']
            inventory = seal_inventory(store=store, root=inv, process_capture=directory / 'launch/process-capture',
                process_manifest_sha256=receipt['launch_result']['process_capture']['manifest_sha256'])
            store._write(directory / 'source.json', _canonical({'launch_manifest_sha256': receipt['manifest_sha256'],
                'inventory_manifest_sha256': inventory['manifest_sha256']}))
            _verify_cell(config, store, root, case)
            active = None
        # Only this deliberately corrupted derived copy is changed; originals stay sealed.
        probe = root / 'omission-probe'
        shutil.copytree(inventories / (config['qualification_id'] + '-completed-query'), probe)
        shutil.rmtree(probe / 'attempt-000001')
        (probe / 'SHA256SUMS').unlink()
        store._write(probe / 'SHA256SUMS', _manifest(probe, store.trusted_uid))
        _omission_probe(store, probe)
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
        failure = {'exception_type': type(exc).__name__, 'detail': str(exc)}
        try:
            if active is not None and _controller_scope_populated(active[0]):
                _terminate_controller_scope(*active)
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as cleanup:
            failure['cleanup_failure'] = str(cleanup)
        if receiver is not None:
            try:
                base._stop_receiver(receiver)
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as cleanup:
                failure['receiver_cleanup_failure'] = str(cleanup)
        store._write(root / 'failure.json', _canonical(failure))
        raise


def verify_qualification(config: dict, expected: str) -> dict:
    config = _configuration(config)
    root = base._OUTPUT / config['qualification_id']
    if {p.name for p in root.iterdir()} != {'configuration.json', 'scheduler-configuration.json', 'input-binaries',
            'cells', 'inventories', 'capture', 'launch-plans', 'omission-probe', 'receiver.stdout', 'receiver.stderr',
            'qualification.json', 'SHA256SUMS'}:
        raise ValueError('scheduler qualification package boundary disagrees')
    store = ControllerCaptureStore(root=base._capture_root(config),
        registry=ProductionNativeRunRegistry(root=base._REGISTRY, read_only=True), runtime_sha256=config['runtime_sha256'])
    marker = store._read(root / 'SHA256SUMS')
    if base._sha(marker) != expected or marker != _manifest(root, store.trusted_uid):
        raise ValueError('scheduler qualification manifest disagrees')
    report = _replay(config, store, root)
    if store._read(root / 'qualification.json') != _canonical(report) or marker != _manifest(root, store.trusted_uid):
        raise ValueError('scheduler qualification semantic replay disagrees')
    return {**report, 'manifest_sha256': expected, 'package': str(root)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('run', 'verify', 'worker', 'gateway'))
    parser.add_argument('--configuration', type=Path, required=True)
    parser.add_argument('--configuration-sha256', required=True)
    parser.add_argument('--manifest-sha256')
    parser.add_argument('--index', type=int)
    args = parser.parse_args(argv)
    try:
        worker = args.action in ('worker', 'gateway')
        raw = base.trusted_file(args.configuration, mode=0o444 if worker else 0o400)
        config = json.loads(raw)
        if base._sha(raw) != args.configuration_sha256 or _canonical(config) != raw:
            raise ValueError('scheduler qualification configuration digest disagrees')
        require_pinned_runtime(Path(config['runtime']), config['runtime_sha256'])
        if worker:
            if args.action == 'gateway' and args.index is None:
                raise ValueError('scheduler gateway index is required')
            return _worker(config, driver_index=args.index if args.action == 'gateway' else None)
        if sys.platform != 'linux' or os.geteuid() != 0:
            raise ValueError('scheduler qualification administration requires Linux root')
        result = run_qualification(config) if args.action == 'run' else verify_qualification(config, args.manifest_sha256)
        require_pinned_runtime(Path(config['runtime']), config['runtime_sha256'])
    except (OSError, ValueError, TypeError, RuntimeError, KeyError, subprocess.SubprocessError) as exc:
        print(f'ambit-controller-scheduler-inventory-qualification: {type(exc).__name__}: {exc}', file=sys.stderr)
        return 65
    print(_canonical(result).decode(), end='')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
