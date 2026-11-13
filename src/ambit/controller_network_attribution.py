"""Replay native controller socket/DNS activity against observed process lifetimes.

Endpoints remain network resources. This package does not label them as Slurm,
decode RPCs, infer scheduler outcomes or admit complete scheduler coverage.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path

from .controller_capture import ControllerCaptureStore, _canonical
from .controller_network_capture import verify_controller_network_capture
from .controller_process_capture import _manifest
from .controller_process_projection import _derive as derive_process, _digest
from .network_channel_capture import NetworkChannelComponentRole as Role
from .network_channel_dynamic_capture import DynamicNetworkComponent, build_dynamic_network_capture
from .network_operation_normalizer import _socket, _resolution
from .network_process_binding import bind_network_operations_to_processes
from .network_outcome_semantics import VERSION as OUTCOME_VERSION, interpret_socket_return
from .schemas.network_operation_records import NetworkSocketOperationRecord
from .process_channel_capture_run import _read as read_stream
from .schemas.network_sensor_records import NetworkSocketEvent
from .schemas.network_process_bindings import NetworkProcessBindingStatus as Binding
from .storage.jsonl_network_sensor_records import decode_network_sensor_record
from .storage.jsonl_network_operations import encode_network_operation_record
from .storage.jsonl_process_sensor_records import decode_process_sensor_stream
from .storage.json_pilot_task_process_projection import decode_pilot_task_process_projection
from .storage.json_network_process_bindings import encode_network_process_binding_set

SCHEMA = 'ambit.controller-network-attribution/v0.2'
INPUT = 'ambit.controller-network-attribution-input/v0.2'
_BASE = {'source-binding.json', 'summary.json', 'contacts.jsonl', 'task-process-projection.json'}
_FILES = _BASE | {role.value + suffix for role in Role for suffix in ('.operations.jsonl', '.bindings.json')}


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _source_path(value: object) -> Path:
    if (not isinstance(value, str) or not Path(value).is_absolute() or str(Path(value)) != value
            or '..' in Path(value).parts or '\0' in value):
        raise ValueError('network attribution source path is invalid')
    return Path(value)


def _derive(store: ControllerCaptureStore, source: dict, runtime_sha256: str) -> tuple[dict[str, bytes], dict]:
    fields = {'schema_version', 'producer_runtime_sha256', 'runtime_sha256', 'process_capture',
              'process_manifest_sha256', 'network_capture', 'network_manifest_sha256'}
    if (not isinstance(source, dict) or set(source) != fields or source['schema_version'] != INPUT
            or source['producer_runtime_sha256'] != store.runtime_sha256 or source['runtime_sha256'] != runtime_sha256):
        raise ValueError('network attribution input or runtime disagrees')
    for key in ('producer_runtime_sha256', 'runtime_sha256', 'process_manifest_sha256', 'network_manifest_sha256'):
        _digest(source[key])
    process, network = _source_path(source['process_capture']), _source_path(source['network_capture'])
    projected, summary = derive_process(store=store, process_capture=process,
        process_capture_manifest_sha256=source['process_manifest_sha256'], runtime_sha256=runtime_sha256)
    network_report = verify_controller_network_capture(store=store, directory=network,
        expected_manifest_sha256=source['network_manifest_sha256'])
    if network_report['network_channel_clean'] is not True:
        raise ValueError('network attribution requires clean native channels')
    left = json.loads(store._read(process / 'binding.json'))
    right = json.loads(store._read(network / 'binding.json'))
    # Profiles differ by channel; every enrollment, host, lifetime and launch
    # identity must agree exactly. A matching run name alone is insufficient.
    if {k: v for k, v in left.items() if k != 'profile_sha256'} != {k: v for k, v in right.items() if k != 'profile_sha256'}:
        raise ValueError('network attribution source enrollment or launch disagrees')
    if network_report['run_id'] != summary['run_id']:
        raise ValueError('network attribution source run disagrees')
    components = tuple(DynamicNetworkComponent(role,
        decode_network_sensor_record(store._read(network / 'native' / role.value / 'context.jsonl')),
        read_stream(network / 'native' / role.value / 'events.raw', 'network attribution events', allow_empty=True),
        store._read(network / 'native' / role.value / 'terminal.json')) for role in Role)
    capture = build_dynamic_network_capture(components)
    if not capture.source_clean:
        raise ValueError('network attribution requires clean native accounting')
    process_payload = read_stream(process / 'channel/process.jsonl', 'network attribution process stream')
    process_records = decode_process_sensor_stream(process_payload)
    projection_payload = projected['task-process-projection.json']
    projection = decode_pilot_task_process_projection(projection_payload)
    outputs = {'source-binding.json': _canonical(source), 'task-process-projection.json': projection_payload}
    contacts, counts = [], {}
    attribution = {}
    for row in json.loads(projected['task-attributions.json'])['attributions']:
        attribution.setdefault(row['task_vertex_id'], []).append(row)
    for component in capture.sources:
        role = component.role.value
        # Distinct producer namespaces remain distinct even when sequence numbers
        # coincide. References bind the whole verified source manifest and role.
        artifact = 'controller-network-native:' + source['network_manifest_sha256'] + ':' + role
        operations = tuple((_socket if isinstance(item.event, NetworkSocketEvent) else _resolution)(
            run_id=summary['run_id'], artifact_id=artifact, context=component.context, event=item.event)
            for item in sorted((event for event in capture.events if event.role is component.role),
                               key=lambda event: event.event.common.sequence))
        operation_payload = b''.join(encode_network_operation_record(item) for item in operations)
        bindings = bind_network_operations_to_processes(operations=operations, process_projection=projection,
            process_records=process_records, source_operation_stream_sha256=_sha(operation_payload),
            source_process_projection_sha256=_sha(projection_payload), source_process_stream_sha256=_sha(process_payload))
        retained = []
        for operation, binding in zip(operations, bindings.bindings):
            if not summary['controller_started_boottime_ns'] <= binding.operation_boot_ns <= summary['controller_finished_boottime_ns']:
                binding = replace(binding, status=Binding.UNRESOLVED_PROCESS, process_vertex_id=None,
                    task_vertex_id=None, candidate_process_vertex_ids=(), supporting_process_sequences=(),
                    reason='outside observed controller execution interval')
            retained.append(binding)
            data = json.loads(encode_network_operation_record(operation))['payload']
            matches = [task for task in attribution.get(binding.task_vertex_id, ())
                if task['process_vertex_id'] == binding.process_vertex_id
                and task['active_from_boottime_ns'] is not None
                and task['active_from_boottime_ns'] <= binding.operation_boot_ns < task['active_until_boottime_ns']]
            task_id = matches[0]['contract_task_id'] if len(matches) == 1 else None
            interpretation = (interpret_socket_return(operation)
                if isinstance(operation, NetworkSocketOperationRecord) else None)
            succeeded = (interpretation.succeeded if interpretation is not None
                else operation.outcome.value == 'succeeded')
            contacts.append({'producer_role': role, 'record_id': binding.operation_record_id,
                'source_sequence': binding.operation_source_sequence, 'boot_ns': binding.operation_boot_ns,
                'operation': operation.operation.value, 'network_outcome': operation.outcome.value,
                'syscall_outcome': interpretation.syscall_outcome if interpretation else None,
                'connection_outcome': interpretation.connection_outcome if interpretation else 'not-applicable',
                'operation_succeeded': succeeded, 'network_outcome_uncertain': succeeded is None,
                'outcome_interpretation': OUTCOME_VERSION if interpretation else 'resolver-return',
                'observed_tgid': binding.tgid, 'observed_tid': binding.tid,
                'socket_identity': data.get('socket_identity'), 'socket_cookie': data.get('socket_cookie'),
                'native_errno': data.get('native_errno'), 'bytes_transferred': data.get('bytes_transferred'),
                'binding_status': binding.status.value, 'process_vertex_id': binding.process_vertex_id,
                'task_vertex_id': binding.task_vertex_id, 'reason': binding.reason,
                'contract_task_id': task_id,
                'process_uncertain': binding.process_vertex_id is None,
                'thread_uncertain': binding.task_vertex_id is None,
                'local_endpoint': data.get('local_endpoint'), 'remote_endpoint': data.get('remote_endpoint'),
                'scheduler_operation': None, 'scheduler_outcome': 'unknown', 'scheduler_outcome_uncertain': True})
        outputs[role + '.operations.jsonl'] = operation_payload
        outputs[role + '.bindings.json'] = encode_network_process_binding_set(replace(bindings, bindings=tuple(retained)))
        counts[role] = len(operations)
    contacts.sort(key=lambda row: (row['boot_ns'], row['producer_role'], row['source_sequence']))
    outputs['contacts.jsonl'] = b''.join(_canonical(row) for row in contacts)
    report = {'schema_version': SCHEMA, 'run_id': summary['run_id'], 'task_id': summary['task_id'],
        'source_host': summary['source_host'], 'clock_domain_id': summary['clock_domain_id'],
        'controller_process_identity': summary['controller_process_identity'], 'operation_count': len(contacts),
        'operation_counts_by_producer': counts, 'dns_wire_query_count': len(capture.dns.query_attempts),
        'confirmed_process_count': sum(row['process_vertex_id'] is not None for row in contacts),
        'unresolved_process_count': sum(row['process_vertex_id'] is None for row in contacts),
        'unresolved_thread_count': sum(row['task_vertex_id'] is None for row in contacts),
        'unknown_network_outcome_count': sum(row['network_outcome_uncertain'] for row in contacts),
        'scheduler_operation_coverage': 'not-established', 'scheduler_endpoint_identity': 'not-established',
        'full_workflow_qualified': False, 'platform_qualified': False, 'verification': 'pass'}
    outputs['summary.json'] = _canonical(report)
    # Check source custody again after all bulk reads, before publication.
    for root, key in ((process, 'process_manifest_sha256'), (network, 'network_manifest_sha256')):
        marker = store._read(root / 'SHA256SUMS')
        if _sha(marker) != source[key] or marker != _manifest(root, store.trusted_uid):
            raise ValueError('network attribution source changed during derivation')
    return outputs, report


def materialize_network_attribution(*, store: ControllerCaptureStore, process_capture: Path,
        process_manifest_sha256: str, network_capture: Path, network_manifest_sha256: str,
        runtime_sha256: str, destination: Path) -> dict:
    """Publish a new source-replayed attribution package; never edit capture bytes."""
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    store._directory(destination.parent)
    source = {'schema_version': INPUT, 'producer_runtime_sha256': store.runtime_sha256,
        'runtime_sha256': runtime_sha256, 'process_capture': str(process_capture),
        'process_manifest_sha256': process_manifest_sha256, 'network_capture': str(network_capture),
        'network_manifest_sha256': network_manifest_sha256}
    outputs, report = _derive(store, source, runtime_sha256)
    destination.mkdir(mode=0o700)
    for name, payload in sorted(outputs.items()):
        store._write(destination / name, payload)
    marker = _manifest(destination, store.trusted_uid)
    store._write(destination / 'SHA256SUMS', marker)
    store._sync_directories(destination, destination.parent)
    return {**report, 'manifest_sha256': _sha(marker)}


def verify_network_attribution(*, store: ControllerCaptureStore, directory: Path,
        expected_manifest_sha256: str, runtime_sha256: str) -> dict:
    """Recompute every operation and binding from the original native sources."""
    _digest(expected_manifest_sha256)
    store._directory(directory)
    if {path.name for path in directory.iterdir()} != _FILES | {'SHA256SUMS'}:
        raise ValueError('network attribution package members disagree')
    marker = store._read(directory / 'SHA256SUMS')
    if _sha(marker) != expected_manifest_sha256 or marker != _manifest(directory, store.trusted_uid):
        raise ValueError('network attribution manifest disagrees')
    source_payload = store._read(directory / 'source-binding.json')
    source = json.loads(source_payload)
    if _canonical(source) != source_payload:
        raise ValueError('network attribution source is not canonical')
    outputs, report = _derive(store, source, runtime_sha256)
    if any(read_stream(directory / name, 'network attribution replay', allow_empty=True) != value
           for name, value in outputs.items()) or marker != _manifest(directory, store.trusted_uid):
        raise ValueError('network attribution semantic replay disagrees')
    return {**report, 'manifest_sha256': expected_manifest_sha256}
