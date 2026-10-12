"""Independent fail-closed validation for network qualification evidence."""

from __future__ import annotations

from collections import Counter
import errno

from .schemas.network_sensor_qualification import (
    NetworkQualificationCell,
    NetworkQualificationDnsTruth,
    NetworkQualificationDisposition,
    NetworkQualificationProfile,
    NetworkQualificationResult,
    NetworkQualificationSocketTruth,
    NetworkQualificationTopologyEvidence,
    NetworkQualificationWorkloadResult,
)
from .schemas.network_sensor_records import (
    NetworkAddressFamily,
    NetworkOperation,
    NetworkOperationOutcome,
    NetworkSensorContext,
    NetworkSensorHealth,
    NetworkNameResolutionEvent,
    NetworkSensorRecord,
    NetworkSensorStatus,
    NetworkSocketEvent,
    NetworkTransport,
    NetworkUnixAddressType,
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


_CONNECT_PROFILES = {
    NetworkQualificationProfile.CONNECT_IPV4_TCP_SUCCESS,
    NetworkQualificationProfile.CONNECT_IPV4_TCP_REFUSED,
    NetworkQualificationProfile.CONNECT_IPV4_TCP_UNREACHABLE,
    NetworkQualificationProfile.CONNECT_IPV6_TCP_SUCCESS,
    NetworkQualificationProfile.CONNECT_IPV6_TCP_REFUSED,
    NetworkQualificationProfile.CONNECT_UNIX_PATHNAME_STREAM_SUCCESS,
    NetworkQualificationProfile.CONNECT_UNIX_ABSTRACT_STREAM_SUCCESS,
    NetworkQualificationProfile.DESCENDANT_SCOPE,
    NetworkQualificationProfile.OUTSIDE_SCOPE,
    NetworkQualificationProfile.CONCURRENT_SOCKETS,
    NetworkQualificationProfile.RAPID_SOCKET_CHURN,
    NetworkQualificationProfile.FD_REUSE,
    NetworkQualificationProfile.APPTAINER_NETWORK_NAMESPACE,
    NetworkQualificationProfile.LOSS_SENTINEL,
}

_BIND_PROFILES = {
    NetworkQualificationProfile.BIND_IPV4_TCP_SUCCESS,
    NetworkQualificationProfile.BIND_IPV6_TCP_SUCCESS,
    NetworkQualificationProfile.BIND_UNIX_PATHNAME_SUCCESS,
}

_LISTEN_ACCEPT_PROFILES = {
    NetworkQualificationProfile.LISTEN_ACCEPT_IPV4_TCP_SUCCESS,
    NetworkQualificationProfile.LISTEN_ACCEPT_IPV6_TCP_SUCCESS,
    NetworkQualificationProfile.LISTEN_ACCEPT_UNIX_PATHNAME_SUCCESS,
}

_TRANSFER_PROFILES = {
    NetworkQualificationProfile.TRANSFER_IPV4_UDP,
    NetworkQualificationProfile.TRANSFER_IPV6_UDP,
    NetworkQualificationProfile.TRANSFER_UNIX_DATAGRAM_PATHNAME,
    NetworkQualificationProfile.TRANSFER_UNIX_DATAGRAM_ABSTRACT,
    NetworkQualificationProfile.TRANSFER_UNIX_DATAGRAM_UNNAMED,
}

_DNS_PROFILES = {
    NetworkQualificationProfile.DNS_SUCCESS,
    NetworkQualificationProfile.DNS_NO_ANSWER,
    NetworkQualificationProfile.DNS_FAILURE,
}

_SOCKET_PROFILES = (
    _CONNECT_PROFILES
    | _BIND_PROFILES
    | _LISTEN_ACCEPT_PROFILES
    | _TRANSFER_PROFILES
    | {
        NetworkQualificationProfile.SHUTDOWN_IPV4_TCP,
        NetworkQualificationProfile.PERMISSION_DENIED,
        NetworkQualificationProfile.UNIX_ADDRESS_TRUNCATION,
    }
)


def _expected_protocol(
    profile: NetworkQualificationProfile,
) -> tuple[
    NetworkAddressFamily,
    NetworkTransport,
    NetworkUnixAddressType | None,
] | None:
    if profile in {
        NetworkQualificationProfile.CONNECT_IPV6_TCP_SUCCESS,
        NetworkQualificationProfile.CONNECT_IPV6_TCP_REFUSED,
        NetworkQualificationProfile.BIND_IPV6_TCP_SUCCESS,
        NetworkQualificationProfile.LISTEN_ACCEPT_IPV6_TCP_SUCCESS,
    }:
        return NetworkAddressFamily.IPV6, NetworkTransport.TCP, None
    if profile is NetworkQualificationProfile.TRANSFER_IPV6_UDP:
        return NetworkAddressFamily.IPV6, NetworkTransport.UDP, None
    unix_stream = {
        NetworkQualificationProfile.CONNECT_UNIX_PATHNAME_STREAM_SUCCESS:
            NetworkUnixAddressType.PATHNAME,
        NetworkQualificationProfile.CONNECT_UNIX_ABSTRACT_STREAM_SUCCESS:
            NetworkUnixAddressType.ABSTRACT,
        NetworkQualificationProfile.BIND_UNIX_PATHNAME_SUCCESS:
            NetworkUnixAddressType.PATHNAME,
        NetworkQualificationProfile.LISTEN_ACCEPT_UNIX_PATHNAME_SUCCESS:
            NetworkUnixAddressType.PATHNAME,
        NetworkQualificationProfile.UNIX_ADDRESS_TRUNCATION:
            NetworkUnixAddressType.PATHNAME,
    }
    if profile in unix_stream:
        return (
            NetworkAddressFamily.UNIX,
            NetworkTransport.UNIX_STREAM,
            unix_stream[profile],
        )
    unix_datagram = {
        NetworkQualificationProfile.TRANSFER_UNIX_DATAGRAM_PATHNAME:
            NetworkUnixAddressType.PATHNAME,
        NetworkQualificationProfile.TRANSFER_UNIX_DATAGRAM_ABSTRACT:
            NetworkUnixAddressType.ABSTRACT,
        NetworkQualificationProfile.TRANSFER_UNIX_DATAGRAM_UNNAMED:
            NetworkUnixAddressType.UNNAMED,
    }
    if profile in unix_datagram:
        return (
            NetworkAddressFamily.UNIX,
            NetworkTransport.UNIX_DATAGRAM,
            unix_datagram[profile],
        )
    if profile in _TRANSFER_PROFILES:
        return NetworkAddressFamily.IPV4, NetworkTransport.UDP, None
    if profile in _CONNECT_PROFILES | _BIND_PROFILES | _LISTEN_ACCEPT_PROFILES | {
        NetworkQualificationProfile.SHUTDOWN_IPV4_TCP,
        NetworkQualificationProfile.PERMISSION_DENIED,
    }:
        return NetworkAddressFamily.IPV4, NetworkTransport.TCP, None
    return None


def _profile_operations(
    cell: NetworkQualificationCell,
    truth: tuple[NetworkQualificationSocketTruth, ...],
    failures: set[str],
) -> None:
    counts = Counter(item.operation for item in truth)
    if cell.profile in _CONNECT_PROFILES | {
        NetworkQualificationProfile.PERMISSION_DENIED,
        NetworkQualificationProfile.UNIX_ADDRESS_TRUNCATION,
    }:
        expected = Counter({NetworkOperation.CONNECT: cell.expected_attempts})
    elif cell.profile in _BIND_PROFILES:
        expected = Counter({NetworkOperation.BIND: cell.expected_attempts})
    elif cell.profile in _LISTEN_ACCEPT_PROFILES:
        expected = Counter(
            {
                NetworkOperation.BIND: 1,
                NetworkOperation.LISTEN: 1,
                NetworkOperation.ACCEPT: 1,
            }
        )
    elif cell.profile in _TRANSFER_PROFILES:
        expected = Counter(
            {
                NetworkOperation.BIND: 1,
                NetworkOperation.SEND: 1,
                NetworkOperation.RECEIVE: 1,
            }
        )
    elif cell.profile is NetworkQualificationProfile.SHUTDOWN_IPV4_TCP:
        expected = Counter(
            {NetworkOperation.CONNECT: 1, NetworkOperation.SHUTDOWN: 1}
        )
    else:
        return
    if counts != expected:
        failures.add("profile-operation-mismatch")


def _profile_endpoints(
    profile: NetworkQualificationProfile,
    truth: tuple[NetworkQualificationSocketTruth, ...],
    failures: set[str],
) -> None:
    expected = _expected_protocol(profile)
    if expected is None:
        return
    family, transport, unix_type = expected
    endpoints = tuple(
        endpoint
        for item in truth
        for endpoint in (item.local_endpoint, item.remote_endpoint)
        if endpoint is not None
    )
    if not endpoints or any(
        endpoint.family is not family or endpoint.transport is not transport
        for endpoint in endpoints
    ):
        failures.add("profile-endpoint-mismatch")
        return
    if unix_type is not None:
        allowed_types = {unix_type, NetworkUnixAddressType.UNNAMED}
        if not any(endpoint.unix_address_type is unix_type for endpoint in endpoints) or any(
            endpoint.unix_address_type not in allowed_types for endpoint in endpoints
        ):
            failures.add("profile-endpoint-mismatch")


def _profile_outcomes(
    profile: NetworkQualificationProfile,
    truth: tuple[NetworkQualificationSocketTruth, ...],
    failures: set[str],
) -> None:
    if profile is NetworkQualificationProfile.PERMISSION_DENIED:
        if any(
            item.outcome is not NetworkOperationOutcome.DENIED
            or item.result_code not in {errno.EPERM, errno.EACCES}
            for item in truth
        ):
            failures.add("profile-outcome-mismatch")
        return
    if profile in {
        NetworkQualificationProfile.CONNECT_IPV4_TCP_REFUSED,
        NetworkQualificationProfile.CONNECT_IPV6_TCP_REFUSED,
    }:
        if any(
            item.outcome is not NetworkOperationOutcome.FAILED
            or item.result_code != errno.ECONNREFUSED
            for item in truth
        ):
            failures.add("profile-outcome-mismatch")
        return
    if profile is NetworkQualificationProfile.CONNECT_IPV4_TCP_UNREACHABLE:
        if any(
            item.outcome is not NetworkOperationOutcome.FAILED
            or item.result_code not in {errno.ENETUNREACH, errno.EHOSTUNREACH}
            for item in truth
        ):
            failures.add("profile-outcome-mismatch")
        return
    if any(item.outcome is not NetworkOperationOutcome.SUCCEEDED for item in truth):
        failures.add("profile-outcome-mismatch")


def _profile_identity_and_scope(
    cell: NetworkQualificationCell,
    context: NetworkSensorContext,
    truth: tuple[NetworkQualificationSocketTruth, ...],
    failures: set[str],
) -> None:
    cgroups = {item.cgroup_id for item in truth}
    if cell.profile in {
        NetworkQualificationProfile.DESCENDANT_SCOPE,
        NetworkQualificationProfile.OUTSIDE_SCOPE,
    }:
        if context.target_cgroup_id in cgroups:
            failures.add("profile-scope-mismatch")
    elif cgroups != {context.target_cgroup_id}:
        failures.add("profile-scope-mismatch")

    cookies = [item.socket_cookie for item in truth]
    descriptors = [item.socket_fd for item in truth]
    if cell.profile in {
        NetworkQualificationProfile.CONCURRENT_SOCKETS,
        NetworkQualificationProfile.RAPID_SOCKET_CHURN,
        NetworkQualificationProfile.FD_REUSE,
    } and len(set(cookies)) != cell.expected_attempts:
        failures.add("profile-socket-identity-mismatch")
    if cell.profile is NetworkQualificationProfile.CONCURRENT_SOCKETS and len(
        set(descriptors)
    ) != cell.expected_attempts:
        failures.add("profile-socket-identity-mismatch")
    if cell.profile is NetworkQualificationProfile.FD_REUSE and len(
        set(descriptors)
    ) >= len(descriptors):
        failures.add("profile-socket-identity-mismatch")
    if len({item.network_namespace_inode for item in truth}) != 1:
        failures.add("profile-network-namespace-mismatch")


def _validate_socket_profile(
    cell: NetworkQualificationCell,
    context: NetworkSensorContext,
    workload: NetworkQualificationWorkloadResult,
    topology: NetworkQualificationTopologyEvidence,
) -> set[str]:
    failures: set[str] = set()
    if cell.profile not in _SOCKET_PROFILES:
        failures.add("profile-semantics-unimplemented")
        return failures
    truth = workload.socket_truth
    _profile_operations(cell, truth, failures)
    _profile_endpoints(cell.profile, truth, failures)
    _profile_outcomes(cell.profile, truth, failures)
    _profile_identity_and_scope(cell, context, truth, failures)
    if any(
        item.cgroup_id != topology.workload_cgroup_id
        or item.network_namespace_inode
        != topology.workload_network_namespace_inode
        for item in truth
    ):
        failures.add("topology-workload-identity-mismatch")
    if cell.profile in _TRANSFER_PROFILES and any(
        item.operation in {NetworkOperation.SEND, NetworkOperation.RECEIVE}
        and (item.bytes_transferred is None or item.bytes_transferred < 1)
        for item in truth
    ):
        failures.add("profile-transfer-mismatch")
    if cell.profile is NetworkQualificationProfile.UNIX_ADDRESS_TRUNCATION:
        if not any(
            endpoint is not None and endpoint.truncated
            for item in truth
            for endpoint in (item.local_endpoint, item.remote_endpoint)
        ):
            failures.add("profile-truncation-mismatch")
    return failures


def _validate_dns_profile(
    cell: NetworkQualificationCell,
    context: NetworkSensorContext,
    workload: NetworkQualificationWorkloadResult,
    topology: NetworkQualificationTopologyEvidence,
) -> set[str]:
    failures: set[str] = set()
    truth = workload.dns_truth
    if {item.cgroup_id for item in truth} != {context.target_cgroup_id}:
        failures.add("profile-scope-mismatch")
    if len({item.network_namespace_inode for item in truth}) != 1:
        failures.add("profile-network-namespace-mismatch")
    if any(
        item.cgroup_id != topology.workload_cgroup_id
        or item.network_namespace_inode
        != topology.workload_network_namespace_inode
        for item in truth
    ):
        failures.add("topology-workload-identity-mismatch")
    if cell.profile is NetworkQualificationProfile.DNS_FAILURE:
        if any(
            item.outcome is not NetworkOperationOutcome.FAILED or item.answers
            for item in truth
        ):
            failures.add("profile-dns-outcome-mismatch")
    else:
        if any(item.outcome is not NetworkOperationOutcome.SUCCEEDED for item in truth):
            failures.add("profile-dns-outcome-mismatch")
        answers_expected = cell.profile is NetworkQualificationProfile.DNS_SUCCESS
        if any(bool(item.answers) is not answers_expected for item in truth):
            failures.add("profile-dns-answer-mismatch")
    return failures


def validate_network_qualification_cell(
    cell: NetworkQualificationCell,
    records: tuple[NetworkSensorRecord, ...],
    workload: NetworkQualificationWorkloadResult | None,
    topology: NetworkQualificationTopologyEvidence | None = None,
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

    if topology is None:
        failures.add("topology-evidence-missing")
    elif not isinstance(topology, NetworkQualificationTopologyEvidence):
        failures.add("topology-evidence-invalid")
    elif (
        topology.cell_id != cell.cell_id
        or topology.profile is not cell.profile
        or topology.target_cgroup_id != context.target_cgroup_id
        or topology.target_cgroup_path != context.target_cgroup_path
    ):
        failures.add("topology-context-mismatch")

    if cell.profile is NetworkQualificationProfile.INTERRUPTED_INFLIGHT:
        if workload is not None:
            failures.add("interrupted-workload-unexpectedly-completed")
        if (
            terminal.status is not NetworkSensorStatus.FAILED
            or terminal.pending_socket_operations < 1
        ):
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
        if isinstance(topology, NetworkQualificationTopologyEvidence):
            if cell.profile in _DNS_PROFILES:
                failures.update(
                    _validate_dns_profile(cell, context, workload, topology)
                )
            else:
                failures.update(
                    _validate_socket_profile(cell, context, workload, topology)
                )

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
        elif cell.profile in _DNS_PROFILES:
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
