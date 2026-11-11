"""Native outside-gateway client-exec qualification; no scheduler submissions.

Read-only query outcomes are worker reports, not independently reconciled Slurm
truth. The qualification establishes executable detection, never RPC coverage.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import controller_capture_qualification as base
from .captured_controller import CapturedController
from .controller_capture import ControllerCaptureStore, _canonical
from .controller_capture_fault_qualification import _worker_wait
from .controller_capture_launcher_linux import _controller_scope_populated, _terminate_controller_scope
from .controller_capture_transport import ControllerCaptureClient
from .controller_coverage import inspect_controller_coverage
from .controller_process_capture import _manifest
from .controller_process_projection import _digest, materialize_controller_process_projection
from .controller_scheduler_execution_audit import materialize_execution_audit, verify_execution_audit
from .controller_scheduler_inventory import initialize_inventory, seal_inventory, verify_inventory
from .controller_scheduler_reconciliation_qualification import _enrollment_ready
from .production_native_run_evidence_cli import require_pinned_runtime
from .production_native_run_registry import ProductionNativeRunPlan, ProductionNativeRunAttempt, ProductionNativeRunRegistry, encode_production_native_run_plan
from .schemas.state_change_records import WorkflowStageV02

CASES = ('direct-query', 'renamed-query', 'no-client')
SCHEMA = 'ambit.controller-scheduler-execution-qualification/v0.2'
CONFIG_SCHEMA = 'ambit.controller-scheduler-execution-qualification-configuration/v0.1'
MODULE = 'src.ambit.controller_scheduler_execution_qualification'
_EXTRA = {'scheduler_command', 'scheduler_command_sha256', 'query_job_id'}


def base_configuration(config: dict) -> dict:
    return {**{k: v for k, v in config.items() if k not in _EXTRA}, 'schema_version': base._CONFIG}


def validate_configuration(value: dict) -> dict:
    if not isinstance(value, dict) or set(value) != base._INPUT_FIELDS | _EXTRA or value['schema_version'] != CONFIG_SCHEMA:
        raise ValueError('execution qualification configuration fields disagree')
    base._validate_configuration(base_configuration(value))
    command = value['scheduler_command']
    if (not isinstance(command, str) or not Path(command).is_absolute() or '..' in Path(command).parts
            or str(Path(command)) != command or Path(command).name != 'scontrol' or '\0' in command):
        raise ValueError('execution qualification query executable is invalid')
    _digest(value['scheduler_command_sha256'])
    if type(value['query_job_id']) is not int or not 1 <= value['query_job_id'] <= 2147483647:
        raise ValueError('execution qualification query job is invalid')
    return value


def case_contract(case: str) -> dict:
    if case not in CASES:
        raise ValueError('execution qualification case is unsupported')
    return {'schema_version': 'ambit.controller-scheduler-execution-contract/v0.1', 'case': case,
        'task_id': 'task:controller-scheduler-execution:' + case,
        'unaccounted_executions': 0 if case == 'no-client' else 1,
        'registered_attempts': 0, 'slurm_submissions': 0, 'scientific_measurement': False}


def command_argv(config: dict, case: str) -> tuple[str, ...]:
    case_contract(case)
    if case == 'no-client':
        return ()
    command = (str(base._WORK / config['qualification_id'] / case / 'client-copy')
               if case == 'renamed-query' else config['scheduler_command'])
    return command, 'show', 'job', str(config['query_job_id'])


def require_audit(case: str, report: dict, *, registered_attempts: int) -> None:
    expected = case_contract(case)['unaccounted_executions']
    counts = {'selected_execution_count': expected, 'unaccounted_execution_count': expected,
              'matched_execution_count': 0, 'unresolved_execution_count': 0}
    if (type(registered_attempts) is not int or registered_attempts != 0
            or any(type(report.get(key)) is not int or report[key] != value for key, value in counts.items())
            or report.get('registered_coverage_complete') is not True
            or report.get('registrations_without_unique_exec') != []
            or any(report.get(key) is not False for key in ('all_scheduler_access_covered', 'not_applicable_established',
                                                          'full_workflow_qualified', 'platform_qualified'))
            or len(report.get('executions', [])) != expected):
        raise ValueError('execution qualification counts or coverage disagree')
    for row in report['executions']:
        if (row['status'] != 'unaccounted' or row['reason'] != 'no-matching-registered-command'
                or row['uncertain'] is not False or row['successful_exec_observed'] is not True
                or row['scheduler_outcome'] != 'unknown' or row['scheduler_outcome_uncertain'] is not True
                or row['registered_sequence'] is not None or row['candidate_registered_sequences'] != []
                or row['parent_process_vertex_id'] != report['controller_process_identity']
                or row['process_vertex_id'] == report['controller_process_identity']):
            raise ValueError('execution qualification native join or outcome disagrees')


def _worker_document(config: dict, case: str) -> dict:
    return {'schema_version': 'ambit.controller-scheduler-execution-worker/v0.1', 'case': case,
        'run_id': config['qualification_id'] + '-' + case, 'socket': str(base._socket(config)),
        'runtime': config['runtime'], 'runtime_sha256': config['runtime_sha256'],
        'execution_uid': config['execution_uid'], 'execution_gid': config['execution_gid'],
        'public': str(base._WORK / config['qualification_id'] / case), 'argv': list(command_argv(config, case)),
        'scheduler_command_sha256': config['scheduler_command_sha256']}


def _launch(config: dict, case: str) -> dict:
    launch = base._launch_document(config, case, {})
    worker = _worker_document(config, case)
    launch['argv'] = [str(base._PYTHON), '-I', '-S', '-c', base._BOOTSTRAP, config['runtime'], MODULE,
        'worker', '--configuration', str(Path(worker['public']) / 'worker.json'),
        '--configuration-sha256', base._sha(_canonical(worker))]
    launch['timeout_seconds'] = 90
    return launch


def _worker(config: dict) -> int:
    if (config.get('schema_version') != 'ambit.controller-scheduler-execution-worker/v0.1'
            or config['case'] not in CASES or os.geteuid() != config['execution_uid']
            or os.getegid() != config['execution_gid'] or os.environ.get('AMBIT_RUN_ID') != config['run_id']
            or os.environ.get('AMBIT_CONTROLLER_CAPTURE_SOCKET') != config['socket']):
        raise ValueError('execution qualification worker identity disagrees')
    controller = CapturedController(ControllerCaptureClient(run_id=config['run_id'], socket_path=Path(config['socket'])))
    controller.execute(stage=WorkflowStageV02.PREPARE, request=_canonical({'action': 'await-release'}),
        action=lambda: _worker_wait(Path(config['public']) / 'release'), encode_result=lambda _: _canonical({'released': True}))
    def query() -> dict:
        argv = config['argv']
        if config['case'] == 'no-client':
            if argv != []:
                raise ValueError('no-client control contains a command')
            return {'case': config['case'], 'argv': [], 'returncode': None, 'stdout_hex': '', 'stderr_hex': ''}
        if (not isinstance(argv, list) or len(argv) != 4 or argv[1:3] != ['show', 'job']
                or not isinstance(argv[3], str) or not argv[3].isascii() or not argv[3].isdigit()
                or not 1 <= int(argv[3]) <= 2147483647
                or base._sha(base.trusted_file(Path(argv[0]), mode=0o555)) != config['scheduler_command_sha256']):
            raise ValueError('execution qualification frozen query disagrees')
        # Deliberately no gateway call. The production audit must see this via
        # the native collectors, independently of the controller journal.
        result = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                timeout=20, check=False)
        return {'case': config['case'], 'argv': argv, 'returncode': result.returncode,
                'stdout_hex': result.stdout.hex(), 'stderr_hex': result.stderr.hex()}
    result = controller.execute(stage=WorkflowStageV02.EXECUTE, request=_canonical(case_contract(config['case'])),
                                action=query, encode_result=_canonical)
    controller.finish(stage=WorkflowStageV02.TERMINAL_SUCCESS, declaration=_canonical(result))
    os.write(1, _canonical(result))
    return 0  # Worker completion is separate from the scheduler query outcome.


def _query_bytes(config: dict) -> bytes:
    payload = base.trusted_file(Path(config['scheduler_command']), mode=0o555)
    if base._sha(payload) != config['scheduler_command_sha256']:
        raise ValueError('execution qualification scheduler executable digest disagrees')
    return payload


def _install_copy(store: ControllerCaptureStore, path: Path, payload: bytes) -> None:
    # Prepared under root-owned controls before the worker is launched. Set the
    # final mode explicitly: a private administrator umask must not hide it from
    # the ordinary-user qualification process.
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o500)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(payload)
        stream.flush()
        os.fchmod(stream.fileno(), 0o555)
        os.fsync(stream.fileno())
    store._sync_directories(path.parent)


def require_native_scheduler_coverage(coverage: dict) -> None:
    """Require replayed supporting evidence without inventing scheduler semantics."""
    scheduler = coverage.get('scheduler_coverage', {})
    if (coverage.get('represented_capture_qualified') is not True
            or coverage.get('process_returncode') != 0
            or coverage.get('controller_coverage_admitted') is not False
            or scheduler.get('schema_version') != 'ambit.scheduler-evidence-coverage/v0.1'
            or scheduler.get('gateway_required') is not False
            or scheduler.get('gateway_adapter') is not None
            or scheduler.get('selected_operation_count') != 0
            or scheduler.get('operations') != []
            or scheduler.get('applicability') != 'unresolved'
            or scheduler.get('operation_inventory_complete') is not False
            or scheduler.get('not_applicable_established') is not False
            or scheduler.get('scheduler_coverage_admitted') is not False
            or {item['source_kind'] for item in scheduler.get('sources', [])} != {
                'native-executable-capture', 'native-network-capture'}
            or any(item.get('scheduler_operation_semantics') != 'not-established'
                   or item.get('scheduler_outcome_semantics') != 'not-established'
                   or item.get('channel_clean') is not True for item in scheduler['sources'])):
        raise ValueError('execution qualification native scheduler coverage disagrees')


def _verify_cell(config: dict, store: ControllerCaptureStore, root: Path, case: str) -> dict:
    directory, public = root / 'cells' / case, base._WORK / config['qualification_id'] / case
    run_id = config['qualification_id'] + '-' + case
    inventory_root = root / 'inventories' / run_id
    if {p.name for p in directory.iterdir()} != {'contract.json', 'run-plan.json', 'source.json', 'launch', 'projection', 'audit'}:
        raise ValueError('execution qualification cell members disagree')
    plan = store.registry.load(run_id)
    if (store._read(directory / 'run-plan.json') != encode_production_native_run_plan(plan)
            or plan.task_id != case_contract(case)['task_id']
            or plan.task_contract_sha256 != base._sha(_canonical(case_contract(case)))
            or plan.execution_uid != config['execution_uid'] or plan.cluster_name != config['cluster_name']
            or plan.attempts != (ProductionNativeRunAttempt(1, 1, 1, 1, 128, 60),)
            or store._read(directory / 'contract.json') != _canonical(case_contract(case))
            or store._read(base._launch_root(config) / (run_id + '.json')) != _canonical(_launch(config, case))
            or base.trusted_file(public / 'worker.json', mode=0o444) != _canonical(_worker_document(config, case))
            or base.trusted_file(public / 'release', mode=0o444) != b'release\n'):
        raise ValueError('execution qualification frozen controls disagree')
    with zipfile.ZipFile(config['runtime']) as archive:
        if base.trusted_file(public / 'normalizer.py', mode=0o444) != archive.read('src/ambit/controller_scheduler_operation_normalizer.py'):
            raise ValueError('execution qualification normalizer disagrees')
    if case == 'renamed-query' and base.trusted_file(public / 'client-copy', mode=0o555) != _query_bytes(config):
        raise ValueError('execution qualification renamed bytes disagree')
    pins = json.loads(store._read(directory / 'source.json'))
    if set(pins) != {'launch', 'inventory', 'projection', 'audit'}:
        raise ValueError('execution qualification source set disagrees')
    coverage = inspect_controller_coverage(store=store, launch_output=directory / 'launch', launch_manifest_sha256=pins['launch'])
    require_native_scheduler_coverage(coverage)
    inventory = verify_inventory(store=store, root=inventory_root, expected_manifest_sha256=pins['inventory'])
    audit = verify_execution_audit(store=store, directory=directory / 'audit',
        expected_manifest_sha256=pins['audit'], runtime_sha256=config['runtime_sha256'])
    audit_source = json.loads(store._read(directory / 'audit/source-binding.json'))
    launch_result = json.loads(store._read(directory / 'launch/launch-result.json'))
    expected_source = {'schema_version': 'ambit.controller-scheduler-execution-audit-input/v0.1',
        'capture_runtime_sha256': config['producer_runtime_sha256'], 'runtime_sha256': config['runtime_sha256'],
        'projection': str(directory / 'projection'), 'projection_manifest_sha256': pins['projection'],
        'projection_runtime_sha256': config['runtime_sha256'], 'executable_capture': str(directory / 'launch/executable-capture'),
        'executable_manifest_sha256': launch_result['executable_capture']['manifest_sha256'],
        'inventory': str(inventory_root), 'inventory_manifest_sha256': pins['inventory'],
        'scheduler_sources': [], 'selected_digests': [config['scheduler_command_sha256']]}
    if audit_source != expected_source or audit['run_id'] != run_id or audit['task_id'] != plan.task_id:
        raise ValueError('execution qualification audit source substitution')
    require_audit(case, audit, registered_attempts=inventory['registered_attempt_count'])
    worker_raw = store._read(directory / 'launch/stdout.raw')
    worker = json.loads(worker_raw)
    if (worker_raw != _canonical(worker) or store._read(directory / 'launch/stderr.raw')
            or set(worker) != {'case', 'argv', 'returncode', 'stdout_hex', 'stderr_hex'}
            or worker['case'] != case or worker['argv'] != list(command_argv(config, case))
            or (case == 'no-client' and worker != {'case': case, 'argv': [], 'returncode': None, 'stdout_hex': '', 'stderr_hex': ''})
            or (case != 'no-client' and type(worker['returncode']) is not int)):
        raise ValueError('execution qualification worker report disagrees')
    for key in ('stdout_hex', 'stderr_hex'):
        if not isinstance(worker[key], str) or bytes.fromhex(worker[key]).hex() != worker[key]:
            raise ValueError('execution qualification worker output encoding disagrees')
    journal = [json.loads(line)['request'] for line in store._read(store._root(run_id) / 'phase-journal.jsonl', journal=True).splitlines()]
    expected = [('prepare', 'begin-tool', {'action': 'await-release'}), ('prepare', 'end-tool', {'released': True}),
        ('execute', 'begin-tool', case_contract(case)), ('execute', 'end-tool', worker), ('terminal-success', 'terminal', worker)]
    if len(journal) != len(expected) or any((r['stage'], r['kind'], r['payload_sha256']) != (stage, kind, base._sha(_canonical(payload)))
            for r, (stage, kind, payload) in zip(journal, expected)):
        raise ValueError('execution qualification journal disagrees')
    return {'case': case, 'registered_attempt_count': inventory['registered_attempt_count'],
        'unaccounted_execution_count': audit['unaccounted_execution_count'], 'unresolved_execution_count': audit['unresolved_execution_count'],
        'native_capture_clean': True, 'worker_reported_returncode': worker['returncode'],
        'scheduler_coverage': coverage['scheduler_coverage'],
        'scheduler_outcome': 'unknown', 'audit_manifest_sha256': pins['audit'], 'verification': 'pass'}


def qualification_report(config: dict, cells: list[dict]) -> dict:
    return {'schema_version': SCHEMA, 'qualification_id': config['qualification_id'],
        'status': 'outside-gateway-client-executions-detected', 'cells': cells, 'isolated_receiver': True,
        'all_scheduler_access_covered': False, 'scheduler_cross_source_qualified': False,
        'slurm_submissions': 0, 'scientific_measurement': False, 'full_workflow_qualified': False, 'verification': 'pass'}


def _replay(config: dict, store: ControllerCaptureStore, root: Path) -> dict:
    if (root != base._OUTPUT / config['qualification_id'] or store.root != base._capture_root(config)
            or store._read(root / 'configuration.json') != _canonical(base_configuration(config))
            or store._read(root / 'execution-configuration.json') != _canonical(config)
            or {p.name for p in (root / 'cells').iterdir()} != set(CASES)
            or {p.name for p in (root / 'inventories').iterdir()} != {config['qualification_id'] + '-' + c for c in CASES}
            or {p.name for p in store.root.iterdir()} != {config['qualification_id'] + '-' + c for c in CASES}
            or {p.name for p in base._launch_root(config).iterdir()} != {config['qualification_id'] + '-' + c + '.json' for c in CASES}):
        raise ValueError('execution qualification campaign inventory disagrees')
    base._check_sources(base_configuration(config), root / 'input-binaries')
    _query_bytes(config)
    return qualification_report(config, [_verify_cell(config, store, root, case) for case in CASES])


def run_qualification(config: dict) -> dict:
    config = validate_configuration(config)
    command_bytes = _query_bytes(config)
    store, root, work, cgroups = base._prepare_boundary(base_configuration(config), CASES)
    store._write(root / 'execution-configuration.json', _canonical(config))
    inventories = root / 'inventories'
    inventories.mkdir(mode=0o700)
    receiver, active = None, None
    try:
        receiver = base._start_receiver(base_configuration(config), root, inventory_root=inventories)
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
            cgroup.mkdir(mode=0o755)
            active = cgroup, cgroup.stat().st_ino
            base._public_write(store, public / 'worker.json', _canonical(_worker_document(config, case)))
            base._public_write(store, public / 'normalizer.py', normalizer)
            if case == 'renamed-query':
                _install_copy(store, public / 'client-copy', command_bytes)
            contract = case_contract(case)
            store._write(directory / 'contract.json', _canonical(contract))
            now = datetime.now(timezone.utc)
            run_id = config['qualification_id'] + '-' + case
            plan = ProductionNativeRunPlan(run_id=run_id, task_id=contract['task_id'], task_contract_sha256=base._sha(_canonical(contract)),
                cluster_name=config['cluster_name'], execution_uid=config['execution_uid'], created_at_utc=now,
                expires_at_utc=now + timedelta(minutes=15), attempts=(ProductionNativeRunAttempt(1, 1, 1, 1, 128, 60),))
            store.registry.register(plan)
            store._write(directory / 'run-plan.json', encode_production_native_run_plan(plan))
            launch_path = base._launch_root(config) / (run_id + '.json')
            launch = _canonical(_launch(config, case))
            store._write(launch_path, launch)
            inv = inventories / run_id
            initialize_inventory(store=store, launch_plan=launch_path, launch_plan_sha256=base._sha(launch),
                inventory_root=inv, normalizer_path=public / 'normalizer.py')
            base._client(config, 'src.ambit.controller_launch_cli', ['start', run_id, '--socket', str(base._socket(config))])
            base._wait(config, run_id, lambda _: _enrollment_ready(store, inv, run_id), timeout=60)
            base._public_write(store, public / 'release', b'release\n')
            receipt = base._wait(config, run_id, lambda value: value['disposition'] == 'completed', timeout=120)['result']
            closed = seal_inventory(store=store, root=inv, process_capture=directory / 'launch/process-capture',
                process_manifest_sha256=receipt['launch_result']['process_capture']['manifest_sha256'])
            projection = materialize_controller_process_projection(store=store, process_capture=directory / 'launch/process-capture',
                process_capture_manifest_sha256=receipt['launch_result']['process_capture']['manifest_sha256'],
                destination=directory / 'projection', runtime_sha256=config['runtime_sha256'])
            audit = materialize_execution_audit(store=store, projection=directory / 'projection',
                projection_manifest_sha256=projection['manifest_sha256'], projection_runtime_sha256=config['runtime_sha256'],
                executable_capture=directory / 'launch/executable-capture',
                executable_manifest_sha256=receipt['launch_result']['executable_capture']['manifest_sha256'],
                inventory=inv, inventory_manifest_sha256=closed['manifest_sha256'], scheduler_sources=(),
                selected_digests=(config['scheduler_command_sha256'],), runtime_sha256=config['runtime_sha256'], destination=directory / 'audit')
            store._write(directory / 'source.json', _canonical({'launch': receipt['manifest_sha256'],
                'inventory': closed['manifest_sha256'], 'projection': projection['manifest_sha256'], 'audit': audit['manifest_sha256']}))
            _verify_cell(config, store, root, case)
            active = None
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
        except (OSError, ValueError, RuntimeError) as error:
            failure['cleanup_failure'] = str(error)
        if receiver is not None:
            try:
                base._stop_receiver(receiver)
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
                failure['receiver_cleanup_failure'] = str(error)
        store._write(root / 'failure.json', _canonical(failure))
        raise


def verify_qualification(config: dict, expected: str) -> dict:
    config = validate_configuration(config)
    _digest(expected)
    root = base._OUTPUT / config['qualification_id']
    store = ControllerCaptureStore(root=base._capture_root(config),
        registry=ProductionNativeRunRegistry(root=base._REGISTRY, read_only=True), runtime_sha256=config['producer_runtime_sha256'])
    marker = store._read(root / 'SHA256SUMS')
    if base._sha(marker) != expected or marker != _manifest(root, store.trusted_uid):
        raise ValueError('execution qualification manifest disagrees')
    if {p.name for p in root.iterdir()} != {'configuration.json', 'execution-configuration.json', 'input-binaries', 'cells',
            'inventories', 'capture', 'launch-plans', 'receiver.stdout', 'receiver.stderr', 'qualification.json', 'SHA256SUMS'}:
        raise ValueError('execution qualification package members disagree')
    report = _replay(config, store, root)
    if store._read(root / 'qualification.json') != _canonical(report) or marker != _manifest(root, store.trusted_uid):
        raise ValueError('execution qualification semantic replay disagrees')
    return {**report, 'manifest_sha256': expected, 'package': str(root)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('run', 'verify', 'worker'))
    parser.add_argument('--configuration', type=Path, required=True)
    parser.add_argument('--configuration-sha256', required=True)
    parser.add_argument('--manifest-sha256')
    args = parser.parse_args(argv)
    try:
        worker = args.action == 'worker'
        raw = base.trusted_file(args.configuration, mode=0o444 if worker else 0o400)
        config = json.loads(raw)
        if base._sha(raw) != args.configuration_sha256 or _canonical(config) != raw:
            raise ValueError('execution qualification configuration digest disagrees')
        require_pinned_runtime(Path(config['runtime']), config['runtime_sha256'])
        if worker:
            return _worker(config)
        if sys.platform != 'linux' or os.geteuid() != 0:
            raise ValueError('execution qualification administration requires Linux root')
        result = run_qualification(config) if args.action == 'run' else verify_qualification(config, args.manifest_sha256)
        require_pinned_runtime(Path(config['runtime']), config['runtime_sha256'])
    except (OSError, ValueError, TypeError, RuntimeError, KeyError, subprocess.SubprocessError) as exc:
        print(f'ambit-controller-scheduler-execution-qualification: {type(exc).__name__}: {exc}', file=sys.stderr)
        return 65
    print(_canonical(result).decode(), end='')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
