"""Raw semantic records for the AMBIT network-service sensor v0.2."""

from __future__ import annotations

import enum
import ipaddress
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Union


NETWORK_SENSOR_SCHEMA_V01 = "ambit.network-sensor/v0.1"
NETWORK_SENSOR_SCHEMA_V02 = "ambit.network-sensor/v0.2"
NETWORK_SENSOR_SCHEMA_V03 = "ambit.network-sensor/v0.3"
NETWORK_SENSOR_SCHEMA_V04 = "ambit.network-sensor/v0.4"
NETWORK_SENSOR_SCHEMA_V05 = "ambit.network-sensor/v0.5"
NETWORK_SENSOR_SCHEMA_V06 = "ambit.network-sensor/v0.6"
NETWORK_CAPTURE_CONTRACT_V01 = "ambit.network-capture/v0.1"
NETWORK_CAPTURE_CONTRACT_V02 = "ambit.network-capture/v0.2"

_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_MAX_U32 = (1 << 32) - 1
_MAX_U64 = (1 << 64) - 1
_MAX_COMM_BYTES = 16
_MAX_DNS_NAME_BYTES = 253
_MAX_UNIX_ADDRESS_BYTES = 108
_PERMISSION_ERRNOS = frozenset({1, 13})


class NetworkSensorRecordValidationError(ValueError):
    """Raised when a network observation is ambiguous or inconsistent."""


class NetworkSensorScopeType(str, enum.Enum):
    CGROUP_V2 = "cgroup_v2"


class NetworkSensorScopeMatch(str, enum.Enum):
    EXACT = "exact"
    TARGET_AND_DESCENDANTS = "target_and_descendants"


class NetworkSensorStatus(str, enum.Enum):
    STARTED = "started"
    COUNTER_SNAPSHOT = "counter-snapshot"
    STOPPED = "stopped"
    FAILED = "failed"


class NetworkAddressFamily(str, enum.Enum):
    IPV4 = "ipv4"
    IPV6 = "ipv6"
    UNIX = "unix"
    NETLINK = "netlink"


class NetworkTransport(str, enum.Enum):
    TCP = "tcp"
    UDP = "udp"
    UNIX_STREAM = "unix-stream"
    UNIX_DATAGRAM = "unix-datagram"
    UNIX_SEQPACKET = "unix-seqpacket"
    NETLINK_RAW = "netlink-raw"
    NETLINK_DATAGRAM = "netlink-datagram"


class NetworkUnixAddressType(str, enum.Enum):
    PATHNAME = "pathname"
    ABSTRACT = "abstract"
    UNNAMED = "unnamed"


class NetworkOperation(str, enum.Enum):
    BIND = "bind"
    LISTEN = "listen"
    CONNECT = "connect"
    DISCONNECT = "disconnect"
    ACCEPT = "accept"
    SEND = "send"
    RECEIVE = "receive"
    SHUTDOWN = "shutdown"


class NetworkOperationOutcome(str, enum.Enum):
    SUCCEEDED = "succeeded"
    DENIED = "denied"
    FAILED = "failed"


def _text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise NetworkSensorRecordValidationError(
            f"{field} must be canonical non-empty text"
        )
    return value


def _integer(
    value: object,
    field: str,
    minimum: int = 0,
    maximum: int | None = None,
) -> int:
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or value < minimum
        or (maximum is not None and value > maximum)
    ):
        raise NetworkSensorRecordValidationError(
            f"{field} must be an integer from {minimum}"
            + (f" through {maximum}" if maximum is not None else "")
        )
    return value


def _uuid(value: object, field: str) -> str:
    text = _text(value, field)
    try:
        parsed = uuid.UUID(text)
    except ValueError as exc:
        raise NetworkSensorRecordValidationError(
            f"{field} must be a canonical UUID"
        ) from exc
    if str(parsed) != text:
        raise NetworkSensorRecordValidationError(
            f"{field} must be a canonical UUID"
        )
    return text


def _digest(value: object, field: str) -> str:
    if not isinstance(value, str) or not _SHA256.fullmatch(value):
        raise NetworkSensorRecordValidationError(
            f"{field} must be a lowercase SHA-256 digest"
        )
    return value


def _cgroup_path(value: object) -> str:
    text = _text(value, "target_cgroup_path")
    if (
        text == "/"
        or not text.startswith("/")
        or text.endswith("/")
        or "//" in text
        or "\x00" in text
        or any(part in (".", "..") for part in text.split("/"))
    ):
        raise NetworkSensorRecordValidationError(
            "target_cgroup_path must be a canonical absolute non-root path"
        )
    return text


def _bytes(value: object, field: str, maximum: int, *, empty: bool = False) -> bytes:
    if (
        not isinstance(value, bytes)
        or (not empty and not value)
        or len(value) > maximum
    ):
        raise NetworkSensorRecordValidationError(
            f"{field} must be bytes with length "
            f"{'0' if empty else '1'} through {maximum}"
        )
    return value


def _ip_address(value: bytes, family: NetworkAddressFamily) -> None:
    try:
        text = value.decode("ascii")
        parsed = ipaddress.ip_address(text)
    except (UnicodeDecodeError, ValueError) as exc:
        raise NetworkSensorRecordValidationError(
            "IP address must be canonical ASCII"
        ) from exc
    expected = 4 if family is NetworkAddressFamily.IPV4 else 6
    if parsed.version != expected or parsed.compressed != text:
        raise NetworkSensorRecordValidationError("IP address must be canonical")


@dataclass(frozen=True)
class NetworkSensorContext:
    sensor_instance_id: str
    cluster_name: str
    node_name: str
    collector_pid: int
    collector_euid: int
    boot_id: str
    sensor_name: str
    sensor_version: str
    sensor_binary_sha256: str
    kernel_release: str
    btf_sha256: str
    capture_contract: str
    scope_type: NetworkSensorScopeType
    scope_match: NetworkSensorScopeMatch
    ring_buffer_capacity_bytes: int
    drain_interval_microseconds: int
    maximum_name_bytes: int
    maximum_unix_address_bytes: int
    target_cgroup_id: int
    target_cgroup_path: str
    started_at_utc: datetime
    started_boot_ns: int
    schema_version: str = NETWORK_SENSOR_SCHEMA_V02

    def __post_init__(self) -> None:
        if self.schema_version != NETWORK_SENSOR_SCHEMA_V02:
            raise NetworkSensorRecordValidationError("unsupported schema")
        for field in (
            "sensor_instance_id",
            "cluster_name",
            "node_name",
            "sensor_name",
            "sensor_version",
            "kernel_release",
        ):
            _text(getattr(self, field), field)
        _integer(self.collector_pid, "collector_pid", 1, _MAX_U32)
        _integer(self.collector_euid, "collector_euid", 0, _MAX_U32)
        _uuid(self.boot_id, "boot_id")
        _digest(self.sensor_binary_sha256, "sensor_binary_sha256")
        _digest(self.btf_sha256, "btf_sha256")
        if self.capture_contract != NETWORK_CAPTURE_CONTRACT_V02:
            raise NetworkSensorRecordValidationError(
                "capture_contract is unsupported"
            )
        if not isinstance(self.scope_type, NetworkSensorScopeType):
            raise NetworkSensorRecordValidationError("scope_type is invalid")
        if not isinstance(self.scope_match, NetworkSensorScopeMatch):
            raise NetworkSensorRecordValidationError("scope_match is invalid")
        _integer(
            self.ring_buffer_capacity_bytes,
            "ring_buffer_capacity_bytes",
            4_096,
            _MAX_U32,
        )
        if self.ring_buffer_capacity_bytes & (self.ring_buffer_capacity_bytes - 1):
            raise NetworkSensorRecordValidationError(
                "ring_buffer_capacity_bytes must be a power of two"
            )
        _integer(
            self.drain_interval_microseconds,
            "drain_interval_microseconds",
            1,
            1_000_000,
        )
        _integer(
            self.maximum_name_bytes,
            "maximum_name_bytes",
            1,
            _MAX_DNS_NAME_BYTES,
        )
        _integer(
            self.maximum_unix_address_bytes,
            "maximum_unix_address_bytes",
            1,
            _MAX_UNIX_ADDRESS_BYTES,
        )
        _integer(self.target_cgroup_id, "target_cgroup_id", 1, _MAX_U64)
        _cgroup_path(self.target_cgroup_path)
        if (
            not isinstance(self.started_at_utc, datetime)
            or self.started_at_utc.tzinfo is None
            or self.started_at_utc.utcoffset()
            != timezone.utc.utcoffset(self.started_at_utc)
        ):
            raise NetworkSensorRecordValidationError("started_at_utc must use UTC")
        _integer(self.started_boot_ns, "started_boot_ns", 0, _MAX_U64)


@dataclass(frozen=True)
class NetworkEventCommon:
    sensor_instance_id: str
    sequence: int
    boot_ns: int
    cpu: int
    cgroup_id: int
    network_namespace_inode: int
    pid: int
    tgid: int
    uid: int
    gid: int
    comm: bytes

    def __post_init__(self) -> None:
        _text(self.sensor_instance_id, "sensor_instance_id")
        _integer(self.sequence, "sequence", 1, _MAX_U64)
        _integer(self.boot_ns, "boot_ns", 0, _MAX_U64)
        _integer(self.cpu, "cpu", 0, _MAX_U32)
        _integer(self.cgroup_id, "cgroup_id", 1, _MAX_U64)
        _integer(
            self.network_namespace_inode,
            "network_namespace_inode",
            1,
            _MAX_U64,
        )
        _integer(self.pid, "pid", 1, _MAX_U32)
        _integer(self.tgid, "tgid", 1, _MAX_U32)
        _integer(self.uid, "uid", 0, _MAX_U32)
        _integer(self.gid, "gid", 0, _MAX_U32)
        _bytes(self.comm, "comm", _MAX_COMM_BYTES)


@dataclass(frozen=True)
class UnixSocketPathContext:
    """A kernel-witnessed pathname peer and the caller's lookup directory."""

    mount_namespace_inode: int
    socket_inode: int
    directory_inode: int
    socket_mount_id: int
    socket_device: int
    directory_mount_id: int
    directory_device: int
    lookup_boot_ns: int

    def __post_init__(self) -> None:
        for name in ('mount_namespace_inode', 'socket_inode', 'directory_inode', 'lookup_boot_ns'):
            _integer(getattr(self, name), name, 1, _MAX_U64)
        for name in ('socket_mount_id', 'directory_mount_id'):
            _integer(getattr(self, name), name, 1, _MAX_U32)
        for name in ('socket_device', 'directory_device'):
            _integer(getattr(self, name), name, 0, _MAX_U32)


@dataclass(frozen=True)
class NetworkSocketEndpoint:
    family: NetworkAddressFamily
    transport: NetworkTransport
    address: bytes
    port: int | None
    unix_address_type: NetworkUnixAddressType | None
    truncated: bool
    unix_path_context: UnixSocketPathContext | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.family, NetworkAddressFamily):
            raise NetworkSensorRecordValidationError("family is invalid")
        if not isinstance(self.transport, NetworkTransport):
            raise NetworkSensorRecordValidationError("transport is invalid")
        if not isinstance(self.truncated, bool):
            raise NetworkSensorRecordValidationError("truncated must be boolean")
        if self.unix_path_context is not None and (
                not isinstance(self.unix_path_context, UnixSocketPathContext)
                or self.family is not NetworkAddressFamily.UNIX
                or self.unix_address_type is not NetworkUnixAddressType.PATHNAME
                or self.transport not in (NetworkTransport.UNIX_STREAM, NetworkTransport.UNIX_SEQPACKET)
                or self.truncated):
            raise NetworkSensorRecordValidationError("invalid Unix connection-oriented pathname context")
        if self.family in (NetworkAddressFamily.IPV4, NetworkAddressFamily.IPV6):
            if self.transport not in (NetworkTransport.TCP, NetworkTransport.UDP):
                raise NetworkSensorRecordValidationError(
                    "IP family requires TCP or UDP transport"
                )
            _bytes(self.address, "address", 39)
            _ip_address(self.address, self.family)
            _integer(self.port, "port", 0, 65_535)
            if self.unix_address_type is not None:
                raise NetworkSensorRecordValidationError(
                    "IP endpoint cannot have a Unix address type"
                )
            if self.truncated:
                raise NetworkSensorRecordValidationError(
                    "canonical IP address cannot be truncated"
                )
            return
        if self.family is NetworkAddressFamily.NETLINK:
            if self.transport not in (
                NetworkTransport.NETLINK_RAW,
                NetworkTransport.NETLINK_DATAGRAM,
            ):
                raise NetworkSensorRecordValidationError(
                    "Netlink family requires Netlink transport"
                )
            if self.port is not None or self.unix_address_type is not None:
                raise NetworkSensorRecordValidationError(
                    "Netlink endpoint cannot have a port or Unix address type"
                )
            # Canonical bytes are network-byte-order u16 protocol, u32 port ID,
            # then u32 multicast-groups mask from sockaddr_nl.
            _bytes(self.address, "address", 10)
            if len(self.address) != 10:
                raise NetworkSensorRecordValidationError(
                    "Netlink endpoint address must be 10 bytes"
                )
            if self.truncated:
                raise NetworkSensorRecordValidationError(
                    "Netlink endpoint cannot be truncated"
                )
            return
        if self.transport not in (
            NetworkTransport.UNIX_STREAM,
            NetworkTransport.UNIX_DATAGRAM,
            NetworkTransport.UNIX_SEQPACKET,
        ):
            raise NetworkSensorRecordValidationError(
                "Unix family requires Unix transport"
            )
        if self.port is not None:
            raise NetworkSensorRecordValidationError(
                "Unix endpoint cannot have a port"
            )
        if not isinstance(self.unix_address_type, NetworkUnixAddressType):
            raise NetworkSensorRecordValidationError(
                "Unix endpoint requires unix_address_type"
            )
        _bytes(
            self.address,
            "address",
            _MAX_UNIX_ADDRESS_BYTES,
            empty=self.unix_address_type is NetworkUnixAddressType.UNNAMED,
        )
        if (
            self.unix_address_type is NetworkUnixAddressType.PATHNAME
            and b"\x00" in self.address
        ):
            raise NetworkSensorRecordValidationError(
                "pathname Unix address cannot contain a zero byte"
            )
        if (
            self.unix_address_type is NetworkUnixAddressType.ABSTRACT
            and not self.address.startswith(b"\x00")
        ):
            raise NetworkSensorRecordValidationError(
                "abstract Unix address must start with a zero byte"
            )
        if (
            self.unix_address_type is NetworkUnixAddressType.UNNAMED
            and self.address
        ):
            raise NetworkSensorRecordValidationError(
                "unnamed Unix address must be empty"
            )


@dataclass(frozen=True)
class NetworkResolvedAddress:
    family: NetworkAddressFamily
    address: bytes

    def __post_init__(self) -> None:
        if self.family not in (
            NetworkAddressFamily.IPV4,
            NetworkAddressFamily.IPV6,
        ):
            raise NetworkSensorRecordValidationError(
                "resolved address family must be IPv4 or IPv6"
            )
        _bytes(self.address, "address", 39)
        _ip_address(self.address, self.family)


def _validate_outcome(
    outcome: NetworkOperationOutcome, code: int, field: str
) -> None:
    if not isinstance(outcome, NetworkOperationOutcome):
        raise NetworkSensorRecordValidationError("outcome is invalid")
    if isinstance(code, bool) or not isinstance(code, int):
        raise NetworkSensorRecordValidationError(f"{field} must be an integer")
    if outcome is NetworkOperationOutcome.SUCCEEDED and code != 0:
        raise NetworkSensorRecordValidationError(
            f"successful outcome requires zero {field}"
        )
    if outcome is not NetworkOperationOutcome.SUCCEEDED and code == 0:
        raise NetworkSensorRecordValidationError(
            f"unsuccessful outcome requires nonzero {field}"
        )
    if (
        field == "errno"
        and outcome is NetworkOperationOutcome.DENIED
        and code not in _PERMISSION_ERRNOS
    ):
        raise NetworkSensorRecordValidationError(
            "denied outcome requires a permission errno"
        )


def is_tcp_listener_binding(endpoint: NetworkSocketEndpoint | None) -> bool:
    return (isinstance(endpoint, NetworkSocketEndpoint) and endpoint.transport is NetworkTransport.TCP
            and endpoint.family in (NetworkAddressFamily.IPV4, NetworkAddressFamily.IPV6)
            and bool(endpoint.port))


@dataclass(frozen=True)
class NetworkSocketEvent:
    common: NetworkEventCommon
    socket_fd: int
    socket_cookie: int
    operation: NetworkOperation
    outcome: NetworkOperationOutcome
    errno: int
    local_endpoint: NetworkSocketEndpoint | None
    remote_endpoint: NetworkSocketEndpoint | None
    bytes_transferred: int | None
    source: str
    schema_version: str = NETWORK_SENSOR_SCHEMA_V02
    transport: NetworkTransport | None = None

    def __post_init__(self) -> None:
        if self.schema_version not in (NETWORK_SENSOR_SCHEMA_V02, NETWORK_SENSOR_SCHEMA_V03,
                                       NETWORK_SENSOR_SCHEMA_V04, NETWORK_SENSOR_SCHEMA_V06):
            raise NetworkSensorRecordValidationError("unsupported schema")
        if self.schema_version == NETWORK_SENSOR_SCHEMA_V03:
            if (self.operation is not NetworkOperation.DISCONNECT
                    or not isinstance(self.transport, NetworkTransport)
                    or self.remote_endpoint is not None):
                raise NetworkSensorRecordValidationError('v0.3 requires a disconnect with explicit transport and no peer')
        elif self.schema_version == NETWORK_SENSOR_SCHEMA_V04:
            if (self.operation not in (NetworkOperation.SEND, NetworkOperation.SHUTDOWN)
                    or self.errno == 0 or self.outcome not in (NetworkOperationOutcome.FAILED,NetworkOperationOutcome.DENIED)
                    or not isinstance(self.transport,NetworkTransport) or self.remote_endpoint is not None):
                raise NetworkSensorRecordValidationError('v0.4 requires a failed peerless send/shutdown with explicit transport')
        elif self.schema_version == NETWORK_SENSOR_SCHEMA_V06:
            if (self.operation is not NetworkOperation.SHUTDOWN or self.errno != 0
                    or self.outcome is not NetworkOperationOutcome.SUCCEEDED
                    or self.remote_endpoint is not None or self.transport is not NetworkTransport.TCP
                    or not is_tcp_listener_binding(self.local_endpoint)):
                raise NetworkSensorRecordValidationError('v0.6 requires a successful local TCP listener shutdown')
        elif self.operation is NetworkOperation.DISCONNECT or self.transport is not None:
            raise NetworkSensorRecordValidationError('disconnect requires v0.3; legacy transport is endpoint-derived')
        if not isinstance(self.common, NetworkEventCommon):
            raise NetworkSensorRecordValidationError("common is invalid")
        _integer(self.socket_fd, "socket_fd", 0, (1 << 31) - 1)
        _integer(self.socket_cookie, "socket_cookie", 1, _MAX_U64)
        if not isinstance(self.operation, NetworkOperation):
            raise NetworkSensorRecordValidationError("operation is invalid")
        _validate_outcome(self.outcome, self.errno, "errno")
        _text(self.source, "source")
        for endpoint, field in (
            (self.local_endpoint, "local_endpoint"),
            (self.remote_endpoint, "remote_endpoint"),
        ):
            if endpoint is not None and not isinstance(endpoint, NetworkSocketEndpoint):
                raise NetworkSensorRecordValidationError(f"{field} is invalid")
            if endpoint is not None and self.transport is not None and endpoint.transport is not self.transport:
                raise NetworkSensorRecordValidationError('endpoint transport disagrees')
        if NetworkTransport.UNIX_SEQPACKET in (
            self.transport, getattr(self.local_endpoint, "transport", None), getattr(self.remote_endpoint, "transport", None)
        ) and (self.operation is NetworkOperation.DISCONNECT
               or (self.operation is NetworkOperation.RECEIVE and self.remote_endpoint is None)):
            raise NetworkSensorRecordValidationError("unsupported Unix sequenced-packet operation or missing receive peer")
        path_context = None if self.remote_endpoint is None else self.remote_endpoint.unix_path_context
        if (self.local_endpoint is not None and self.local_endpoint.unix_path_context is not None) or (
                path_context is not None and (
                    self.operation not in (NetworkOperation.CONNECT, NetworkOperation.SEND, NetworkOperation.RECEIVE)
                    or path_context.lookup_boot_ns > self.common.boot_ns
                    or (self.operation is NetworkOperation.CONNECT and self.errno != 0))):
            raise NetworkSensorRecordValidationError('Unix pathname witness disagrees with socket operation')
        if self.operation in (NetworkOperation.BIND, NetworkOperation.LISTEN):
            if self.local_endpoint is None or self.remote_endpoint is not None:
                raise NetworkSensorRecordValidationError(
                    "bind/listen requires only a local endpoint"
                )
        elif self.schema_version not in (NETWORK_SENSOR_SCHEMA_V04, NETWORK_SENSOR_SCHEMA_V06) and self.operation in (
            NetworkOperation.CONNECT,
            NetworkOperation.ACCEPT,
            NetworkOperation.SEND,
            NetworkOperation.SHUTDOWN,
        ):
            if self.remote_endpoint is None:
                raise NetworkSensorRecordValidationError(
                    "operation requires a remote endpoint"
                )
        if self.local_endpoint is not None and self.remote_endpoint is not None:
            if (
                self.local_endpoint.family is not self.remote_endpoint.family
                or self.local_endpoint.transport is not self.remote_endpoint.transport
            ):
                raise NetworkSensorRecordValidationError(
                    "local and remote endpoint protocols must agree"
                )
        transfer = self.operation in (
            NetworkOperation.SEND,
            NetworkOperation.RECEIVE,
        )
        if transfer and self.outcome is NetworkOperationOutcome.SUCCEEDED:
            _integer(self.bytes_transferred, "bytes_transferred", 0, _MAX_U64)
        elif self.bytes_transferred is not None:
            raise NetworkSensorRecordValidationError(
                "bytes_transferred is valid only for successful send/receive"
            )


@dataclass(frozen=True)
class NetworkNameResolutionEvent:
    common: NetworkEventCommon
    query_name: bytes
    outcome: NetworkOperationOutcome
    resolver_code: int
    answers: tuple[NetworkResolvedAddress, ...]
    source: str
    query_truncated: bool
    answers_truncated: bool
    schema_version: str = NETWORK_SENSOR_SCHEMA_V02

    def __post_init__(self) -> None:
        if self.schema_version != NETWORK_SENSOR_SCHEMA_V02:
            raise NetworkSensorRecordValidationError("unsupported schema")
        if not isinstance(self.common, NetworkEventCommon):
            raise NetworkSensorRecordValidationError("common is invalid")
        _bytes(self.query_name, "query_name", _MAX_DNS_NAME_BYTES)
        if b"\x00" in self.query_name:
            raise NetworkSensorRecordValidationError(
                "query_name must not contain a zero byte"
            )
        _validate_outcome(self.outcome, self.resolver_code, "resolver_code")
        if not isinstance(self.answers, tuple) or not all(
            isinstance(answer, NetworkResolvedAddress) for answer in self.answers
        ):
            raise NetworkSensorRecordValidationError("answers are invalid")
        if (
            self.outcome is not NetworkOperationOutcome.SUCCEEDED
            and self.answers
        ):
            raise NetworkSensorRecordValidationError(
                "unsuccessful resolution cannot contain answers"
            )
        if not isinstance(self.query_truncated, bool) or not isinstance(
            self.answers_truncated, bool
        ):
            raise NetworkSensorRecordValidationError(
                "resolution truncation flags must be boolean"
            )
        _text(self.source, "source")


@dataclass(frozen=True)
class NetworkSensorHealth:
    sensor_instance_id: str
    status: NetworkSensorStatus
    boot_ns: int
    socket_entries_observed: int
    socket_exits_observed: int
    pending_socket_operations: int
    name_queries_observed: int
    events_submitted: int
    ring_reservation_failures: int
    userspace_events_received: int
    abi_records_rejected: int
    events_written: int
    userspace_write_failures: int
    error_code: str | None
    schema_version: str = NETWORK_SENSOR_SCHEMA_V02
    unmatched_socket_exits: int = 0

    def __post_init__(self) -> None:
        if self.schema_version not in (NETWORK_SENSOR_SCHEMA_V02, NETWORK_SENSOR_SCHEMA_V05):
            raise NetworkSensorRecordValidationError("unsupported schema")
        _text(self.sensor_instance_id, "sensor_instance_id")
        if not isinstance(self.status, NetworkSensorStatus):
            raise NetworkSensorRecordValidationError("status is invalid")
        _integer(self.boot_ns, "boot_ns", 0, _MAX_U64)
        counters = (
            "socket_entries_observed",
            "socket_exits_observed",
            "pending_socket_operations",
            "name_queries_observed",
            "events_submitted",
            "ring_reservation_failures",
            "userspace_events_received",
            "abi_records_rejected",
            "events_written",
            "userspace_write_failures",
        )
        for field in counters:
            _integer(getattr(self, field), field, 0, _MAX_U64)
        _integer(self.unmatched_socket_exits, "unmatched_socket_exits", 0, self.socket_exits_observed)
        if self.schema_version == NETWORK_SENSOR_SCHEMA_V05:
            if not self.unmatched_socket_exits or self.status is not NetworkSensorStatus.FAILED:
                raise NetworkSensorRecordValidationError("unmatched socket exits require failed terminal health")
        elif self.unmatched_socket_exits:
            raise NetworkSensorRecordValidationError("unmatched socket exits require the extended health schema")
        if self.status is NetworkSensorStatus.STARTED and any(
            getattr(self, field) for field in counters
        ):
            raise NetworkSensorRecordValidationError(
                "started health requires zero counters"
            )
        if self.status is NetworkSensorStatus.FAILED:
            _text(self.error_code, "error_code")
        elif self.error_code is not None:
            raise NetworkSensorRecordValidationError(
                "error_code is valid only for failed health"
            )
        if self.socket_entries_observed != (
            self.socket_exits_observed + self.pending_socket_operations
        ):
            raise NetworkSensorRecordValidationError(
                "socket entry/exit accounting disagrees with pending operations"
            )
        observed = self.socket_exits_observed + self.name_queries_observed
        terminal = self.status in (
            NetworkSensorStatus.STOPPED,
            NetworkSensorStatus.FAILED,
        )
        if terminal and observed != (
            self.events_submitted + self.ring_reservation_failures + self.unmatched_socket_exits
        ):
            raise NetworkSensorRecordValidationError(
                "terminal observed count disagrees with submitted events and recorded losses"
            )
        if self.userspace_events_received > self.events_submitted:
            raise NetworkSensorRecordValidationError(
                "received events cannot exceed submitted events"
            )
        if (
            self.events_written
            + self.abi_records_rejected
            + self.userspace_write_failures
            > self.userspace_events_received
        ):
            raise NetworkSensorRecordValidationError(
                "userspace event accounting exceeds received events"
            )
        if self.status is NetworkSensorStatus.STOPPED:
            if self.pending_socket_operations:
                raise NetworkSensorRecordValidationError(
                    "clean stopped health forbids pending socket operations"
                )
            if self.ring_reservation_failures:
                raise NetworkSensorRecordValidationError(
                    "clean stopped health requires a loss-free ring"
                )
            if self.userspace_events_received != self.events_submitted:
                raise NetworkSensorRecordValidationError(
                    "clean stopped health requires all submitted events received"
                )
            if self.abi_records_rejected or self.userspace_write_failures:
                raise NetworkSensorRecordValidationError(
                    "clean stopped health forbids rejection or write failure"
                )
            if self.events_written != self.userspace_events_received:
                raise NetworkSensorRecordValidationError(
                    "clean stopped health requires all received events written"
                )


NetworkSensorRecord = Union[
    NetworkSensorContext,
    NetworkSocketEvent,
    NetworkNameResolutionEvent,
    NetworkSensorHealth,
]
