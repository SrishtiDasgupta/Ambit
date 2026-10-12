"""Independent fail-closed validation for network qualification evidence."""

from __future__ import annotations

from collections import Counter

from .schemas.network_sensor_qualification import (
    NetworkQualificationCell,
    NetworkQualificationDnsTruth,
    NetworkQualificationDisposition,
    NetworkQualificationProfile,
    NetworkQualificationResult,
    NetworkQualificationSocketTruth,
    NetworkQualificationWorkloadResult,
)
from .schemas.network_sensor_records import (
    NetworkSensorContext,
    NetworkSensorHealth,
    NetworkNameResolutionEvent,
    NetworkSensorRecord,
    NetworkSensorStatus,
    NetworkSocketEvent,
)
from .storage.jsonl_network_sensor_records import (
    NetworkSensorStreamValidationError,
    validate_network_sensor_stream,
)


def _truth_key(value: NetworkQualificationSocketTruth) -> tuple[object, ...]:
    return (
        value.cgroup_id,
        value.network_namespace_inode,
        value.pid,
        value.tgid,
        value.socket_fd,
        value.socket_cookie,
        value.operation,
        value.outcome,
        value.result_code,
        value.local_endpoint,
        value.remote_endpoint,
        value.bytes_transferred,
    )


def _event_key(value: NetworkSocketEvent) -> tuple[object, ...]:
    return (
        value.common.cgroup_id,
        value.common.network_namespace_inode,
        value.common.pid,
        value.common.tgid,
        value.socket_fd,
        value.socket_cookie,
        value.operation,
        value.outcome,
        value.errno,
        value.local_endpoint,
        value.remote_endpoint,
        value.bytes_transferred,
    )


def _dns_truth_key(value: NetworkQualificationDnsTruth) -> tuple[object, ...]:
    return (
        value.cgroup_id,
        value.network_namespace_inode,
        value.pid,
        value.tgid,
        value.query_name,
        value.outcome,
        value.resolver_code,
        value.answers,
        value.query_truncated,
        value.answers_truncated,
    )


def _dns_event_key(value: NetworkNameResolutionEvent) -> tuple[object, ...]:
    return (
        value.common.cgroup_id,
        value.common.network_namespace_inode,
        value.common.pid,
        value.common.tgid,
        value.query_name,
        value.outcome,
        value.resolver_code,
        value.answers,
        value.query_truncated,
        value.answers_truncated,
    )


def validate_network_qualification_cell(
    cell: NetworkQualificationCell,
    records: tuple[NetworkSensorRecord, ...],
    workload: NetworkQualificationWorkloadResult | None,
) -> NetworkQualificationResult:
    """Compare immutable sensor evidence with independent workload truth."""

    try:
        validated = validate_network_sensor_stream(records)
    except (NetworkSensorStreamValidationError, TypeError, ValueError):
        return NetworkQualificationResult(
            cell.cell_id,
            cell.profile,
            NetworkQualificationDisposition.UNQUALIFIED,
            None,
            None,
            ("stream-structure-invalid",),
        )
    context = validated[0]
    terminal = validated[-1]
    assert isinstance(context, NetworkSensorContext)
    assert isinstance(terminal, NetworkSensorHealth)
    sensor_events = validated[2:-1]
    socket_events = tuple(
        item for item in sensor_events if isinstance(item, NetworkSocketEvent)
    )
    dns_events = tuple(
        item for item in sensor_events if isinstance(item, NetworkNameResolutionEvent)
    )
    failures: set[str] = set()
    if len(socket_events) + len(dns_events) != len(sensor_events):
        failures.add("unexpected-record-type")
    if context.scope_match is not cell.scope_match:
        failures.add("scope-mode-mismatch")
    if context.ring_buffer_capacity_bytes != cell.ring_capacity_bytes:
        failures.add("ring-capacity-mismatch")
    if context.drain_interval_microseconds != cell.drain_interval_microseconds:
        failures.add("drain-interval-mismatch")

    if cell.profile is NetworkQualificationProfile.INTERRUPTED_INFLIGHT:
        if workload is not None:
            failures.add("interrupted-workload-unexpectedly-completed")
        if terminal.status is not NetworkSensorStatus.FAILED or terminal.pending_socket_operations < 1:
            failures.add("inflight-interruption-not-observed")
    elif workload is None:
        failures.add("workload-result-missing")
    else:
        if workload.profile is not cell.profile:
            failures.add("workload-profile-mismatch")
        if workload.attempts != cell.expected_attempts:
            failures.add("workload-attempt-count-mismatch")
        if workload.completed != workload.attempts or workload.mismatched:
            failures.add("workload-incomplete")

        if cell.profile is NetworkQualificationProfile.LOSS_SENTINEL:
            if terminal.status is not NetworkSensorStatus.FAILED:
                failures.add("loss-not-detected")
            if terminal.ring_reservation_failures < 1:
                failures.add("ring-loss-not-observed")
            if terminal.socket_entries_observed != cell.expected_attempts:
                failures.add("kernel-attempt-count-mismatch")
        elif cell.profile is NetworkQualificationProfile.OUTSIDE_SCOPE:
            if terminal.status is not NetworkSensorStatus.STOPPED:
                failures.add("terminal-health-not-clean")
            if sensor_events:
                failures.add("outside-scope-event-observed")
        elif cell.profile in {
            NetworkQualificationProfile.DNS_SUCCESS,
            NetworkQualificationProfile.DNS_NO_ANSWER,
            NetworkQualificationProfile.DNS_FAILURE,
        }:
            if terminal.status is not NetworkSensorStatus.STOPPED:
                failures.add("terminal-health-not-clean")
            if socket_events:
                failures.add("unexpected-record-type")
            if Counter(map(_dns_event_key, dns_events)) != Counter(
                map(_dns_truth_key, workload.dns_truth)
            ):
                failures.add("workload-truth-mismatch")
        else:
            if terminal.status is not NetworkSensorStatus.STOPPED:
                failures.add("terminal-health-not-clean")
            if cell.profile not in {
                NetworkQualificationProfile.CONNECT_IPV4_TCP_SUCCESS,
            }:
                failures.add("profile-semantics-unimplemented")
            if dns_events:
                failures.add("unexpected-record-type")
            if Counter(map(_event_key, socket_events)) != Counter(
                map(_truth_key, workload.socket_truth)
            ):
                failures.add("workload-truth-mismatch")

    disposition = (
        NetworkQualificationDisposition.PASS
        if not failures
        else NetworkQualificationDisposition.FAIL
    )
    return NetworkQualificationResult(
        cell.cell_id,
        cell.profile,
        disposition,
        len(sensor_events),
        terminal.status.value,
        tuple(sorted(failures)),
    )
