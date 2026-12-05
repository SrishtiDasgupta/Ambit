"""Native source semantics for custody-verified, reconstructed capture bytes.

This is a bounded in-memory audit adapter around existing native validators.
Callers establish immutable input custody first. This module neither attributes
events to workflows nor proves that a source saw every platform operation.
"""
from __future__ import annotations

from dataclasses import asdict
from collections.abc import Mapping
import json

from .filesystem_sensor_capture import build_filesystem_sensor_stream_from_bytes
from .network_channel_capture import NetworkChannelComponentRole
from .network_channel_dynamic_capture import DynamicNetworkComponent
from .schemas.process_sensor_records import ProcessSensorContext, ProcessLifecycleEvent
from .schemas.trusted_successful_exec import (
    TRUSTED_SUCCESSFUL_EXEC_SCHEMA_E1, TRUSTED_SUCCESSFUL_EXEC_SCHEMA_V02,
    TrustedSuccessfulExecContext, TrustedSuccessfulExecObservation,
)
from .schemas.filesystem_sensor_records import (
    FilesystemSensorContext, FilesystemOperationEvent, FilesystemPathResolution, FilesystemOperationOutcome,
)
from .storage.jsonl_process_sensor_records import decode_process_sensor_stream
from .storage.json_trusted_successful_exec import decode_successful_exec_with_stdout
from .storage.jsonl_filesystem_sensor_records import decode_filesystem_sensor_record, validate_filesystem_sensor_stream
from .storage.jsonl_network_sensor_records import decode_network_sensor_record
from .slurm_observer_capture import (
    CONTINUOUS_PROFILE, CONTINUOUS_SCHEMA, _NETWORK, _canonical,
    _replay_network_sources, capture_channels, decode_capture_profile, source_capture_scope,
)


def _context(context: object, profile: dict, binding: dict, channel: str) -> None:
    target_path, target_id = source_capture_scope(profile, binding, channel)
    if (context.node_name != binding['source_host'] or context.boot_id != binding['boot_id']
            or context.cluster_name != profile['cluster_name'] or context.collector_euid != 0
            or context.collector_pid != binding['collector_pids'][channel]
            or context.sensor_binary_sha256 != profile[channel + '_collector_sha256']
            or context.target_cgroup_id != target_id
            or context.target_cgroup_path != target_path
            or context.scope_match.value != 'target_and_descendants'
            or context.started_boot_ns > binding['collectors_ready_boottime_ns']):
        raise ValueError('native source context disagrees with capture binding')


def audit_native_sources(profile: dict, binding: dict, terminal: dict,
                         payloads: Mapping[str, bytes]) -> dict:
    """Replay all six sources independently; retain loss separately from validity.

    Inputs must already be custody verified. No file access or publication occurs.
    Existing decoders materialize streams; large captures need bounded analysis
    provisioning rather than treating this adapter as an unbounded streaming API.
    """
    profile = decode_capture_profile(_canonical(profile))
    from .observer_capture_storage import verify_filesystem_output_evidence
    queue_health = verify_filesystem_output_evidence(profile, terminal, payloads)
    if (profile['schema_version'] != CONTINUOUS_PROFILE
            or binding.get('schema_version') != CONTINUOUS_SCHEMA
            or terminal.get('schema_version') != CONTINUOUS_SCHEMA
            or any(terminal.get(key) != binding.get(key) for key in ('session_id', 'source_host', 'boot_id'))
            or binding.get('capture_cgroup') != profile['capture_cgroup']
            or terminal.get('setup_ready') is not True
            or terminal.get('measurement_complete') is not False
            or type(terminal.get('capture_stopped_boottime_ns')) is not int
            or terminal['capture_stopped_boottime_ns'] < binding['collectors_ready_boottime_ns']):
        raise ValueError('continuous source audit capture binding disagrees')
    reports = {}

    def finish(channel: str, health: object, count: int) -> dict:
        code = terminal['collector_exit_codes'].get(channel)
        if type(code) is not int:
            raise ValueError('native collector closure status is missing')
        losses = ('ring_reservation_failures', 'abi_records_rejected', 'userspace_write_failures',
                  'identity_read_failures', 'runtime_failures', 'pending_misses', 'pending_update_failures',
                  'stdout_dropped')
        clean = (health.status.value == 'stopped' and code == 0
                 and health.error_code is None
                 and not any(getattr(health, name, 0) for name in losses)
                 and channel not in terminal['collector_failures'])
        return dict(status='clean' if clean else 'incomplete', event_count=count,
                    health=asdict(health), collector_exit_code=code)

    for channel in ('process', 'success', 'filesystem'):
        try:
            if channel == 'process':
                records = decode_process_sensor_stream(payloads['process/events.jsonl'])
                context = records[0]
                if not isinstance(context, ProcessSensorContext):
                    raise ValueError('missing native process context')
                _context(context, profile, binding, channel)
            elif channel == 'success':
                records = decode_successful_exec_with_stdout(payloads['success/events.jsonl'])
                context = records[0]
                if (not isinstance(context, TrustedSuccessfulExecContext)
                        or context.source_host != binding['source_host'] or context.boot_id != binding['boot_id']
                        or context.run_id != binding['session_id']
                        or context.producer_instance_id != binding['producer_instance_id']
                        or context.target_cgroup_id != binding['target_cgroup_id']
                        or context.target_cgroup_path != profile['capture_cgroup']
                        or context.scope_match != 'target_and_descendants'):
                    raise ValueError('native successful-exec context disagrees')
            else:
                if binding.get('filesystem_platform_source') != 'live-linux':
                    raise ValueError('filesystem context lacks native platform provenance')
                context = decode_filesystem_sensor_record(payloads['filesystem/context.jsonl'])
                if not isinstance(context, FilesystemSensorContext):
                    raise ValueError('missing native filesystem context')
                _context(context, profile, binding, channel)
                from .slurm_observer_capture import filesystem_ring_capacity
                if context.ring_buffer_capacity_bytes != filesystem_ring_capacity(profile):
                    raise ValueError('native filesystem ring capacity disagrees with selected profile')
                if context.sensor_instance_id != binding['filesystem_sensor_instance_id']:
                    raise ValueError('native filesystem producer identity disagrees')
                records = build_filesystem_sensor_stream_from_bytes(
                    payloads['filesystem/filesystem.raw'], payloads['filesystem/collector-terminal.json'], context)
                records = validate_filesystem_sensor_stream(records)
            # Intermediate health reports must never inflate operation counts.
            event_types = {'success': TrustedSuccessfulExecObservation, 'process': ProcessLifecycleEvent,
                           'filesystem': FilesystemOperationEvent}
            count = sum(isinstance(item, event_types[channel]) for item in records)
            for item in records[1:]:
                common = getattr(item, 'common', None)
                clock = getattr(common, 'boot_ns', getattr(item, 'boot_ns', None))
                if clock is not None and clock > terminal['capture_stopped_boottime_ns']:
                    raise ValueError('native record exceeds capture interval')
            reports[channel] = finish(channel, records[-1], count)
            if channel == 'filesystem':
                missing_objects = missing_resources = successful_unresolved = 0
                for event in records:
                    if not isinstance(event, FilesystemOperationEvent):
                        continue
                    absent = any(ref.object_identity is None for ref in event.references)
                    unknown = any(ref.object_identity is None and
                        ref.path.resolution is FilesystemPathResolution.UNAVAILABLE for ref in event.references)
                    missing_objects += int(absent)
                    missing_resources += int(unknown)
                    successful_unresolved += int(unknown and event.outcome is FilesystemOperationOutcome.SUCCEEDED)
                reports[channel].update(object_identity_unavailable_count=missing_objects,
                    path_and_object_unavailable_count=missing_resources,
                    successful_unresolved_resource_count=successful_unresolved,
                    resource_identity_complete=missing_objects == 0)
            if channel == 'success':
                health = records[-1]
                reports[channel]['arguments_complete'] = (
                    context.schema_version in {TRUSTED_SUCCESSFUL_EXEC_SCHEMA_V02, TRUSTED_SUCCESSFUL_EXEC_SCHEMA_E1}
                    and health.argv_read_failures == 0 and health.argv_truncations == 0)
                if context.schema_version == TRUSTED_SUCCESSFUL_EXEC_SCHEMA_E1:
                    reports[channel]['stdout_event_count'] = health.stdout_captured
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            reports[channel] = dict(status='invalid', error=str(exc))
    channels = capture_channels(profile)
    network_channels = {channel: role for channel, (role, _) in _NETWORK.items() if channel in channels}
    if network_channels:
        try:
            components = tuple(DynamicNetworkComponent(NetworkChannelComponentRole(role),
                decode_network_sensor_record(payloads[channel + '/context.jsonl']),
                payloads[channel + '/events.raw'], payloads[channel + '/terminal.json'])
                for channel, role in network_channels.items())
            network = _replay_network_sources(profile, binding, terminal, components,
                                               session_schema=CONTINUOUS_SCHEMA)
            for channel, role in network_channels.items():
                reports[channel] = dict(status='incomplete' if role in network['failed_roles'] else 'clean',
                    health=json.loads(payloads[channel + '/terminal.json']),
                    collector_exit_code=terminal['collector_exit_codes'][channel])
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            for channel in network_channels:
                reports[channel] = dict(status='invalid', error=str(exc))
    result = dict(schema_version='ambit.observer-source-health/v0.1', sources=reports,
        all_sources_replayed=all(item['status'] != 'invalid' for item in reports.values()),
        all_sources_clean=(not terminal.get('errors') and not terminal.get('budget_exceeded', False)
                           and all(item['status'] == 'clean' for item in reports.values())),
        platform_qualified=False, measurement_complete=False, full_workflow_qualified=False,
        workflow_attribution='not-established')
    if 'source_selection' in profile:
        if (set(binding['collector_pids']) != set(channels) or set(terminal['collector_exit_codes']) != set(channels)
                or set(reports) != set(channels)):
            raise ValueError('selected observer source lifecycle inventory disagrees')
        result.update(source_selection=profile['source_selection'], enabled_sources=list(channels),
                      disabled_sources=[channel for channel in _NETWORK if channel not in channels])
    if queue_health is not None:
        result['filesystem_output_health'] = queue_health
        if not queue_health['clean']:
            result['all_sources_clean'] = False
    return result
