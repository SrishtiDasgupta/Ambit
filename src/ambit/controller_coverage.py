"""Independent controller capture coverage replay; missing applicability blocks admission."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .controller_capture import ControllerCaptureStore, _canonical
from .controller_capture_launcher_linux import decode_controller_launch_plan
from .controller_process_capture import verify_controller_process_capture, _launch_source, _manifest
from .controller_filesystem_capture import verify_controller_filesystem_capture
from .controller_executable_capture import verify_controller_executable_capture
from .controller_network_capture import verify_controller_network_capture
from .controller_credential_lifecycle import verify_controller_credential_lifecycle
from .controller_process_projection import _digest
from .production_native_run_evidence import _file
from .controller_scheduler_rpc import verify_scheduler_rpc
from .process_channel_capture_run import _read as read_stream
from .controller_scheduler_coverage import SchedulerCoverageSource, SchedulerInventorySource, replay_scheduler_coverage
from .scheduler_evidence_coverage import NativeSchedulerEvidence, assess_scheduler_evidence

SCHEMA = 'ambit.controller-coverage/v0.5'
_ROLES = ('process', 'filesystem', 'executable', 'network', 'credential')
_SCOPES = {'process': 'declared-controller-cgroup-process-lifecycle',
           'filesystem': 'declared-native-filesystem-operation-set',
           'executable': 'paired-handle-and-successful-exec-identities',
           'network': 'declared-controller-subtree-dns-and-socket-operations',
           'credential': 'enrolled-process-at-authenticated-request-boundaries'}
_MEMBERS = ('launch-result.json', 'stderr.raw', 'stdout.raw', 'task-exit.json',
            'process-capture/SHA256SUMS', 'filesystem-capture/SHA256SUMS',
            'executable-capture/SHA256SUMS', 'network-capture/SHA256SUMS',
            'credential-capture/SHA256SUMS')


def assess_controller_coverage(receipts: dict[str, dict[str, object]], *, journal_count: int) -> dict[str, object]:
    """Pure decision logic; callers must replay sources before using these receipts."""
    if set(receipts) != set(_ROLES) or type(journal_count) is not int or journal_count < 1:
        raise ValueError('controller coverage component inventory or journal count disagrees')
    credential = receipts['credential']
    if credential['continuous_coverage'] is not False or credential['descendant_coverage'] is not False:
        raise ValueError('controller coverage credential scope is unsupported')
    clean = {role: receipts[role].get(role + '_channel_clean') is True for role in _ROLES[:-1]}
    unresolved = receipts['executable'].get('unresolved_executable_count')
    clean['executable'] &= type(unresolved) is int and unresolved == 0
    scopes = dict(_SCOPES)
    if receipts['executable'].get('schema_version') == 'ambit.controller-executable-capture/v0.2':
        # This older gate requires content identities. An empty passive stream
        # cannot establish them, and its scope must not be labelled as paired.
        clean['executable'] = False
        scopes['executable'] = 'passive-successful-exec-occurrences-and-recorded-arguments'
    boundaries = credential.get('request_boundary_count')
    annotations = credential.get('annotation_count')
    clean['credential'] = (type(boundaries) is int and boundaries == journal_count
                           and type(annotations) is int and annotations >= 0)
    incomplete = [role for role in _ROLES if not clean[role]]
    # Worker-only Slurm/Apptainer/GRES evidence cannot attest to the controller.
    # No operation count, host name or frozen intention proves non-applicability.
    unresolved_applicability = ['scheduler', 'apptainer', 'device-accelerator']
    return {'schema_version': SCHEMA, 'represented_capture_qualified': not incomplete,
            'components': [{'component': role, 'status': 'replayed-clean' if clean[role] else 'incomplete',
                            'scope': scopes[role]} for role in _ROLES],
            'incomplete_components': incomplete, 'unresolved_applicability': unresolved_applicability,
            'credential_scope': 'enrolled-process-at-authenticated-request-boundaries',
            'controller_coverage_admitted': False, 'full_workflow_qualified': False,
            'workflow_state': 'proposals-only', 'task_result': 'separate-from-coverage',
            'verification': 'pass'}


def attach_scheduler_assessment(
    assessment: dict[str, object], *, receipts: dict[str, dict[str, object]],
    gateway: dict[str, object] | None = None,
    native_rpc: dict[str, object] | None = None,
) -> dict[str, object]:
    """Combine already replayed, scope-joined facts; not an admission entry point.

    The launch verifier below supplies these native receipts even when no
    gateway was used. Capture counts describe execution/transport, never inferred
    scheduler requests. The optional gateway adapter retains its own limitations.
    """
    executable, network = receipts['executable'], receipts['network']
    scheduler = assess_scheduler_evidence(native_sources=(
        NativeSchedulerEvidence('native-executable-capture', executable['manifest_sha256'],
            executable['successful_exec_observation_count'], executable['executable_channel_clean'],
            executable['unresolved_executable_count']),
        NativeSchedulerEvidence('native-network-capture', network['manifest_sha256'],
            network['channel']['event_count'], network['network_channel_clean'], None),
    ), gateway=gateway, native_rpc=native_rpc)
    unresolved = list(assessment['unresolved_applicability'])
    if scheduler['applicability'] == 'observed-applicable':
        unresolved.remove('scheduler')
    blockers = sorted(set(assessment['incomplete_components'] + unresolved
                          + scheduler['admission_blockers']))
    return {**assessment, 'scheduler_coverage': scheduler,
            'unresolved_applicability': unresolved, 'admission_blockers': blockers,
            # Applicability alone cannot establish interval-wide coverage.
            'controller_coverage_admitted': False, 'full_workflow_qualified': False}


def inspect_controller_coverage(*, store: ControllerCaptureStore, launch_output: Path,
                                launch_manifest_sha256: str,
                                scheduler_sources: tuple[SchedulerCoverageSource, ...] = (),
                                inventory_source: SchedulerInventorySource | None = None,
                                rpc_source: SchedulerCoverageSource | None = None) -> dict[str, object]:
    """Replay all represented native sources and their exact launch/enrollment joins."""
    _digest(launch_manifest_sha256)
    store._directory(launch_output)
    report_payload = store._read(launch_output / 'launch-result.json')
    report = json.loads(report_payload)
    runtime_context_present = report.get('schema_version') == 'ambit.controller-launch-result/v0.7'
    if not runtime_context_present and report.get('schema_version') != 'ambit.controller-launch-result/v0.6':
        raise ValueError('controller coverage requires a v0.6 or v0.7 launch result')
    if _canonical(report) != report_payload:
        raise ValueError('controller coverage launch result is not canonical')
    expected_names = {'SHA256SUMS', 'launch-result.json', 'stdout.raw', 'stderr.raw', 'task-exit.json'} | {
        role + '-capture' for role in _ROLES}
    if runtime_context_present:
        expected_names.add('runtime-context')
    if {p.name for p in launch_output.iterdir()} != expected_names:
        raise ValueError('controller coverage launch inventory disagrees')
    marker = store._read(launch_output / 'SHA256SUMS')
    members = (*_MEMBERS, *(('runtime-context/SHA256SUMS',) if runtime_context_present else ()))
    def source_manifest() -> bytes:
        return b''.join(f'{_file(launch_output / name)}  {name}\n'.encode('ascii') for name in members)
    if hashlib.sha256(marker).hexdigest() != launch_manifest_sha256 or marker != source_manifest():
        raise ValueError('controller coverage launch manifest disagrees')
    launch, launch_sha = _launch_source(store, launch_output / 'process-capture')
    if (launch['schema_version'] != 'ambit.controller-launch-plan/v0.6'
            or decode_controller_launch_plan(_canonical(launch)) != launch
            or Path(launch['output_directory']) != launch_output):
        raise ValueError('controller coverage requires the exact v0.6 launch scope')
    run_id = launch['run_id']
    plan = store.registry.load(run_id)
    state, records = store._load(run_id)
    if state.enrollment['launch_plan_sha256'] != launch_sha:
        raise ValueError('controller coverage enrollment launch binding disagrees')
    actor = state.subject
    receipts = {}
    for role, verifier in (('process', verify_controller_process_capture),
                           ('filesystem', verify_controller_filesystem_capture),
                           ('executable', verify_controller_executable_capture),
                           ('network', verify_controller_network_capture)):
        receipts[role] = verifier(store=store, directory=launch_output / (role + '-capture'),
            expected_manifest_sha256=report[role + '_capture']['manifest_sha256'])
    receipts['credential'] = verify_controller_credential_lifecycle(store=store,
        launch_plan=launch_output / 'credential-capture/launch-plan.json', launch_plan_sha256=launch_sha,
        expected_manifest_sha256=report['credential_capture']['manifest_sha256'])
    process = receipts['process']
    for role in ('process', 'filesystem', 'executable'):
        item = receipts[role]
        if (item['run_id'] != run_id or item['task_id'] != plan.task_id
                or item['source_host'] != actor.source_host or item['clock_domain_id'] != 'linux-boottime:' + actor.boot_id):
            raise ValueError('controller coverage task, host or clock disagrees')
    if (process['controller_process_identity'] != actor.process_identity
            or receipts['network']['run_id'] != run_id or receipts['network']['launch_plan_sha256'] != launch_sha
            or receipts['executable']['process_capture_manifest_sha256'] != receipts['process']['manifest_sha256']
            or receipts['credential']['run_id'] != run_id):
        raise ValueError('controller coverage cross-component identity disagrees')
    task_exit_payload = store._read(launch_output / 'task-exit.json')
    task_exit = json.loads(task_exit_payload)
    expected_exit = {'schema_version': 'ambit.controller-observed-task-exit/v0.1',
        'run_id': run_id, 'source_host': actor.source_host, 'boot_id': actor.boot_id,
        'clock_domain_id': 'linux-boottime:' + actor.boot_id, 'controller_process_identity': actor.process_identity,
        'pid': actor.pid, 'target_cgroup_id': actor.cgroup_id, 'process_returncode': task_exit.get('process_returncode'),
        'controller_finished_boottime_ns': process['controller_finished_boottime_ns']}
    if type(expected_exit['process_returncode']) is not int or task_exit_payload != _canonical(expected_exit):
        raise ValueError('controller coverage observed task exit disagrees')
    capture = store.verify(run_id)
    runtime_context = None
    if runtime_context_present:
        from .controller_runtime_context import verify_launch_runtime_context
        runtime_context = verify_launch_runtime_context(store=store, launch_output=launch_output,
            launch_result=report, controller_finished_boottime_ns=process['controller_finished_boottime_ns'])
    expected = {'schema_version': report['schema_version'], 'run_id': run_id,
        'pid': actor.pid, 'process_returncode': task_exit['process_returncode'], 'launch_plan_sha256': launch_sha,
        'controller_capture': capture, **{role + '_capture': receipts[role] for role in _ROLES},
        'event_channels_clean': all(receipts[role][role + '_channel_clean'] is True for role in _ROLES[:-1]),
        'capture_scope': 'enrollment-proposals-controller-event-channels-and-request-boundary-credential-snapshots',
        'full_workflow_qualified': False}
    if runtime_context_present:
        expected['runtime_context'] = runtime_context
    if report_payload != _canonical(expected) or marker != source_manifest():
        raise ValueError('controller coverage launch receipts changed or disagree with replay')
    assessment = assess_controller_coverage(receipts, journal_count=len(records))
    if not isinstance(scheduler_sources, tuple):
        raise ValueError('scheduler coverage source inventory is invalid')
    gateway = None
    if scheduler_sources or inventory_source is not None:
        gateway = replay_scheduler_coverage(store=store, sources=scheduler_sources, run_id=run_id, task_id=plan.task_id,
            process_capture_manifest_sha256=receipts['process']['manifest_sha256'],
            controller_process_identity=actor.process_identity, source_host=actor.source_host,
            clock_domain_id='linux-boottime:' + actor.boot_id, inventory_source=inventory_source)
    native_rpc = None
    if rpc_source is not None:
        native_rpc = verify_scheduler_rpc(store=store, directory=rpc_source.directory,
            expected_manifest_sha256=rpc_source.manifest_sha256, runtime_sha256=rpc_source.runtime_sha256)
        if (native_rpc['run_id'] != run_id or native_rpc['task_id'] != plan.task_id
                or native_rpc['controller_process_identity'] != actor.process_identity
                or native_rpc['source_host'] != actor.source_host
                or native_rpc['clock_domain_id'] != 'linux-boottime:' + actor.boot_id
                or native_rpc['process_capture_manifest_sha256'] != receipts['process']['manifest_sha256']):
            raise ValueError('scheduler RPC workflow or process source disagrees')
        rows = read_stream(rpc_source.directory / 'operations.jsonl', 'scheduler RPC operations', allow_empty=True)
        native_rpc = {**native_rpc, 'operations': [json.loads(line) for line in rows.splitlines()]}
        if hashlib.sha256(_manifest(rpc_source.directory, store.trusted_uid)).hexdigest() != rpc_source.manifest_sha256:
            raise ValueError('scheduler RPC source changed during coverage')
    assessment = attach_scheduler_assessment(assessment, receipts=receipts, gateway=gateway, native_rpc=native_rpc)
    manifests = {role: receipts[role]['manifest_sha256'] for role in _ROLES}
    if runtime_context_present:
        assessment = {**assessment, 'schema_version': 'ambit.controller-coverage/v0.6',
                      'runtime_context': runtime_context}
        manifests['runtime-context'] = runtime_context['manifest_sha256']
    return {**assessment,
            'run_id': run_id, 'task_id': plan.task_id, 'controller_process_identity': actor.process_identity,
            'source_host': actor.source_host, 'clock_domain_id': 'linux-boottime:' + actor.boot_id,
            'launch_manifest_sha256': launch_manifest_sha256, 'launch_plan_sha256': launch_sha,
            'capture_runtime_sha256': store.runtime_sha256, 'process_returncode': task_exit['process_returncode'],
            'source_manifests': manifests}


def require_controller_coverage(*, store: ControllerCaptureStore, launch_output: Path,
                                launch_manifest_sha256: str,
                                scheduler_sources: tuple[SchedulerCoverageSource, ...] = (),
                                inventory_source: SchedulerInventorySource | None = None,
                                rpc_source: SchedulerCoverageSource | None = None) -> dict[str, object]:
    """Admission consumes replayed sources, never a caller-authored pass document."""
    report = inspect_controller_coverage(store=store, launch_output=launch_output,
                                         launch_manifest_sha256=launch_manifest_sha256, scheduler_sources=scheduler_sources,
                                         inventory_source=inventory_source, rpc_source=rpc_source)
    if report['controller_coverage_admitted'] is not True:
        raise ValueError('controller coverage admission blocked: ' + ', '.join(
            report.get('admission_blockers', report['incomplete_components'] + report['unresolved_applicability'])))
    return report


def _derive(*, store: ControllerCaptureStore, launch_output: Path, launch_manifest_sha256: str,
            runtime_sha256: str, scheduler_sources: tuple[SchedulerCoverageSource, ...] = (),
            inventory_source: SchedulerInventorySource | None = None,
                                rpc_source: SchedulerCoverageSource | None = None) -> tuple[dict[str, bytes], dict[str, object]]:
    _digest(runtime_sha256)
    report = inspect_controller_coverage(store=store, launch_output=launch_output,
                                         launch_manifest_sha256=launch_manifest_sha256, scheduler_sources=scheduler_sources,
                                         inventory_source=inventory_source, rpc_source=rpc_source)
    binding = {'schema_version': 'ambit.controller-coverage-source/v0.5', 'launch_output': str(launch_output),
               'launch_manifest_sha256': launch_manifest_sha256, 'capture_runtime_sha256': store.runtime_sha256,
               'runtime_sha256': runtime_sha256,
               'scheduler_sources': [item.document() for item in sorted(scheduler_sources, key=lambda item: str(item.directory))],
               'inventory_source': None if inventory_source is None else inventory_source.document(),
               'rpc_source': None if rpc_source is None else rpc_source.document()}
    return {'source-binding.json': _canonical(binding), 'coverage.json': _canonical(report)}, report


def materialize_controller_coverage(*, store: ControllerCaptureStore, launch_output: Path,
                                   launch_manifest_sha256: str, destination: Path,
                                   runtime_sha256: str,
                                   scheduler_sources: tuple[SchedulerCoverageSource, ...] = (),
                                   inventory_source: SchedulerInventorySource | None = None,
                                rpc_source: SchedulerCoverageSource | None = None) -> dict[str, object]:
    """Publish replayable diagnostics; publication does not mean graph admission."""
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    store._directory(destination.parent)
    payloads, report = _derive(store=store, launch_output=launch_output,
        launch_manifest_sha256=launch_manifest_sha256, runtime_sha256=runtime_sha256, scheduler_sources=scheduler_sources,
        inventory_source=inventory_source, rpc_source=rpc_source)
    destination.mkdir(mode=0o700)
    for name, payload in sorted(payloads.items()):
        store._write(destination / name, payload)
    marker = _manifest(destination, store.trusted_uid)
    store._write(destination / 'SHA256SUMS', marker)
    store._sync_directories(destination, destination.parent)
    return {**report, 'manifest_sha256': hashlib.sha256(marker).hexdigest()}


def verify_controller_coverage(*, store: ControllerCaptureStore, directory: Path,
                              expected_manifest_sha256: str, runtime_sha256: str) -> dict[str, object]:
    _digest(expected_manifest_sha256)
    store._directory(directory)
    if {p.name for p in directory.iterdir()} != {'source-binding.json', 'coverage.json', 'SHA256SUMS'}:
        raise ValueError('controller coverage package inventory disagrees')
    marker = store._read(directory / 'SHA256SUMS')
    if hashlib.sha256(marker).hexdigest() != expected_manifest_sha256 or marker != _manifest(directory, store.trusted_uid):
        raise ValueError('controller coverage package manifest disagrees')
    binding = json.loads(store._read(directory / 'source-binding.json'))
    if (not isinstance(binding, dict) or binding.get('schema_version') != 'ambit.controller-coverage-source/v0.5'
            or not isinstance(binding.get('scheduler_sources'), list)
            or any(not isinstance(item, dict) or set(item) != {'directory', 'manifest_sha256', 'runtime_sha256'}
                   for item in binding['scheduler_sources'])):
        raise ValueError('controller coverage source schema disagrees')
    rpc = binding.get('rpc_source')
    if rpc is not None and (not isinstance(rpc, dict) or set(rpc) != {'directory', 'manifest_sha256', 'runtime_sha256'}):
        raise ValueError('controller coverage RPC source disagrees')
    inventory = binding.get('inventory_source')
    if inventory is not None and (not isinstance(inventory, dict) or set(inventory) != {'directory', 'manifest_sha256'}):
        raise ValueError('controller coverage inventory source disagrees')
    if binding['capture_runtime_sha256'] != store.runtime_sha256 or binding['runtime_sha256'] != runtime_sha256:
        raise ValueError('controller coverage producer or replay runtime disagrees')
    payloads, report = _derive(store=store, launch_output=Path(binding['launch_output']),
        launch_manifest_sha256=binding['launch_manifest_sha256'], runtime_sha256=runtime_sha256,
        scheduler_sources=tuple(SchedulerCoverageSource(Path(item['directory']), item['manifest_sha256'], item['runtime_sha256'])
                                for item in binding['scheduler_sources']),
        inventory_source=None if inventory is None else SchedulerInventorySource(Path(inventory['directory']), inventory['manifest_sha256']),
        rpc_source=None if rpc is None else SchedulerCoverageSource(Path(rpc['directory']), rpc['manifest_sha256'], rpc['runtime_sha256']))
    if (any(read_stream(directory / name, 'controller coverage replay') != payload for name, payload in payloads.items())
            or marker != _manifest(directory, store.trusted_uid)):
        raise ValueError('controller coverage semantic replay disagrees')
    return {**report, 'manifest_sha256': expected_manifest_sha256}
