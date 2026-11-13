"""Replay native execution facts independently of permission-gated digest evidence.

The trusted analyst supplies a pinned successful-exec stream; process ancestry
is independently replayed from the enrolled process capture. This offline path
does not certify collector deployment, absence of other observers, or image use.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import stat

from .controller_capture import ControllerCaptureStore, _canonical
from .controller_process_capture import _manifest
from .controller_process_projection import _derive as derive_process, _digest
from .controller_runtime_execution import RuntimeExecution, assess_runtime_executions, _path
from .host_process_projection import exec_within_task_interval
from .native_execution_join import join_native_executions
from .pilot_task_process_projection import ProjectionEndpointBindingStatus as Binding, ProjectionScopeClassificationStatus as Scope
from .process_channel_capture_run import _read as read_stream
from .storage.json_pilot_task_process_projection import decode_pilot_task_process_projection
from .storage.json_trusted_successful_exec import decode_trusted_successful_exec_stream, encode_trusted_successful_exec_record
from .storage.jsonl_process_sensor_records import decode_process_sensor_stream
from .schemas.process_sensor_records import ProcessLifecycleEvent, ProcessEventKind

SCHEMA = 'ambit.controller-native-execution/v0.1'
INPUT = 'ambit.controller-native-execution-input/v0.1'
FILES = {'source-binding.json', 'summary.json', 'executions.jsonl', 'unmatched-successful-execs.jsonl', 'SHA256SUMS'}


def _native_bytes(store: ControllerCaptureStore, path: Path, pin: str) -> bytes:
    _digest(pin)
    _path(str(path))
    for ancestor in (*reversed(path.parents), path):
        metadata = ancestor.lstat()
        if stat.S_ISLNK(metadata.st_mode):
            raise ValueError('linked native execution source')
    metadata = path.lstat()
    if (not stat.S_ISREG(metadata.st_mode) or metadata.st_uid != store.trusted_uid
            or stat.S_IMODE(metadata.st_mode) != 0o400):
        raise ValueError('unsafe native execution source')
    payload = read_stream(path, 'native execution source')
    after = path.lstat()
    if any(getattr(metadata, key) != getattr(after, key) for key in
           ('st_dev', 'st_ino', 'st_uid', 'st_mode', 'st_size', 'st_mtime_ns', 'st_ctime_ns')):
        raise ValueError('native execution source changed while reading')
    if hashlib.sha256(payload).hexdigest() != pin:
        raise ValueError('native execution source digest disagrees')
    return payload


def _derive(store: ControllerCaptureStore, source: dict, runtime_sha256: str) -> tuple[dict[str, bytes], dict]:
    fields = {'schema_version', 'producer_runtime_sha256', 'runtime_sha256', 'process_capture',
              'process_manifest_sha256', 'successful_exec_stream', 'successful_exec_sha256'}
    if (not isinstance(source, dict) or set(source) != fields or source['schema_version'] != INPUT
            or source['producer_runtime_sha256'] != store.runtime_sha256 or source['runtime_sha256'] != runtime_sha256):
        raise ValueError('native execution source binding disagrees')
    for key in ('producer_runtime_sha256', 'runtime_sha256', 'process_manifest_sha256', 'successful_exec_sha256'):
        _digest(source[key])
    process = _path(source['process_capture'])
    native_path = _path(source['successful_exec_stream'])
    native_payload = _native_bytes(store, native_path, source['successful_exec_sha256'])
    outputs, summary = derive_process(store=store, process_capture=process,
        process_capture_manifest_sha256=source['process_manifest_sha256'], runtime_sha256=runtime_sha256)
    process_payload = read_stream(process / 'channel/process.jsonl', 'native execution process stream')
    if hashlib.sha256(process_payload).hexdigest() != summary['process_stream_sha256']:
        raise ValueError('native execution process source changed')
    records = decode_process_sensor_stream(process_payload)
    success = decode_trusted_successful_exec_stream(native_payload)
    join = join_native_executions(run_id=summary['run_id'], process_records=records, successful_exec_records=success)
    projection = decode_pilot_task_process_projection(outputs['task-process-projection.json'])
    attributions = json.loads(outputs['task-attributions.json'])['attributions']
    native_by_sequence = dict(join.matches)
    unresolved = dict(join.unresolved_lifecycle)
    events = {r.common.sequence: r for r in records if isinstance(r, ProcessLifecycleEvent) and r.event_kind is ProcessEventKind.EXEC}
    if ({r.source_sequence for r in projection.exec_observations} != set(events)
            or len(projection.exec_observations) != len(events)):
        raise ValueError('native execution projection inventory disagrees')
    scopes = {r.process_vertex_id: r.scope_classification_status for r in projection.process_vertices}
    executions = []
    for event in projection.exec_observations:
        matches = [r for r in attributions if r['task_vertex_id'] == event.task_vertex_id
            and r['process_vertex_id'] == event.process_vertex_id and r['contract_task_id'] == summary['task_id']
            and r['active_from_boottime_ns'] is not None and r['active_until_boottime_ns'] is not None
            and exec_within_task_interval(events[event.source_sequence], r['active_from_boottime_ns'], r['active_until_boottime_ns'])]
        executions.append(RuntimeExecution(event.source_sequence, event.process_vertex_id, event.task_vertex_id,
            events[event.source_sequence].common.boot_ns, None,
            len(matches) == 1 and scopes[event.process_vertex_id] is Scope.VERIFIED
                and event.endpoint_binding_status is Binding.CONFIRMED,
            native_by_sequence.get(event.source_sequence)))
    assessment, rows = assess_runtime_executions(tuple(executions), ())
    for row in rows:
        native = native_by_sequence.get(row['source_sequence'])
        row['native_join_status'] = unresolved.get(row['source_sequence'], 'unique-native-match')
        row['observed_file_object'] = None if native is None else {
            key: getattr(native, key) for key in ('device_major', 'device_minor', 'inode', 'file_size', 'ctime_ns', 'file_mode')}
    report = {**assessment, 'schema_version': SCHEMA, 'scope': 'native-execution-facts-with-separate-identity-uncertainty',
        'run_id': summary['run_id'], 'task_id': summary['task_id'], 'source_host': summary['source_host'],
        'clock_domain_id': summary['clock_domain_id'], 'process_stream_sha256': summary['process_stream_sha256'],
        'successful_exec_producer_instance_id': success[0].producer_instance_id,
        'process_manifest_sha256': source['process_manifest_sha256'], 'successful_exec_sha256': source['successful_exec_sha256'],
        'successful_exec_observation_count': len(success) - 2, 'matched_successful_exec_count': len(join.matches),
        'unresolved_native_join_count': len(unresolved), 'unmatched_successful_exec_count': len(join.unmatched_successes),
        'native_join_complete': not unresolved and not join.unmatched_successes,
        'permission_stream_required': False, 'live_capture_passivity_established': False,
        'content_identity': 'not-established', 'file_identity_strength': 'observed-metadata-not-immutable-content',
        'scope_coverage': 'supplied-streams-only', 'occurrence_total_across_sources': None}
    if (hashlib.sha256(_manifest(process, store.trusted_uid)).hexdigest() != source['process_manifest_sha256']
            or _native_bytes(store, native_path, source['successful_exec_sha256']) != native_payload):
        raise ValueError('native execution sources changed during replay')
    return {'source-binding.json': _canonical(source), 'summary.json': _canonical(report),
        'executions.jsonl': b''.join(_canonical(r) for r in rows),
        'unmatched-successful-execs.jsonl': b''.join(encode_trusted_successful_exec_record(r) for r in join.unmatched_successes)}, report


def materialize_native_executions(*, store: ControllerCaptureStore, process_capture: Path,
        process_manifest_sha256: str, successful_exec_stream: Path, successful_exec_sha256: str,
        runtime_sha256: str, destination: Path) -> dict:
    """Publish only after source and lineage replay; never invent content identity."""
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    store._directory(destination.parent)
    source = dict(schema_version=INPUT, producer_runtime_sha256=store.runtime_sha256,
        runtime_sha256=runtime_sha256, process_capture=str(process_capture), process_manifest_sha256=process_manifest_sha256,
        successful_exec_stream=str(successful_exec_stream), successful_exec_sha256=successful_exec_sha256)
    outputs, report = _derive(store, source, runtime_sha256)
    destination.mkdir(mode=0o700)
    for name, payload in sorted(outputs.items()):
        store._write(destination / name, payload)
    marker = _manifest(destination, store.trusted_uid)
    store._write(destination / 'SHA256SUMS', marker)
    store._sync_directories(destination, destination.parent)
    return {**report, 'manifest_sha256': hashlib.sha256(marker).hexdigest()}


def verify_native_executions(*, store: ControllerCaptureStore, directory: Path,
        expected_manifest_sha256: str, runtime_sha256: str) -> dict:
    """Reconstruct every derived field from the pinned native sources."""
    _digest(expected_manifest_sha256)
    _digest(runtime_sha256)
    store._directory(directory)
    if {p.name for p in directory.iterdir()} != FILES:
        raise ValueError('native execution package inventory disagrees')
    marker = store._read(directory / 'SHA256SUMS')
    if hashlib.sha256(marker).hexdigest() != expected_manifest_sha256 or marker != _manifest(directory, store.trusted_uid):
        raise ValueError('native execution manifest disagrees')
    payload = store._read(directory / 'source-binding.json')
    source = json.loads(payload)
    if _canonical(source) != payload:
        raise ValueError('noncanonical native execution source')
    outputs, report = _derive(store, source, runtime_sha256)
    if (any(read_stream(directory / name, 'native execution replay', allow_empty=True) != value for name, value in outputs.items())
            or marker != _manifest(directory, store.trusted_uid)):
        raise ValueError('native execution semantic replay disagrees')
    return {**report, 'manifest_sha256': expected_manifest_sha256}
