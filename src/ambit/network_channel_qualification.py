"""Independent semantic validation for the combined production network cell."""

from __future__ import annotations

import enum
import json
from dataclasses import dataclass

from .network_channel_runtime import NetworkChannelDnsSubject
from .schemas.network_sensor_records import (
    NetworkAddressFamily,
    NetworkNameResolutionEvent,
    NetworkOperation,
    NetworkOperationOutcome,
    NetworkSensorContext,
    NetworkSensorHealth,
    NetworkSensorRecord,
    NetworkSensorStatus,
    NetworkSocketEvent,
    NetworkTransport,
)
from .storage.jsonl_network_sensor_records import validate_network_sensor_stream


NETWORK_CHANNEL_QUALIFICATION_WORKLOAD_SCHEMA_V01 = (
    "ambit.network-channel-qualification-workload/v0.1"
)
NETWORK_CHANNEL_QUALIFICATION_RESULT_SCHEMA_V01 = (
    "ambit.network-channel-qualification-result/v0.1"
)
_QUERY_NAME = b"production.ambit.test"
_ANSWER = b"127.0.0.1"


class NetworkChannelQualificationError(ValueError):
    """Raised when workload truth or combined channel evidence is invalid."""


class NetworkChannelQualificationDisposition(str, enum.Enum):
    PASS = "pass"
    FAIL = "fail"


@dataclass(frozen=True)
class NetworkChannelQualificationWorkload:
    cgroup_id: int
    dns_bytes_received: int
    dns_bytes_sent: int
    dns_port: int
    dns_socket_cookie: int
    network_namespace_inode: int
    pid: int
    tcp_port: int
    tcp_socket_cookie: int
    tgid: int
    schema_version: str = NETWORK_CHANNEL_QUALIFICATION_WORKLOAD_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != NETWORK_CHANNEL_QUALIFICATION_WORKLOAD_SCHEMA_V01:
            raise NetworkChannelQualificationError("workload schema is unsupported")
        for field_name in (
            "cgroup_id",
            "dns_bytes_received",
            "dns_bytes_sent",
            "dns_port",
            "dns_socket_cookie",
            "network_namespace_inode",
            "pid",
            "tcp_port",
            "tcp_socket_cookie",
            "tgid",
        ):
            value = getattr(self, field_name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise NetworkChannelQualificationError(
                    f"workload {field_name} is invalid"
                )
        if self.dns_port > 65_535 or self.tcp_port > 65_535:
            raise NetworkChannelQualificationError("workload port is invalid")


@dataclass(frozen=True)
class NetworkChannelQualificationResult:
    disposition: NetworkChannelQualificationDisposition
    failures: tuple[str, ...]
    observed_events: int
    schema_version: str = NETWORK_CHANNEL_QUALIFICATION_RESULT_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != NETWORK_CHANNEL_QUALIFICATION_RESULT_SCHEMA_V01:
            raise NetworkChannelQualificationError("result schema is unsupported")
        if not isinstance(self.disposition, NetworkChannelQualificationDisposition):
            raise NetworkChannelQualificationError("result disposition is invalid")
        if not isinstance(self.failures, tuple) or any(
            not isinstance(item, str) or not item for item in self.failures
        ):
            raise NetworkChannelQualificationError("result failures are invalid")
        if (self.disposition is NetworkChannelQualificationDisposition.PASS) != (
            not self.failures
        ):
            raise NetworkChannelQualificationError(
                "result disposition and failures disagree"
            )
        if (
            isinstance(self.observed_events, bool)
            or not isinstance(self.observed_events, int)
            or self.observed_events < 0
        ):
            raise NetworkChannelQualificationError("observed event count is invalid")


def decode_network_channel_qualification_workload(
    payload: bytes,
) -> NetworkChannelQualificationWorkload:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise NetworkChannelQualificationError("workload truth is invalid") from exc
    fields = {
        "schema_version",
        "cgroup_id",
        "dns_bytes_received",
        "dns_bytes_sent",
        "dns_port",
        "dns_socket_cookie",
        "network_namespace_inode",
        "pid",
        "tcp_port",
        "tcp_socket_cookie",
        "tgid",
    }
    if not isinstance(value, dict) or set(value) != fields:
        raise NetworkChannelQualificationError("workload truth is invalid")
    canonical = (
        json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()
    if payload != canonical:
        raise NetworkChannelQualificationError("workload truth is not canonical")
    return NetworkChannelQualificationWorkload(**value)


def encode_network_channel_qualification_result(
    value: NetworkChannelQualificationResult,
) -> bytes:
    if not isinstance(value, NetworkChannelQualificationResult):
        raise TypeError("value must be NetworkChannelQualificationResult")
    return (
        json.dumps(
            {
                "schema_version": value.schema_version,
                "disposition": value.disposition.value,
                "failures": list(value.failures),
                "observed_events": value.observed_events,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode()


def _common_matches(
    event: NetworkSocketEvent | NetworkNameResolutionEvent,
    truth: NetworkChannelQualificationWorkload,
    subject: NetworkChannelDnsSubject,
) -> bool:
    common = event.common
    return (
        common.cgroup_id == truth.cgroup_id
        and common.network_namespace_inode
        == truth.network_namespace_inode
        == subject.network_namespace_inode
        and common.pid == truth.pid == subject.pid
        and common.tgid == truth.tgid == subject.tgid
        and common.uid == subject.uid
        and common.gid == subject.gid
        and common.comm == subject.comm.encode("ascii")
    )


def _endpoint(
    event: NetworkSocketEvent,
    *,
    transport: NetworkTransport,
    port: int,
) -> bool:
    remote = event.remote_endpoint
    return (
        remote is not None
        and remote.family is NetworkAddressFamily.IPV4
        and remote.transport is transport
        and remote.address == b"127.0.0.1"
        and remote.port == port
        and not remote.truncated
    )


def validate_network_channel_qualification(
    records: tuple[NetworkSensorRecord, ...],
    workload: NetworkChannelQualificationWorkload,
    subject: NetworkChannelDnsSubject,
) -> NetworkChannelQualificationResult:
    """Compare one clean combined stream to independently recorded workload truth."""

    try:
        stream = validate_network_sensor_stream(records, require_terminal=True)
    except ValueError as exc:
        raise NetworkChannelQualificationError("network stream is invalid") from exc
    if not isinstance(workload, NetworkChannelQualificationWorkload) or not isinstance(
        subject, NetworkChannelDnsSubject
    ):
        raise TypeError("qualification inputs have invalid types")
    context = stream[0]
    terminal = stream[-1]
    assert isinstance(context, NetworkSensorContext)
    assert isinstance(terminal, NetworkSensorHealth)
    events = stream[2:-1]
    failures: list[str] = []
    if context.target_cgroup_id != workload.cgroup_id:
        failures.append("context-cgroup-mismatch")
    if terminal.status is not NetworkSensorStatus.STOPPED:
        failures.append("terminal-not-clean")
    if len(events) != 5:
        failures.append("event-count-mismatch")
    if any(
        not _common_matches(event, workload, subject)
        for event in events
        if isinstance(event, (NetworkSocketEvent, NetworkNameResolutionEvent))
    ):
        failures.append("subject-identity-mismatch")
    sockets = [item for item in events if isinstance(item, NetworkSocketEvent)]
    names = [item for item in events if isinstance(item, NetworkNameResolutionEvent)]
    by_operation = {operation: [] for operation in NetworkOperation}
    for event in sockets:
        by_operation[event.operation].append(event)
    expected_operations = {
        NetworkOperation.SEND,
        NetworkOperation.RECEIVE,
        NetworkOperation.CONNECT,
        NetworkOperation.SHUTDOWN,
    }
    if any(
        len(by_operation[operation]) != (1 if operation in expected_operations else 0)
        for operation in NetworkOperation
    ):
        failures.append("socket-operation-set-mismatch")
    if any(event.outcome is not NetworkOperationOutcome.SUCCEEDED for event in sockets):
        failures.append("socket-outcome-mismatch")
    for operation, cookie, transport, port, byte_count in (
        (
            NetworkOperation.SEND,
            workload.dns_socket_cookie,
            NetworkTransport.UDP,
            workload.dns_port,
            workload.dns_bytes_sent,
        ),
        (
            NetworkOperation.RECEIVE,
            workload.dns_socket_cookie,
            NetworkTransport.UDP,
            workload.dns_port,
            workload.dns_bytes_received,
        ),
        (
            NetworkOperation.CONNECT,
            workload.tcp_socket_cookie,
            NetworkTransport.TCP,
            workload.tcp_port,
            None,
        ),
        (
            NetworkOperation.SHUTDOWN,
            workload.tcp_socket_cookie,
            NetworkTransport.TCP,
            workload.tcp_port,
            None,
        ),
    ):
        candidates = by_operation[operation]
        if len(candidates) == 1:
            event = candidates[0]
            if (
                event.socket_cookie != cookie
                or event.bytes_transferred != byte_count
                or not _endpoint(event, transport=transport, port=port)
            ):
                failures.append(f"{operation.value}-truth-mismatch")
    if len(names) != 1:
        failures.append("dns-event-count-mismatch")
    else:
        name = names[0]
        if (
            name.query_name != _QUERY_NAME
            or name.outcome is not NetworkOperationOutcome.SUCCEEDED
            or name.resolver_code != 0
            or len(name.answers) != 1
            or name.answers[0].family is not NetworkAddressFamily.IPV4
            or name.answers[0].address != _ANSWER
            or name.query_truncated
            or name.answers_truncated
        ):
            failures.append("dns-truth-mismatch")
    unique_failures = tuple(dict.fromkeys(failures))
    return NetworkChannelQualificationResult(
        NetworkChannelQualificationDisposition.PASS
        if not unique_failures
        else NetworkChannelQualificationDisposition.FAIL,
        unique_failures,
        len(events),
    )
