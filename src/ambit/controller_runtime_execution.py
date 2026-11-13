"""Source-bound runtime executable attribution, not container invocation proof.

Digest selection declares which executable bytes are under examination. It is
neither an allowlist nor an exhaustive inventory of container implementations.
Every observed exec is retained, including unselected and unresolved identities.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from .controller_capture import ControllerCaptureStore, _canonical
from .controller_executable_capture import verify_controller_executable_capture
from .controller_process_capture import _manifest
from .controller_process_projection import _derive as derive_process, _digest
from .pilot_task_process_projection import ProjectionEndpointBindingStatus as Binding, ProjectionScopeClassificationStatus as Scope
from .process_channel_capture_run import _read as read_stream
from .schemas.process_sensor_records import ProcessLifecycleEvent, ProcessEventKind
from .storage.jsonl_process_sensor_records import decode_process_sensor_stream
from .storage.json_pilot_task_process_projection import decode_pilot_task_process_projection

SCHEMA = 'ambit.controller-runtime-execution/v0.1'
INPUT = 'ambit.controller-runtime-execution-input/v0.1'
_FILES = {'source-binding.json', 'summary.json', 'executions.jsonl', 'SHA256SUMS'}


@dataclass(frozen=True)
class RuntimeExecution:
    source_sequence: int
    process_vertex_id: str
    task_vertex_id: str
    boot_ns: int
    executable_sha256: str | None
    lineage_confirmed: bool

    def __post_init__(self) -> None:
        if (any(type(value) is not int or value < 1 for value in (self.source_sequence, self.boot_ns))
                or any(not isinstance(value, str) or not value for value in (self.process_vertex_id, self.task_vertex_id))
                or type(self.lineage_confirmed) is not bool):
            raise ValueError('runtime execution identity is invalid')
        if self.executable_sha256 is not None:
            _digest(self.executable_sha256)


def assess_runtime_executions(executions: tuple[RuntimeExecution, ...],
                              selected_digests: tuple[str, ...]) -> tuple[dict, list[dict]]:
    """Interpret replayed execs without inventing argv, images or container effects."""
    if (not isinstance(executions, tuple) or any(not isinstance(row, RuntimeExecution) for row in executions)
            or not isinstance(selected_digests, tuple) or not selected_digests):
        raise ValueError('runtime execution inputs are invalid')
    for digest in selected_digests:
        _digest(digest)
    if (len(set(selected_digests)) != len(selected_digests)
            or len({row.source_sequence for row in executions}) != len(executions)):
        raise ValueError('duplicate runtime execution or selected digest')
    selected = set(selected_digests)
    rows = []
    for event in sorted(executions, key=lambda row: row.source_sequence):
        classification = ('unresolved-executable' if event.executable_sha256 is None else
                          'selected-runtime-executable' if event.executable_sha256 in selected else 'not-in-selected-set')
        rows.append(dict(source_sequence=event.source_sequence, process_vertex_id=event.process_vertex_id,
            task_vertex_id=event.task_vertex_id, observed_boottime_ns=event.boot_ns,
            executable_sha256=event.executable_sha256, classification=classification,
            workflow_attribution='confirmed' if event.lineage_confirmed else 'unresolved',
            uncertain=event.executable_sha256 is None or not event.lineage_confirmed,
            successful_exec_observed=True, container_launch_outcome='unknown'))
    confirmed = sum(row['classification'] == 'selected-runtime-executable'
                    and row['workflow_attribution'] == 'confirmed' for row in rows)
    return dict(schema_version=SCHEMA, scope='selected-runtime-executable-observations',
        selection_basis='analyst-declared-executable-digests', selected_digests=sorted(selected),
        native_execution_count=len(rows),
        selected_execution_count=sum(row['classification'] == 'selected-runtime-executable' for row in rows),
        attributed_selected_execution_count=confirmed,
        unresolved_executable_count=sum(row['executable_sha256'] is None for row in rows),
        unresolved_lineage_count=sum(row['workflow_attribution'] == 'unresolved' for row in rows),
        applicability='selected-runtime-execution-observed' if confirmed else 'unresolved',
        container_invocation_count=None, container_membership='not-established',
        image_identity='separate-evidence-required', invocation_argv='separate-evidence-required',
        container_launch_outcomes='unknown', exhaustive_runtime_inventory=False,
        not_applicable_established=False, full_workflow_qualified=False,
        scientific_measurement=False, verification='pass'), rows


def _path(value: object) -> Path:
    if (not isinstance(value, str) or not Path(value).is_absolute() or str(Path(value)) != value
            or '..' in Path(value).parts or '\0' in value):
        raise ValueError('runtime execution source path is invalid')
    return Path(value)


def _derive(store: ControllerCaptureStore, source: dict, runtime_sha256: str) -> tuple[dict[str, bytes], dict]:
    fields = {'schema_version', 'producer_runtime_sha256', 'runtime_sha256', 'process_capture',
              'process_manifest_sha256', 'executable_capture', 'executable_manifest_sha256', 'selected_digests'}
    if (not isinstance(source, dict) or set(source) != fields or source['schema_version'] != INPUT
            or source['producer_runtime_sha256'] != store.runtime_sha256 or source['runtime_sha256'] != runtime_sha256
            or not isinstance(source['selected_digests'], list)):
        raise ValueError('runtime execution source binding disagrees')
    for key in ('producer_runtime_sha256', 'runtime_sha256', 'process_manifest_sha256', 'executable_manifest_sha256'):
        _digest(source[key])
    selection = tuple(source['selected_digests'])
    assess_runtime_executions((), selection)
    if list(selection) != sorted(selection):
        raise ValueError('runtime execution digest selection is not canonical')
    process, executable = _path(source['process_capture']), _path(source['executable_capture'])
    if executable != process.parent / 'executable-capture':
        raise ValueError('runtime execution process and executable sources disagree')
    projected, summary = derive_process(store=store, process_capture=process,
        process_capture_manifest_sha256=source['process_manifest_sha256'], runtime_sha256=runtime_sha256)
    observed = verify_controller_executable_capture(store=store, directory=executable,
        expected_manifest_sha256=source['executable_manifest_sha256'])
    if (observed['process_capture_manifest_sha256'] != source['process_manifest_sha256']
            or any(observed[key] != summary[key] for key in ('run_id', 'task_id', 'source_host', 'clock_domain_id', 'controller_finished_boottime_ns'))
            or observed['executable_channel_clean'] is not True):
        raise ValueError('runtime execution process and executable sources disagree')
    left, right = (json.loads(store._read(root / 'binding.json')) for root in (process, executable))
    excluded = {'schema_version', 'profile_sha256'}
    if {key: value for key, value in left.items() if key not in excluded} != {key: value for key, value in right.items() if key not in excluded}:
        raise ValueError('runtime execution source enrollment or launch disagrees')
    projection = decode_pilot_task_process_projection(projected['task-process-projection.json'])
    attributions = json.loads(projected['task-attributions.json'])['attributions']
    identities = json.loads(store._read(executable / 'identities.json'))['by_source_sequence']
    digests = {row['source_sequence']: row['executable_sha256'] for row in identities}
    records = decode_process_sensor_stream(read_stream(process / 'channel/process.jsonl', 'runtime execution process stream'))
    events = {row.common.sequence: row for row in records
              if isinstance(row, ProcessLifecycleEvent) and row.event_kind is ProcessEventKind.EXEC}
    sequences = {row.source_sequence for row in projection.exec_observations}
    if (sequences != set(events) or set(digests) - sequences or len(digests) != len(identities)
            or len(sequences) != len(projection.exec_observations)):
        raise ValueError('runtime execution raw and derived inventory disagrees')
    scopes = {row.process_vertex_id: row.scope_classification_status for row in projection.process_vertices}
    attributed = {}
    for row in attributions:
        attributed.setdefault((row['task_vertex_id'], row['process_vertex_id']), []).append(row)
    executions = []
    for event in projection.exec_observations:
        stamp = events[event.source_sequence].common.boot_ns
        matches = [row for row in attributed.get((event.task_vertex_id, event.process_vertex_id), ())
            if row['contract_task_id'] == summary['task_id']
            and row['active_from_boottime_ns'] is not None and row['active_until_boottime_ns'] is not None
            and row['active_from_boottime_ns'] <= stamp < row['active_until_boottime_ns']]
        executions.append(RuntimeExecution(event.source_sequence, event.process_vertex_id, event.task_vertex_id,
            stamp, digests.get(event.source_sequence), len(matches) == 1
            and scopes[event.process_vertex_id] is Scope.VERIFIED and event.endpoint_binding_status is Binding.CONFIRMED))
    assessment, rows = assess_runtime_executions(tuple(executions), selection)
    report = {**assessment, **{key: summary[key] for key in ('run_id', 'task_id', 'source_host', 'clock_domain_id',
              'controller_process_identity', 'controller_started_boottime_ns', 'controller_finished_boottime_ns')},
              'process_manifest_sha256': source['process_manifest_sha256'],
              'executable_manifest_sha256': source['executable_manifest_sha256']}
    for root, pin in ((process, source['process_manifest_sha256']), (executable, source['executable_manifest_sha256'])):
        if hashlib.sha256(_manifest(root, store.trusted_uid)).hexdigest() != pin:
            raise ValueError('runtime execution sources changed during replay')
    return {'source-binding.json': _canonical(source), 'summary.json': _canonical(report),
            'executions.jsonl': b''.join(_canonical(row) for row in rows)}, report


def materialize_runtime_executions(*, store: ControllerCaptureStore, process_capture: Path,
        process_manifest_sha256: str, executable_capture: Path, executable_manifest_sha256: str,
        selected_digests: tuple[str, ...], runtime_sha256: str, destination: Path) -> dict:
    """Publish a fresh derived package only after replaying the pinned native sources."""
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    store._directory(destination.parent)
    assess_runtime_executions((), selected_digests)
    source = dict(schema_version=INPUT, producer_runtime_sha256=store.runtime_sha256, runtime_sha256=runtime_sha256,
        process_capture=str(process_capture), process_manifest_sha256=process_manifest_sha256,
        executable_capture=str(executable_capture), executable_manifest_sha256=executable_manifest_sha256,
        selected_digests=sorted(selected_digests))
    payloads, report = _derive(store, source, runtime_sha256)
    destination.mkdir(mode=0o700)
    for name, payload in sorted(payloads.items()):
        store._write(destination / name, payload)
    marker = _manifest(destination, store.trusted_uid)
    store._write(destination / 'SHA256SUMS', marker)
    store._sync_directories(destination, destination.parent)
    return {**report, 'manifest_sha256': hashlib.sha256(marker).hexdigest()}


def verify_runtime_executions(*, store: ControllerCaptureStore, directory: Path,
        expected_manifest_sha256: str, runtime_sha256: str) -> dict:
    """Independently reconstruct all rows; checksums alone cannot assert invocation semantics."""
    _digest(expected_manifest_sha256)
    _digest(runtime_sha256)
    store._directory(directory)
    if {path.name for path in directory.iterdir()} != _FILES:
        raise ValueError('runtime execution package inventory disagrees')
    marker = store._read(directory / 'SHA256SUMS')
    if hashlib.sha256(marker).hexdigest() != expected_manifest_sha256 or marker != _manifest(directory, store.trusted_uid):
        raise ValueError('runtime execution manifest disagrees')
    raw = store._read(directory / 'source-binding.json')
    source = json.loads(raw)
    if _canonical(source) != raw:
        raise ValueError('runtime execution source is not canonical')
    payloads, report = _derive(store, source, runtime_sha256)
    if (any(read_stream(directory / name, 'runtime execution replay', allow_empty=True) != payload
            for name, payload in payloads.items()) or marker != _manifest(directory, store.trusted_uid)):
        raise ValueError('runtime execution semantic replay disagrees')
    return {**report, 'manifest_sha256': expected_manifest_sha256}
