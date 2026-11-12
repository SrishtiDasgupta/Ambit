"""Source-neutral Slurm RPC observations joined to independently replayed lineage.

The adapter covers captured requests through the pinned Slurm library. It does
not establish an exhaustive scheduler inventory, authenticated user identity,
permission decisions, or job completion. Unmatched evidence remains in output.
"""
from __future__ import annotations

import hashlib
import json
import stat
from pathlib import Path

from .controller_capture import ControllerCaptureStore, _canonical
from .controller_process_capture import _manifest
from .controller_process_projection import _derive as derive_process, _digest
from .controller_network_attribution import _source_path
from .process_channel_capture_run import _read as read_stream
from .scheduler_boundary_pair_diagnostic import analyze_boundary_pair
from .scheduler_boundary_semantics import ATTRIBUTION_SCHEMAS
from .scheduler_message_boundary_diagnostic import _unique_json
from .storage.json_pilot_task_process_projection import decode_pilot_task_process_projection

SCHEMA = 'ambit.controller-scheduler-rpc/v0.1'
INPUT = 'ambit.controller-scheduler-rpc-input/v0.1'
SCOPE = 'pinned-slurm-library-decoded-requests'
FILES = {'source-binding.json', 'summary.json', 'operations.jsonl'}


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _raw(store: ControllerCaptureStore, path: Path, digest: str) -> bytes:
    # Streams use the bulk reader rather than the store's metadata size limit.
    store._directory(path.parent)
    before = path.lstat()
    if (not stat.S_ISREG(before.st_mode) or before.st_uid != store.trusted_uid
            or stat.S_IMODE(before.st_mode) != 0o400 or before.st_nlink != 1
            or before.st_size > 64 * 1024 * 1024):
        raise ValueError('scheduler RPC source is unsafe')
    payload = read_stream(path, 'scheduler RPC source')
    identity = lambda st: (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns, st.st_mode, st.st_uid, st.st_nlink)
    if identity(path.lstat()) != identity(before):
        raise ValueError('scheduler RPC source changed while read')
    if len(payload) > 64 * 1024 * 1024 or _sha(payload) != digest:
        raise ValueError('scheduler RPC source size or digest disagrees')
    return payload


def _derive(store: ControllerCaptureStore, source: dict, runtime_sha256: str) -> tuple[dict[str, bytes], dict]:
    fields = {'schema_version', 'capture_runtime_sha256', 'runtime_sha256', 'process_capture',
              'process_manifest_sha256', 'client_capture', 'client_sha256', 'service_capture', 'service_sha256'}
    if (not isinstance(source, dict) or set(source) != fields or source['schema_version'] != INPUT
            or source['capture_runtime_sha256'] != store.runtime_sha256
            or source['runtime_sha256'] != runtime_sha256):
        raise ValueError('scheduler RPC source or runtime binding disagrees')
    for key in fields:
        if key.endswith('sha256'):
            _digest(source[key])
    process = _source_path(source['process_capture'])
    projected, summary = derive_process(store=store, process_capture=process,
        process_capture_manifest_sha256=source['process_manifest_sha256'], runtime_sha256=runtime_sha256)
    enrollment = json.loads(store._read(process / 'binding.json'))
    paths = [_source_path(source[role + '_capture']) for role in ('client', 'service')]
    raws = [_raw(store, path, source[role + '_sha256']) for path, role in zip(paths, ('client', 'service'))]
    captures = [[json.loads(line, object_pairs_hook=_unique_json) for line in raw.splitlines()] for raw in raws]
    if any(not rows or rows[0].get('schema') not in ATTRIBUTION_SCHEMAS for rows in captures):
        raise ValueError('scheduler RPC attribution requires native v0.6/v0.7 clock and cgroup fields')
    paired = analyze_boundary_pair(*captures)
    client, service = captures
    if (client[0]['host'] != enrollment['source_host'] or client[0]['boot_id'] != enrollment['boot_id']
            or client[0].get('client_uid') != enrollment['execution_uid']):
        raise ValueError('scheduler RPC client host or boot disagrees with enrollment')
    if (client[0]['capture_started_boot_ns'] > summary['controller_started_boottime_ns']
            or client[-1]['capture_finished_boot_ns'] < summary['controller_finished_boottime_ns']):
        raise ValueError('scheduler RPC capture does not cover the enrolled execution interval')
    projection = decode_pilot_task_process_projection(projected['task-process-projection.json'])
    tasks = {item.task_vertex_id: item for item in projection.task_vertices}
    attributions = json.loads(projected['task-attributions.json'])['attributions']
    frames = {row['sequence']: row for row in client[1:-1] if row['kind'] == 'frame'}

    def actor(event: dict | None) -> dict:
        result = dict(contract_task_id=None, process_vertex_id=None, task_vertex_id=None,
                      workflow_attribution='unresolved')
        if event is None or event['cgroup_id'] != enrollment['target_cgroup_id']:
            return result
        matches = [row for row in attributions
            if row['contract_task_id'] == summary['task_id'] and row['active_from_boottime_ns'] is not None
            and row['active_from_boottime_ns'] <= event['boot_ns'] < row['active_until_boottime_ns']
            and tasks[row['task_vertex_id']].pid == event['tid']
            and tasks[row['task_vertex_id']].tgid == event['pid']]
        # Process replay independently requires a complete interval, observed
        # ancestry and no PID reuse. A PID/time or run-name match alone is never
        # an attribution. Exact target cgroup is supported; descendants remain
        # unresolved until their cgroup membership has independent evidence.
        if len(matches) == 1:
            result.update({key: matches[0][key] for key in ('contract_task_id', 'process_vertex_id', 'task_vertex_id')})
            result['workflow_attribution'] = 'confirmed'
        return result

    operations, used = [], set()
    for original in paired['operation_observations']:
        row = dict(original, uncertainty_reasons=list(original['uncertainty_reasons']))
        seq = row.get('request_send_sequence')
        frame = frames.get(seq)
        if frame is not None:
            used.add(seq)
        row.update(actor(frame))
        row['observation_id'] = 'rpc:' + source['service_sha256'] + ':' + str(row['request_id'])
        row['source_kind'] = SCOPE
        if row['workflow_attribution'] != 'confirmed':
            row['uncertainty_reasons'].append('workflow-lineage-unresolved')
        operations.append(row)
    # A missing/ambiguous remote response must not erase a locally observed
    # request. These rows are transport facts, not guessed scheduler operations.
    for seq, frame in sorted(frames.items()):
        if frame['direction'] == 'send' and seq not in used:
            operations.append(dict(actor(frame), observation_id='send:' + source['client_sha256'] + ':' + str(seq),
                source_kind=SCOPE, operation='unknown', outcome='unknown', permission_decision='unknown',
                job_terminal_state='unknown', request_send_sequence=seq, target=None,
                uncertainty_reasons=['service-request-correspondence-unresolved']))
    confirmed = sum(row['workflow_attribution'] == 'confirmed' for row in operations)
    calls = {row['call_id']: row for row in client[1:-1] if row['kind'] == 'call' and row['phase'] == 'begin'}
    failures = [dict(failure, **actor(calls.get(failure['call_id']))) for failure in paired['client_transport_failures']]
    report = dict(schema_version=SCHEMA, scope=SCOPE, run_id=summary['run_id'], task_id=summary['task_id'],
        controller_process_identity=summary['controller_process_identity'], source_host=summary['source_host'],
        clock_domain_id=summary['clock_domain_id'], process_capture_manifest_sha256=source['process_manifest_sha256'],
        observation_count=len(operations), confirmed_observation_count=confirmed,
        unresolved_observation_count=len(operations) - confirmed,
        unknown_outcome_count=sum(row['outcome'] == 'unknown' for row in operations),
        client_transport_failures=failures,
        ambiguous_request_groups=paired['ambiguous_request_groups'],
        operation_inventory_complete=False, platform_qualified=False, full_workflow_qualified=False,
        permission_decisions_established=False, verification='pass')
    outputs = {'source-binding.json': _canonical(source), 'summary.json': _canonical(report),
               'operations.jsonl': b''.join(_canonical(row) for row in operations)}
    for path, role, payload in zip(paths, ('client', 'service'), raws):
        if _raw(store, path, source[role + '_sha256']) != payload:
            raise ValueError('scheduler RPC source changed during replay')
    if _sha(_manifest(process, store.trusted_uid)) != source['process_manifest_sha256']:
        raise ValueError('scheduler RPC process source changed during replay')
    return outputs, report


def materialize_scheduler_rpc(*, store: ControllerCaptureStore, process_capture: Path,
        process_manifest_sha256: str, client_capture: Path, client_sha256: str,
        service_capture: Path, service_sha256: str, runtime_sha256: str, destination: Path) -> dict:
    """Publish only after raw endpoints and enrolled lineage independently replay."""
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    store._directory(destination.parent)
    source = dict(schema_version=INPUT, capture_runtime_sha256=store.runtime_sha256,
        runtime_sha256=runtime_sha256, process_capture=str(process_capture),
        process_manifest_sha256=process_manifest_sha256, client_capture=str(client_capture),
        client_sha256=client_sha256, service_capture=str(service_capture), service_sha256=service_sha256)
    outputs, report = _derive(store, source, runtime_sha256)
    destination.mkdir(mode=0o700)
    for name, payload in sorted(outputs.items()):
        store._write(destination / name, payload)
    marker = _manifest(destination, store.trusted_uid)
    store._write(destination / 'SHA256SUMS', marker)
    store._sync_directories(destination, destination.parent)
    return {**report, 'manifest_sha256': _sha(marker)}


def verify_scheduler_rpc(*, store: ControllerCaptureStore, directory: Path,
        expected_manifest_sha256: str, runtime_sha256: str) -> dict:
    """Recompute the package; a resealed edited summary is not evidence."""
    _digest(expected_manifest_sha256)
    store._directory(directory)
    if {path.name for path in directory.iterdir()} != FILES | {'SHA256SUMS'}:
        raise ValueError('scheduler RPC package inventory disagrees')
    marker = store._read(directory / 'SHA256SUMS')
    if _sha(marker) != expected_manifest_sha256 or marker != _manifest(directory, store.trusted_uid):
        raise ValueError('scheduler RPC manifest disagrees')
    payload = store._read(directory / 'source-binding.json')
    source = json.loads(payload, object_pairs_hook=_unique_json)
    if payload != _canonical(source):
        raise ValueError('scheduler RPC source binding is not canonical')
    outputs, report = _derive(store, source, runtime_sha256)
    if (any(read_stream(directory / name, 'scheduler RPC replay', allow_empty=True) != raw for name, raw in outputs.items())
            or marker != _manifest(directory, store.trusted_uid)):
        raise ValueError('scheduler RPC semantic replay disagrees')
    return {**report, 'manifest_sha256': expected_manifest_sha256}
