"""Compare native selected-client executions with independently bound registrations.

Successful exec is not scheduler-operation success. This detects unaccounted
executions of selected executable bytes; it cannot establish library/RPC coverage.
"""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from .controller_capture import ControllerCaptureStore, _canonical
from .controller_executable_capture import verify_controller_executable_capture
from .controller_process_capture import _manifest
from .controller_process_projection import verify_controller_process_projection, _digest
from .controller_scheduler_coverage import SchedulerCoverageSource, SchedulerInventorySource, replay_scheduler_coverage
from .controller_scheduler_reconciliation import verify_controller_scheduler_reconciliation
from .controller_scheduler_operation_linux import _read_regular
from .pilot_task_process_projection import ProjectionEndpointBindingStatus as Binding, ProjectionScopeClassificationStatus as Scope
from .process_channel_capture_run import _read as _stream
from .storage.json_pilot_task_process_projection import decode_pilot_task_process_projection
from .storage.json_controller_scheduler_operation import decode_controller_scheduler_operation
from .storage.jsonl_process_sensor_records import decode_process_sensor_stream
from .schemas.process_sensor_records import ProcessLifecycleEvent, ProcessEventKind
from .host_process_projection import exec_within_task_interval

SCHEMA = 'ambit.controller-scheduler-execution-audit/v0.1'
_INPUT = 'ambit.controller-scheduler-execution-audit-input/v0.1'
_FILES = {'source-binding.json', 'assessment.json', 'SHA256SUMS'}


def _positive(value: int) -> None:
    if type(value) is not int or value < 1:
        raise ValueError('execution audit sequence or clock is invalid')


def _identity(value: str | None, *, optional: bool = False) -> None:
    if not (optional and value is None) and (not isinstance(value, str) or not value):
        raise ValueError('execution audit process identity is invalid')


@dataclass(frozen=True)
class ClientExec:
    source_sequence: int
    process_vertex_id: str
    parent_process_vertex_id: str | None
    executable_sha256: str | None
    boot_ns: int
    lineage_confirmed: bool

    def __post_init__(self) -> None:
        _positive(self.source_sequence)
        _positive(self.boot_ns)
        _identity(self.process_vertex_id)
        _identity(self.parent_process_vertex_id, optional=True)
        if self.executable_sha256 is not None:
            _digest(self.executable_sha256)
        if type(self.lineage_confirmed) is not bool:
            raise ValueError('execution audit lineage status is invalid')


@dataclass(frozen=True)
class GatewayCommand:
    sequence: int
    gateway_process_vertex_id: str | None
    executable_sha256: str
    started_ns: int
    finished_ns: int | None
    outcome: str

    def __post_init__(self) -> None:
        _positive(self.sequence)
        _positive(self.started_ns)
        _identity(self.gateway_process_vertex_id, optional=True)
        _digest(self.executable_sha256)
        if self.finished_ns is not None:
            _positive(self.finished_ns)
            if self.finished_ns < self.started_ns:
                raise ValueError('execution audit command interval is reversed')
        if self.outcome not in ('succeeded', 'failed', 'unknown'):
            raise ValueError('execution audit scheduler outcome is invalid')


def compare_executions(*, execs: tuple[ClientExec, ...], registrations: tuple[GatewayCommand, ...],
        selected_digests: tuple[str, ...], registered_coverage_complete: bool) -> dict:
    """Pure comparison; the package entry point independently replays every source."""
    if (not isinstance(execs, tuple) or any(not isinstance(item, ClientExec) for item in execs)
            or not isinstance(registrations, tuple) or any(not isinstance(item, GatewayCommand) for item in registrations)
            or not isinstance(selected_digests, tuple) or not selected_digests
            or type(registered_coverage_complete) is not bool):
        raise ValueError('execution audit input types disagree')
    for digest in selected_digests:
        _digest(digest)
    if (len({item.source_sequence for item in execs}) != len(execs)
            or len({item.sequence for item in registrations}) != len(registrations)
            or len(set(selected_digests)) != len(selected_digests)):
        raise ValueError('duplicate execution audit source')
    selected = [item for item in sorted(execs, key=lambda item: item.source_sequence)
                if item.executable_sha256 is None or item.executable_sha256 in selected_digests]
    candidates = {}
    for item in selected:
        candidates[item.source_sequence] = [command for command in registrations
            if item.lineage_confirmed and item.executable_sha256 is not None
            and command.gateway_process_vertex_id is not None
            and item.parent_process_vertex_id == command.gateway_process_vertex_id
            and item.executable_sha256 == command.executable_sha256
            and command.finished_ns is not None and command.started_ns <= item.boot_ns < command.finished_ns]
    uses = Counter(command.sequence for matches in candidates.values() for command in matches)
    rows, matched = [], set()
    for item in selected:
        matches = sorted(candidates[item.source_sequence], key=lambda command: command.sequence)
        status, reason, registration, outcome = 'unresolved', 'ambiguous-registration-match', None, 'unknown'
        if item.executable_sha256 is None:
            reason = 'executable-identity-unresolved'
        elif not item.lineage_confirmed:
            reason = 'native-controller-lineage-unresolved'
        elif len(matches) == 1 and uses[matches[0].sequence] == 1:
            status, reason, registration, outcome = 'matched', 'native-child-digest-and-interval', matches[0].sequence, matches[0].outcome
            matched.add(registration)
        elif not matches:
            if registered_coverage_complete:
                status, reason = 'unaccounted', 'no-matching-registered-command'
            else:
                reason = 'registration-coverage-incomplete'
        rows.append({'source_sequence': item.source_sequence, 'process_vertex_id': item.process_vertex_id,
            'parent_process_vertex_id': item.parent_process_vertex_id, 'executable_sha256': item.executable_sha256,
            'observed_boottime_ns': item.boot_ns, 'status': status, 'reason': reason,
            'uncertain': status == 'unresolved', 'candidate_registered_sequences': [c.sequence for c in matches],
            'registered_sequence': registration, 'successful_exec_observed': True, 'scheduler_outcome': outcome,
            'scheduler_outcome_uncertain': outcome == 'unknown'})
    counts = Counter(row['status'] for row in rows)
    return {'schema_version': SCHEMA, 'scope': 'successful-executions-of-selected-client-digests',
        'selected_digests': sorted(selected_digests), 'native_execution_count': len(execs),
        'selected_execution_count': sum(item.executable_sha256 in selected_digests for item in selected),
        'other_execution_count': len(execs) - len(selected), 'matched_execution_count': counts['matched'],
        'unaccounted_execution_count': counts['unaccounted'], 'unresolved_execution_count': counts['unresolved'],
        'registered_coverage_complete': registered_coverage_complete,
        'registrations_without_unique_exec': sorted(c.sequence for c in registrations if c.sequence not in matched),
        'executions': rows, 'all_scheduler_access_covered': False, 'not_applicable_established': False,
        'uncovered_access': ['unselected-executable-bytes', 'library-or-raw-rpc', 'unsuccessful-exec-attempts'],
        'full_workflow_qualified': False, 'platform_qualified': False, 'verification': 'pass'}


def _path(value: str) -> Path:
    if not isinstance(value, str) or not Path(value).is_absolute() or '..' in Path(value).parts or str(Path(value)) != value:
        raise ValueError('execution audit source path is invalid')
    return Path(value)


def _derive(store: ControllerCaptureStore, source: dict) -> dict:
    fields = {'schema_version', 'capture_runtime_sha256', 'runtime_sha256', 'projection', 'projection_manifest_sha256',
        'projection_runtime_sha256', 'executable_capture', 'executable_manifest_sha256', 'inventory',
        'inventory_manifest_sha256', 'scheduler_sources', 'selected_digests'}
    if (not isinstance(source, dict) or set(source) != fields or source['schema_version'] != _INPUT
            or source['capture_runtime_sha256'] != store.runtime_sha256):
        raise ValueError('execution audit source binding disagrees')
    for name in fields:
        if name.endswith('sha256'):
            _digest(source[name])
    projection_root, executable_root, inventory_root = (_path(source[key]) for key in ('projection', 'executable_capture', 'inventory'))
    if not isinstance(source['scheduler_sources'], list) or any(not isinstance(item, dict)
            or set(item) != {'directory', 'manifest_sha256', 'runtime_sha256'} for item in source['scheduler_sources']):
        raise ValueError('execution audit reconciliation source set is invalid')
    sources = tuple(SchedulerCoverageSource(_path(item['directory']), item['manifest_sha256'], item['runtime_sha256'])
                    for item in source['scheduler_sources'])
    summary = verify_controller_process_projection(store=store, directory=projection_root,
        expected_manifest_sha256=source['projection_manifest_sha256'], runtime_sha256=source['projection_runtime_sha256'])
    projection_input = json.loads(store._read(projection_root / 'source-binding.json'))
    process_root = _path(projection_input['process_capture'])
    process_pin = projection_input['process_capture_manifest_sha256']
    executable = verify_controller_executable_capture(store=store, directory=executable_root,
        expected_manifest_sha256=source['executable_manifest_sha256'])
    if executable['schema_version'] != 'ambit.controller-executable-capture/v0.1':
        raise ValueError('registered-client digest audit requires content identities; passive records cannot supply them')
    if (executable_root != process_root.parent / 'executable-capture'
            or executable['process_capture_manifest_sha256'] != process_pin
            or any(executable[key] != summary[key] for key in ('run_id', 'task_id', 'source_host', 'clock_domain_id'))
            or executable['executable_channel_clean'] is not True):
        raise ValueError('execution audit executable/process capture disagrees')
    coverage = replay_scheduler_coverage(store=store, sources=sources,
        run_id=summary['run_id'], task_id=summary['task_id'], process_capture_manifest_sha256=process_pin,
        controller_process_identity=summary['controller_process_identity'], source_host=summary['source_host'],
        clock_domain_id=summary['clock_domain_id'],
        inventory_source=SchedulerInventorySource(inventory_root, source['inventory_manifest_sha256']))
    projection = decode_pilot_task_process_projection(store._read(projection_root / 'task-process-projection.json'))
    attributions = json.loads(store._read(projection_root / 'task-attributions.json'))['attributions']
    identities = json.loads(store._read(executable_root / 'identities.json'))['by_source_sequence']
    digests = {item['source_sequence']: item['executable_sha256'] for item in identities}
    records = decode_process_sensor_stream(_stream(process_root / 'channel/process.jsonl', 'audited native process source'))
    events = {item.common.sequence: item for item in records
              if isinstance(item, ProcessLifecycleEvent) and item.event_kind is ProcessEventKind.EXEC}
    sequences = {item.source_sequence for item in projection.exec_observations}
    if sequences != set(events) or set(digests) - sequences:
        raise ValueError('execution audit raw and projected execution inventory disagrees')
    parents = {}
    for edge in projection.process_spawns:
        if edge.endpoint_binding_status is Binding.CONFIRMED:
            parents.setdefault(edge.child_process_vertex_id, []).append(edge.parent_process_vertex_id)
    scopes = {item.process_vertex_id: item.scope_classification_status for item in projection.process_vertices}
    executions = []
    for item in projection.exec_observations:
        event = events[item.source_sequence]
        rows = [row for row in attributions if row['task_vertex_id'] == item.task_vertex_id
            and row['process_vertex_id'] == item.process_vertex_id and row['contract_task_id'] == summary['task_id']
            and row['active_from_boottime_ns'] is not None
            and exec_within_task_interval(event, row['active_from_boottime_ns'], row['active_until_boottime_ns'])]
        lineage = parents.get(item.process_vertex_id, [])
        rooted = item.process_vertex_id == summary['controller_process_identity'] or len(lineage) == 1
        executions.append(ClientExec(item.source_sequence, item.process_vertex_id,
            lineage[0] if len(lineage) == 1 else None, digests.get(item.source_sequence), event.common.boot_ns,
            rooted and len(rows) == 1 and scopes[item.process_vertex_id] is Scope.VERIFIED
            and item.endpoint_binding_status is Binding.CONFIRMED))
    memberships = {item.task_vertex_id: item for item in projection.memberships}
    commands = []
    for item in sources:
        report = verify_controller_scheduler_reconciliation(store=store, directory=item.directory,
            expected_manifest_sha256=item.manifest_sha256, runtime_sha256=item.runtime_sha256)
        binding = json.loads(store._read(item.directory / 'source-binding.json'))
        if (binding['controller_projection'] != str(projection_root)
                or binding['controller_projection_manifest_sha256'] != source['projection_manifest_sha256']):
            raise ValueError('execution audit reconciliation uses a different process projection')
        observation = decode_controller_scheduler_operation(_read_regular(Path(binding['gateway']) / 'observation.json', 'audited gateway'))
        membership = memberships.get(report['gateway_task_vertex_id'])
        parent = (membership.process_vertex_id if report['status'] == 'confirmed' and membership is not None
                  and membership.endpoint_binding_status is Binding.CONFIRMED else None)
        commands.append(GatewayCommand(observation.source_sequence, parent, observation.command_sha256,
            observation.started_monotonic_ns, observation.finished_monotonic_ns, observation.outcome.value))
    if not isinstance(source['selected_digests'], list):
        raise ValueError('execution audit digest selection is invalid')
    report = compare_executions(execs=tuple(executions), registrations=tuple(commands),
        selected_digests=tuple(source['selected_digests']), registered_coverage_complete=coverage['registered_attempts_reconciled'])
    return {**report, 'run_id': summary['run_id'], 'task_id': summary['task_id'],
        'source_host': summary['source_host'], 'clock_domain_id': summary['clock_domain_id'],
        'controller_process_identity': summary['controller_process_identity'],
        'process_capture_manifest_sha256': process_pin,
        'unprojected_identity_sequences': sorted(set(digests) - {item.source_sequence for item in executions})}


def materialize_execution_audit(*, store: ControllerCaptureStore, projection: Path, projection_manifest_sha256: str,
        projection_runtime_sha256: str, executable_capture: Path, executable_manifest_sha256: str,
        inventory: Path, inventory_manifest_sha256: str, scheduler_sources: tuple[SchedulerCoverageSource, ...],
        selected_digests: tuple[str, ...], runtime_sha256: str, destination: Path) -> dict:
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    store._directory(destination.parent)
    source = {'schema_version': _INPUT, 'capture_runtime_sha256': store.runtime_sha256, 'runtime_sha256': runtime_sha256,
        'projection': str(projection), 'projection_manifest_sha256': projection_manifest_sha256,
        'projection_runtime_sha256': projection_runtime_sha256, 'executable_capture': str(executable_capture),
        'executable_manifest_sha256': executable_manifest_sha256, 'inventory': str(inventory),
        'inventory_manifest_sha256': inventory_manifest_sha256,
        'scheduler_sources': [item.document() for item in sorted(scheduler_sources, key=lambda item: str(item.directory))],
        'selected_digests': sorted(selected_digests)}
    report = _derive(store, source)
    if _derive(store, source) != report:
        raise ValueError('execution audit sources changed during replay')
    destination.mkdir(mode=0o700)
    store._write(destination / 'source-binding.json', _canonical(source))
    store._write(destination / 'assessment.json', _canonical(report))
    marker = _manifest(destination, store.trusted_uid)
    store._write(destination / 'SHA256SUMS', marker)
    store._sync_directories(destination, destination.parent)
    return {**report, 'manifest_sha256': hashlib.sha256(marker).hexdigest()}


def verify_execution_audit(*, store: ControllerCaptureStore, directory: Path, expected_manifest_sha256: str,
                         runtime_sha256: str) -> dict:
    _digest(expected_manifest_sha256)
    _digest(runtime_sha256)
    store._directory(directory)
    if {p.name for p in directory.iterdir()} != _FILES:
        raise ValueError('execution audit package members disagree')
    marker = store._read(directory / 'SHA256SUMS')
    if hashlib.sha256(marker).hexdigest() != expected_manifest_sha256 or marker != _manifest(directory, store.trusted_uid):
        raise ValueError('execution audit manifest disagrees')
    raw = store._read(directory / 'source-binding.json')
    source = json.loads(raw)
    if _canonical(source) != raw or source['runtime_sha256'] != runtime_sha256:
        raise ValueError('execution audit runtime or source binding disagrees')
    report = _derive(store, source)
    if (store._read(directory / 'assessment.json') != _canonical(report) or _derive(store, source) != report
            or marker != _manifest(directory, store.trusted_uid)):
        raise ValueError('execution audit semantic replay disagrees')
    return {**report, 'manifest_sha256': expected_manifest_sha256}
