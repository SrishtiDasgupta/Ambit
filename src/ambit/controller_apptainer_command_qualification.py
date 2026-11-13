"""Real-runtime command calibration using the existing trusted capture path.

This qualifies native argv interpretation, not image access, container membership,
device use, or successful container creation. Worker outcomes remain reports.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import controller_capture_qualification as base
from .apptainer_command_observation import byte_document, observe_apptainer_command
from .captured_controller import CapturedController
from .controller_capture import ControllerCaptureStore, _canonical
from .controller_capture_fault_qualification import _worker_wait
from .controller_capture_launcher_linux import _controller_scope_populated, _terminate_controller_scope
from .controller_capture_transport import ControllerCaptureClient
from .controller_coverage import inspect_controller_coverage
from .controller_process_capture import _manifest
from .controller_process_projection import _digest
from .controller_runtime_execution import INPUT, materialize_runtime_executions, verify_runtime_executions
from .production_native_run_evidence_cli import require_pinned_runtime
from .production_native_run_registry import (
    ProductionNativeRunAttempt, ProductionNativeRunPlan, ProductionNativeRunRegistry,
    encode_production_native_run_plan,
)
from .schemas.state_change_records import WorkflowStageV02

CASES = ('version', 'exec-image', 'missing-image')
SCHEMA = 'ambit.controller-apptainer-command-qualification/v0.1'
CONFIG = 'ambit.controller-apptainer-command-qualification-configuration/v0.1'
MODULE = 'src.ambit.controller_apptainer_command_qualification'
EXTRA = {'apptainer', 'apptainer_sha256', 'image', 'image_sha256'}


def base_configuration(config: dict) -> dict:
    return {**{k: v for k, v in config.items() if k not in EXTRA}, 'schema_version': base._CONFIG}


def validate_configuration(config: dict) -> dict:
    if not isinstance(config, dict) or set(config) != base._INPUT_FIELDS | EXTRA or config['schema_version'] != CONFIG:
        raise ValueError('Apptainer qualification configuration fields disagree')
    base._validate_configuration(base_configuration(config))
    for key in ('apptainer', 'image'):
        value = config[key]
        if (not isinstance(value, str) or not Path(value).is_absolute() or str(Path(value)) != value
                or '..' in Path(value).parts or '\0' in value):
            raise ValueError('Apptainer qualification input path is invalid')
        _digest(config[key + '_sha256'])
    return config


def input_identity(path: Path, expected_sha256: str) -> dict:
    """Hash a stable open input; this is fixture provenance, never observed use."""
    _digest(expected_sha256)
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError('Apptainer qualification input is not regular')
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode):
            raise ValueError('Apptainer qualification input is not regular')
        digest = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
        after = os.fstat(stream.fileno())
        current = path.lstat()
    def identity(value: os.stat_result) -> tuple:
        return value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns, value.st_ctime_ns, value.st_mode, value.st_uid, value.st_gid
    if (identity(before) != identity(after) or identity(after) != identity(current)
            or digest.hexdigest() != expected_sha256):
        raise ValueError('Apptainer qualification input changed or digest disagrees')
    return dict(path=str(path), sha256=expected_sha256, device=after.st_dev, inode=after.st_ino,
                size=after.st_size, mtime_ns=after.st_mtime_ns, ctime_ns=after.st_ctime_ns,
                mode=stat.S_IMODE(after.st_mode), uid=after.st_uid, gid=after.st_gid)


def command_argv(config: dict, case: str) -> tuple[str, ...]:
    if case not in CASES:
        raise ValueError('Apptainer qualification case is unsupported')
    if case == 'version':
        return config['apptainer'], '--version'
    image = config['image'] if case == 'exec-image' else str(base._WORK / config['qualification_id'] / case / 'missing.sif')
    return config['apptainer'], 'exec', image, '/bin/true'


def case_contract(config: dict, case: str) -> dict:
    return dict(schema_version='ambit.controller-apptainer-command-contract/v0.1', case=case,
        task_id='task:apptainer-command:' + case, argv=list(command_argv(config, case)),
        apptainer_sha256=config['apptainer_sha256'], fixture_image_sha256=config['image_sha256'],
        worker_outcome='nonzero' if case == 'missing-image' else 'zero',
        image_use_established=False, scientific_measurement=False)


def assess_cell(config: dict, case: str, report: dict, rows: list[dict], worker: dict) -> dict:
    """Check a replayed native package against the frozen engineering control."""
    argv = command_argv(config, case)
    vector = tuple(os.fsencode(arg) for arg in argv)
    block = b'\0'.join(vector) + b'\0'
    if (set(worker) != {'case', 'argv', 'returncode', 'stdout_hex', 'stderr_hex'}
            or worker['case'] != case or worker['argv'] != list(argv)
            or type(worker['returncode']) is not int
            or (worker['returncode'] <= 0 if case == 'missing-image' else worker['returncode'] != 0)):
        raise ValueError('Apptainer qualification worker result disagrees')
    for key in ('stdout_hex', 'stderr_hex'):
        if not isinstance(worker[key], str) or bytes.fromhex(worker[key]).hex() != worker[key]:
            raise ValueError('Apptainer qualification output encoding disagrees')
    if case == 'version' and not bytes.fromhex(worker['stdout_hex']).startswith(b'apptainer version '):
        raise ValueError('Apptainer qualification version control disagrees')
    if (report['selected_digests'] != [config['apptainer_sha256']]
            or report['apptainer_digests'] != [config['apptainer_sha256']]
            or report['native_execution_count'] != len(rows)
            or report['container_invocation_count'] is not None
            or report['full_workflow_qualified'] is not False or report['scientific_measurement'] is not False):
        raise ValueError('Apptainer qualification audit selection or scope disagrees')
    matches = [row for row in rows if row['executable_sha256'] == config['apptainer_sha256']
               and row['workflow_attribution'] == 'confirmed' and row['argument_status'] == 'complete'
               and row['argument_block'] == byte_document(block)]
    if len(matches) != 1:
        raise ValueError('Apptainer qualification requires one exact native command')
    row = matches[0]
    if (row['argument_bytes_total'] != len(block) or row['successful_exec_observed'] is not True
            or row['container_launch_outcome'] != 'unknown'
            or row['runtime_command'] != observe_apptainer_command(vector)):
        raise ValueError('Apptainer qualification native command semantics disagree')
    return dict(case=case, matched_command_count=1, source_sequence=row['source_sequence'],
        native_execution_count=len(rows), command_disposition=row['runtime_command']['disposition'],
        worker_reported_returncode=worker['returncode'], worker_reported_stdout_hex=worker['stdout_hex'],
        container_launch_outcome='unknown', image_identity_established=False, verification='pass')


def _worker_document(config: dict, case: str) -> dict:
    return dict(schema_version='ambit.controller-apptainer-command-worker/v0.1', case=case,
        run_id=config['qualification_id'] + '-' + case, socket=str(base._socket(config)),
        runtime=config['runtime'], runtime_sha256=config['runtime_sha256'],
        execution_uid=config['execution_uid'], execution_gid=config['execution_gid'],
        public=str(base._WORK / config['qualification_id'] / case),
        contract=case_contract(config, case))


def _launch(config: dict, case: str) -> dict:
    launch = base._launch_document(base_configuration(config), case, {})
    worker = _worker_document(config, case)
    launch['argv'] = [str(base._PYTHON), '-I', '-S', '-c', base._BOOTSTRAP, config['runtime'], MODULE,
        'worker', '--configuration', str(Path(worker['public']) / 'worker.json'),
        '--configuration-sha256', base._sha(_canonical(worker))]
    return launch


def _worker(config: dict) -> int:
    if (config['schema_version'] != 'ambit.controller-apptainer-command-worker/v0.1'
            or config['case'] not in CASES or os.geteuid() != config['execution_uid']
            or os.getegid() != config['execution_gid'] or os.environ.get('AMBIT_RUN_ID') != config['run_id']
            or os.environ.get('AMBIT_CONTROLLER_CAPTURE_SOCKET') != config['socket']):
        raise ValueError('Apptainer qualification worker identity disagrees')
    controller = CapturedController(ControllerCaptureClient(run_id=config['run_id'], socket_path=Path(config['socket'])))
    public = Path(config['public'])
    def ready() -> None:
        (public / 'data/ready').touch(exist_ok=False)
        _worker_wait(public / 'release')
    controller.execute(stage=WorkflowStageV02.PREPARE, request=_canonical({'action': 'await-release'}),
                       action=ready, encode_result=lambda _: _canonical({'released': True}))
    def execute() -> dict:
        result = subprocess.run(config['contract']['argv'], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, timeout=45, check=False)
        return dict(case=config['case'], argv=config['contract']['argv'], returncode=result.returncode,
                    stdout_hex=result.stdout.hex(), stderr_hex=result.stderr.hex())
    result = controller.execute(stage=WorkflowStageV02.EXECUTE, request=_canonical(config['contract']),
                                action=execute, encode_result=_canonical)
    controller.finish(stage=WorkflowStageV02.TERMINAL_SUCCESS, declaration=_canonical(result))
    os.write(1, _canonical(result))
    return 0


def _source(config: dict, directory: Path, launch: dict) -> dict:
    return dict(schema_version=INPUT, producer_runtime_sha256=config['producer_runtime_sha256'],
        runtime_sha256=config['runtime_sha256'], process_capture=str(directory / 'launch/process-capture'),
        process_manifest_sha256=launch['process_capture']['manifest_sha256'],
        executable_capture=str(directory / 'launch/executable-capture'),
        executable_manifest_sha256=launch['executable_capture']['manifest_sha256'],
        selected_digests=[config['apptainer_sha256']], apptainer_digests=[config['apptainer_sha256']])


def _verify_cell(config: dict, store: ControllerCaptureStore, root: Path, case: str) -> dict:
    directory = root / 'cells' / case
    public = base._WORK / config['qualification_id'] / case
    run_id = config['qualification_id'] + '-' + case
    plan = store.registry.load(run_id)
    contract = case_contract(config, case)
    if ({p.name for p in directory.iterdir()} != {'contract.json', 'run-plan.json', 'source.json', 'launch', 'audit'}
            or store._read(directory / 'contract.json') != _canonical(contract)
            or store._read(directory / 'run-plan.json') != encode_production_native_run_plan(plan)
            or plan.task_id != contract['task_id'] or plan.task_contract_sha256 != base._sha(_canonical(contract))
            or plan.execution_uid != config['execution_uid'] or plan.cluster_name != config['cluster_name']
            or plan.attempts != (ProductionNativeRunAttempt(1, 1, 1, 1, 128, 60),)
            or store._read(base._launch_root(config) / (run_id + '.json')) != _canonical(_launch(config, case))
            or base.trusted_file(public / 'worker.json', mode=0o444) != _canonical(_worker_document(config, case))
            or base.trusted_file(public / 'release', mode=0o444) != b'release\n'):
        raise ValueError('Apptainer qualification frozen controls disagree')
    pins = json.loads(store._read(directory / 'source.json'))
    if set(pins) != {'launch', 'audit'}:
        raise ValueError('Apptainer qualification source set disagrees')
    coverage = inspect_controller_coverage(store=store, launch_output=directory / 'launch', launch_manifest_sha256=pins['launch'])
    if coverage['represented_capture_qualified'] is not True or coverage['process_returncode'] != 0:
        raise ValueError('Apptainer qualification native capture is incomplete')
    launch = json.loads(store._read(directory / 'launch/launch-result.json'))
    if store._read(directory / 'audit/source-binding.json') != _canonical(_source(config, directory, launch)):
        raise ValueError('Apptainer qualification audit source substitution')
    report = verify_runtime_executions(store=store, directory=directory / 'audit',
        expected_manifest_sha256=pins['audit'], runtime_sha256=config['runtime_sha256'])
    if report['run_id'] != run_id or report['task_id'] != plan.task_id:
        raise ValueError('Apptainer qualification audit task disagrees')
    rows = [json.loads(line) for line in store._read(directory / 'audit/executions.jsonl').splitlines()]
    raw = store._read(directory / 'launch/stdout.raw')
    worker = json.loads(raw)
    if raw != _canonical(worker) or store._read(directory / 'launch/stderr.raw'):
        raise ValueError('Apptainer qualification worker output disagrees')
    result = assess_cell(config, case, report, rows, worker)
    journal = [json.loads(line)['request'] for line in store._read(store._root(run_id) / 'phase-journal.jsonl', journal=True).splitlines()]
    expected = [('prepare', 'begin-tool', {'action': 'await-release'}), ('prepare', 'end-tool', {'released': True}),
                ('execute', 'begin-tool', contract), ('execute', 'end-tool', worker), ('terminal-success', 'terminal', worker)]
    if len(journal) != len(expected) or any((row['stage'], row['kind'], row['payload_sha256']) !=
            (stage, kind, base._sha(_canonical(payload))) for row, (stage, kind, payload) in zip(journal, expected)):
        raise ValueError('Apptainer qualification journal disagrees')
    return {**result, 'audit_manifest_sha256': pins['audit'], 'native_capture_clean': True}


def _replay(config: dict, store: ControllerCaptureStore, root: Path) -> dict:
    if (store._read(root / 'configuration.json') != _canonical(base_configuration(config))
            or store._read(root / 'apptainer-configuration.json') != _canonical(config)
            or {p.name for p in (root / 'cells').iterdir()} != set(CASES)
            or {p.name for p in store.root.iterdir()} != {config['qualification_id'] + '-' + c for c in CASES}
            or {p.name for p in base._launch_root(config).iterdir()} != {config['qualification_id'] + '-' + c + '.json' for c in CASES}):
        raise ValueError('Apptainer qualification campaign inventory disagrees')
    base._check_sources(base_configuration(config), root / 'input-binaries')
    fixture = json.loads(store._read(root / 'fixture-inputs.json'))
    if set(fixture) != {'apptainer', 'image'}:
        raise ValueError('Apptainer qualification fixture set disagrees')
    for key in fixture:
        if fixture[key] != input_identity(Path(config[key]), config[key + '_sha256']):
            raise ValueError('Apptainer qualification fixture changed')
    cells = [_verify_cell(config, store, root, case) for case in CASES]
    return dict(schema_version=SCHEMA, qualification_id=config['qualification_id'], cells=cells,
        status='native-apptainer-command-controls-passed', isolated_receiver=True, slurm_submissions=0,
        command_scope='version-exec-local-image-and-missing-image', image_identity_established=False,
        container_membership_established=False, device_applicability_established=False,
        scientific_measurement=False, full_workflow_qualified=False, verification='pass')


def run_qualification(config: dict) -> dict:
    validate_configuration(config)
    # Leave room for retained collector output; never stage the SIF on local root.
    capacity = os.statvfs(base._OUTPUT)
    if capacity.f_bavail * capacity.f_frsize < 1024 * 1024 * 1024:
        raise ValueError('Apptainer qualification requires 1 GiB free local evidence space')
    fixture = {key: input_identity(Path(config[key]), config[key + '_sha256']) for key in ('apptainer', 'image')}
    if fixture['apptainer']['uid'] != 0 or fixture['apptainer']['mode'] & 0o022:
        raise ValueError('Apptainer qualification executable is not administrator-owned')
    store, root, work, cgroups = base._prepare_boundary(base_configuration(config), CASES)
    store._write(root / 'apptainer-configuration.json', _canonical(config))
    store._write(root / 'fixture-inputs.json', _canonical(fixture))
    receiver, active = None, None
    try:
        receiver = base._start_receiver(base_configuration(config), root)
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
            contract = case_contract(config, case)
            store._write(directory / 'contract.json', _canonical(contract))
            now = datetime.now(timezone.utc)
            run_id = config['qualification_id'] + '-' + case
            plan = ProductionNativeRunPlan(run_id=run_id, task_id=contract['task_id'], task_contract_sha256=base._sha(_canonical(contract)),
                cluster_name=config['cluster_name'], execution_uid=config['execution_uid'], created_at_utc=now,
                expires_at_utc=now + timedelta(minutes=15), attempts=(ProductionNativeRunAttempt(1, 1, 1, 1, 128, 60),))
            store.registry.register(plan)
            store._write(directory / 'run-plan.json', encode_production_native_run_plan(plan))
            store._write(base._launch_root(config) / (run_id + '.json'), _canonical(_launch(config, case)))
            base._client(config, 'src.ambit.controller_launch_cli', ['start', run_id, '--socket', str(base._socket(config))])
            base._wait(config, run_id, lambda _: (data / 'ready').exists(), timeout=60)
            if len(store._read(store._root(run_id) / 'phase-journal.jsonl', journal=True).splitlines()) != 1:
                raise ValueError('Apptainer qualification worker was not held at first proposal')
            base._public_write(store, public / 'release', b'release\n')
            receipt = base._wait(config, run_id, lambda value: value['disposition'] == 'completed', timeout=120)['result']
            source = _source(config, directory, receipt['launch_result'])
            audit = materialize_runtime_executions(store=store,
                process_capture=Path(source['process_capture']), process_manifest_sha256=source['process_manifest_sha256'],
                executable_capture=Path(source['executable_capture']), executable_manifest_sha256=source['executable_manifest_sha256'],
                selected_digests=(config['apptainer_sha256'],), apptainer_digests=(config['apptainer_sha256'],),
                runtime_sha256=config['runtime_sha256'], destination=directory / 'audit')
            store._write(directory / 'source.json', _canonical({'launch': receipt['manifest_sha256'], 'audit': audit['manifest_sha256']}))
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
    validate_configuration(config)
    _digest(expected)
    root = base._OUTPUT / config['qualification_id']
    store = ControllerCaptureStore(root=base._capture_root(config),
        registry=ProductionNativeRunRegistry(root=base._REGISTRY, read_only=True), runtime_sha256=config['producer_runtime_sha256'])
    marker = store._read(root / 'SHA256SUMS')
    if base._sha(marker) != expected or marker != _manifest(root, store.trusted_uid):
        raise ValueError('Apptainer qualification manifest disagrees')
    if {p.name for p in root.iterdir()} != {'configuration.json', 'apptainer-configuration.json', 'fixture-inputs.json',
            'input-binaries', 'cells', 'capture', 'launch-plans', 'receiver.stdout', 'receiver.stderr', 'qualification.json', 'SHA256SUMS'}:
        raise ValueError('Apptainer qualification package inventory disagrees')
    report = _replay(config, store, root)
    if store._read(root / 'qualification.json') != _canonical(report) or marker != _manifest(root, store.trusted_uid):
        raise ValueError('Apptainer qualification semantic replay disagrees')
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
        if base._sha(raw) != args.configuration_sha256 or raw != _canonical(config):
            raise ValueError('Apptainer qualification configuration digest disagrees')
        require_pinned_runtime(Path(config['runtime']), config['runtime_sha256'])
        if worker:
            return _worker(config)
        if sys.platform != 'linux' or os.geteuid() != 0:
            raise ValueError('Apptainer qualification administration requires Linux root')
        result = run_qualification(config) if args.action == 'run' else verify_qualification(config, args.manifest_sha256)
        require_pinned_runtime(Path(config['runtime']), config['runtime_sha256'])
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f'ambit-controller-apptainer-command-qualification: {type(exc).__name__}: {exc}', file=sys.stderr)
        return 65
    print(_canonical(result).decode(), end='')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
