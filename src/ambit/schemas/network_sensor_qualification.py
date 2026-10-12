"""Frozen behavioral qualification matrix for the network-service sensor."""

from __future__ import annotations

import enum
from dataclasses import dataclass

from .network_sensor_records import (
    NetworkOperation,
    NetworkOperationOutcome,
    NetworkResolvedAddress,
    NetworkSensorScopeMatch,
    NetworkSocketEndpoint,
)


NETWORK_QUALIFICATION_CELL_SCHEMA_V01 = "ambit.network-sensor-qualification-cell/v0.1"
NETWORK_QUALIFICATION_WORKLOAD_SCHEMA_V01 = (
    "ambit.network-sensor-qualification-workload/v0.1"
)
NETWORK_QUALIFICATION_RESULT_SCHEMA_V01 = (
    "ambit.network-sensor-qualification-result/v0.1"
)
NETWORK_QUALIFICATION_TOPOLOGY_SCHEMA_V01 = (
    "ambit.network-sensor-qualification-topology/v0.1"
)
NETWORK_QUALIFICATION_CAMPAIGN_OUTCOME_SCHEMA_V01 = (
    "ambit.network-sensor-qualification-campaign-outcome/v0.1"
)


class NetworkQualificationValidationError(ValueError):
    """Raised when a network qualification declaration is ambiguous."""


class NetworkQualificationProfile(str, enum.Enum):
    CONNECT_IPV4_TCP_SUCCESS = "connect-ipv4-tcp-success"
    CONNECT_IPV4_TCP_REFUSED = "connect-ipv4-tcp-refused"
    CONNECT_IPV4_TCP_UNREACHABLE = "connect-ipv4-tcp-unreachable"
    CONNECT_IPV6_TCP_SUCCESS = "connect-ipv6-tcp-success"
    CONNECT_IPV6_TCP_REFUSED = "connect-ipv6-tcp-refused"
    CONNECT_UNIX_PATHNAME_STREAM_SUCCESS = "connect-unix-pathname-stream-success"
    CONNECT_UNIX_ABSTRACT_STREAM_SUCCESS = "connect-unix-abstract-stream-success"
    BIND_IPV4_TCP_SUCCESS = "bind-ipv4-tcp-success"
    BIND_IPV6_TCP_SUCCESS = "bind-ipv6-tcp-success"
    BIND_UNIX_PATHNAME_SUCCESS = "bind-unix-pathname-success"
    LISTEN_ACCEPT_IPV4_TCP_SUCCESS = "listen-accept-ipv4-tcp-success"
    LISTEN_ACCEPT_IPV6_TCP_SUCCESS = "listen-accept-ipv6-tcp-success"
    LISTEN_ACCEPT_UNIX_PATHNAME_SUCCESS = "listen-accept-unix-pathname-success"
    TRANSFER_IPV4_UDP = "transfer-ipv4-udp"
    TRANSFER_IPV6_UDP = "transfer-ipv6-udp"
    TRANSFER_UNIX_DATAGRAM_PATHNAME = "transfer-unix-datagram-pathname"
    TRANSFER_UNIX_DATAGRAM_ABSTRACT = "transfer-unix-datagram-abstract"
    TRANSFER_UNIX_DATAGRAM_UNNAMED = "transfer-unix-datagram-unnamed"
    SHUTDOWN_IPV4_TCP = "shutdown-ipv4-tcp"
    PERMISSION_DENIED = "permission-denied"
    UNIX_ADDRESS_TRUNCATION = "unix-address-truncation"
    DESCENDANT_SCOPE = "descendant-scope"
    OUTSIDE_SCOPE = "outside-scope"
    CONCURRENT_SOCKETS = "concurrent-sockets"
    RAPID_SOCKET_CHURN = "rapid-socket-churn"
    FD_REUSE = "fd-reuse"
    APPTAINER_NETWORK_NAMESPACE = "apptainer-network-namespace"
    DNS_SUCCESS = "dns-success"
    DNS_NO_ANSWER = "dns-no-answer"
    DNS_FAILURE = "dns-failure"
    LOSS_SENTINEL = "loss-sentinel"
    INTERRUPTED_INFLIGHT = "interrupted-inflight"


class NetworkQualificationEvidenceSource(str, enum.Enum):
    KERNEL_SOCKET = "kernel-socket"
    TRUSTED_DNS = "trusted-dns"


class NetworkQualificationNamespace(str, enum.Enum):
    HOST = "host"
    APPTAINER_ISOLATED = "apptainer-isolated"


class NetworkQualificationDisposition(str, enum.Enum):
    PASS = "pass"
    FAIL = "fail"
    UNQUALIFIED = "unqualified"


_DNS_PROFILES = frozenset(
    {
        NetworkQualificationProfile.DNS_SUCCESS,
        NetworkQualificationProfile.DNS_NO_ANSWER,
        NetworkQualificationProfile.DNS_FAILURE,
    }
)


def _positive(value: object, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise NetworkQualificationValidationError(
            f"{field} must be a positive integer"
        )
    return value


def _cell_id(value: object, profile: NetworkQualificationProfile) -> str:
    if not isinstance(value, str):
        raise NetworkQualificationValidationError("cell_id is invalid")
    prefix = f"{profile.value}-r"
    repeat = value.removeprefix(prefix)
    if not value.startswith(prefix) or not repeat.isascii() or not repeat.isdigit():
        raise NetworkQualificationValidationError("cell_id is invalid")
    if int(repeat) < 1 or str(int(repeat)) != repeat:
        raise NetworkQualificationValidationError("cell_id is invalid")
    return value


def _cgroup_path(value: object, field: str) -> str:
    if (
        not isinstance(value, str)
        or value == "/"
        or not value.startswith("/")
        or value.endswith("/")
        or "//" in value
        or "\x00" in value
        or any(part in (".", "..") for part in value.split("/"))
    ):
        raise NetworkQualificationValidationError(f"{field} is invalid")
    return value


@dataclass(frozen=True)
class NetworkQualificationCell:
    cell_id: str
    profile: NetworkQualificationProfile
    repeat: int
    evidence_source: NetworkQualificationEvidenceSource
    scope_match: NetworkSensorScopeMatch
    namespace: NetworkQualificationNamespace
    expected_attempts: int
    ring_capacity_bytes: int
    drain_interval_microseconds: int
    schema_version: str = NETWORK_QUALIFICATION_CELL_SCHEMA_V01

    def __post_init__(self) -> None:
        if not isinstance(self.profile, NetworkQualificationProfile):
            raise NetworkQualificationValidationError("profile is invalid")
        _positive(self.repeat, "repeat")
        if self.cell_id != f"{self.profile.value}-r{self.repeat}":
            raise NetworkQualificationValidationError(
                "cell_id must be derived from profile and repeat"
            )
        if not isinstance(self.evidence_source, NetworkQualificationEvidenceSource):
            raise NetworkQualificationValidationError("evidence_source is invalid")
        if not isinstance(self.scope_match, NetworkSensorScopeMatch):
            raise NetworkQualificationValidationError("scope_match is invalid")
        if not isinstance(self.namespace, NetworkQualificationNamespace):
            raise NetworkQualificationValidationError("namespace is invalid")
        _positive(self.expected_attempts, "expected_attempts")
        _positive(self.ring_capacity_bytes, "ring_capacity_bytes")
        if self.ring_capacity_bytes < 4_096 or self.ring_capacity_bytes & (
            self.ring_capacity_bytes - 1
        ):
            raise NetworkQualificationValidationError(
                "ring_capacity_bytes must be a power of two >= 4096"
            )
        _positive(self.drain_interval_microseconds, "drain_interval_microseconds")
        if self.drain_interval_microseconds > 1_000_000:
            raise NetworkQualificationValidationError(
                "drain_interval_microseconds must be <= 1000000"
            )
        expected_source = (
            NetworkQualificationEvidenceSource.TRUSTED_DNS
            if self.profile in _DNS_PROFILES
            else NetworkQualificationEvidenceSource.KERNEL_SOCKET
        )
        if self.evidence_source is not expected_source:
            raise NetworkQualificationValidationError(
                "DNS profiles require trusted DNS evidence and socket profiles require kernel evidence"
            )
        expected_scope = (
            NetworkSensorScopeMatch.TARGET_AND_DESCENDANTS
            if self.profile is NetworkQualificationProfile.DESCENDANT_SCOPE
            else NetworkSensorScopeMatch.EXACT
        )
        if self.scope_match is not expected_scope:
            raise NetworkQualificationValidationError(
                "descendant-scope requires target-and-descendants; every other profile requires exact scope"
            )
        expected_namespace = (
            NetworkQualificationNamespace.APPTAINER_ISOLATED
            if self.profile is NetworkQualificationProfile.APPTAINER_NETWORK_NAMESPACE
            else NetworkQualificationNamespace.HOST
        )
        if self.namespace is not expected_namespace:
            raise NetworkQualificationValidationError(
                "Apptainer network namespace profile requires the isolated namespace"
            )
        expected_attempts = {
            NetworkQualificationProfile.CONCURRENT_SOCKETS: 64,
            NetworkQualificationProfile.RAPID_SOCKET_CHURN: 128,
            NetworkQualificationProfile.FD_REUSE: 64,
            NetworkQualificationProfile.LOSS_SENTINEL: 16_384,
        }.get(self.profile, 1)
        if self.expected_attempts != expected_attempts:
            raise NetworkQualificationValidationError(
                f"{self.profile.value} requires {expected_attempts} attempts"
            )
        if self.profile is NetworkQualificationProfile.LOSS_SENTINEL and (
            self.ring_capacity_bytes != 4_096
            or self.drain_interval_microseconds != 1_000_000
        ):
            raise NetworkQualificationValidationError(
                "loss-sentinel requires a 4096-byte ring and 1000000-us drain interval"
            )
        if self.profile is not NetworkQualificationProfile.LOSS_SENTINEL and (
            self.ring_capacity_bytes != 262_144
            or self.drain_interval_microseconds != 1_000
        ):
            raise NetworkQualificationValidationError(
                "regular profiles require the frozen normal ring and drain settings"
            )
        if self.schema_version != NETWORK_QUALIFICATION_CELL_SCHEMA_V01:
            raise NetworkQualificationValidationError(
                "unsupported network qualification cell schema"
            )


@dataclass(frozen=True)
class NetworkQualificationSocketTruth:
    ordinal: int
    cgroup_id: int
    network_namespace_inode: int
    pid: int
    tgid: int
    socket_fd: int
    socket_cookie: int
    operation: NetworkOperation
    outcome: NetworkOperationOutcome
    result_code: int
    local_endpoint: NetworkSocketEndpoint | None
    remote_endpoint: NetworkSocketEndpoint | None
    bytes_transferred: int | None

    def __post_init__(self) -> None:
        for field in (
            "ordinal",
            "cgroup_id",
            "network_namespace_inode",
            "pid",
            "tgid",
            "socket_cookie",
        ):
            _positive(getattr(self, field), field)
        if (
            isinstance(self.socket_fd, bool)
            or not isinstance(self.socket_fd, int)
            or self.socket_fd < 0
        ):
            raise NetworkQualificationValidationError("socket_fd must be non-negative")
        if not isinstance(self.operation, NetworkOperation):
            raise NetworkQualificationValidationError("operation is invalid")
        if not isinstance(self.outcome, NetworkOperationOutcome):
            raise NetworkQualificationValidationError("outcome is invalid")
        if isinstance(self.result_code, bool) or not isinstance(
            self.result_code, int
        ):
            raise NetworkQualificationValidationError(
                "result_code must be an integer"
            )
        if (self.outcome is NetworkOperationOutcome.SUCCEEDED) != (
            self.result_code == 0
        ):
            raise NetworkQualificationValidationError(
                "outcome and result_code disagree"
            )
        for value in (self.local_endpoint, self.remote_endpoint):
            if value is not None and not isinstance(value, NetworkSocketEndpoint):
                raise NetworkQualificationValidationError("endpoint is invalid")
        if self.bytes_transferred is not None and (
            isinstance(self.bytes_transferred, bool)
            or not isinstance(self.bytes_transferred, int)
            or self.bytes_transferred < 0
        ):
            raise NetworkQualificationValidationError("bytes_transferred is invalid")
        if self.operation in (NetworkOperation.BIND, NetworkOperation.LISTEN):
            if self.local_endpoint is None or self.remote_endpoint is not None:
                raise NetworkQualificationValidationError(
                    "bind/listen truth requires only a local endpoint"
                )
        elif self.remote_endpoint is None:
            raise NetworkQualificationValidationError(
                "socket operation truth requires a remote endpoint"
            )
        if self.local_endpoint is not None and self.remote_endpoint is not None:
            if (
                self.local_endpoint.family is not self.remote_endpoint.family
                or self.local_endpoint.transport is not self.remote_endpoint.transport
            ):
                raise NetworkQualificationValidationError(
                    "socket truth endpoint protocols disagree"
                )
        transfer = self.operation in (NetworkOperation.SEND, NetworkOperation.RECEIVE)
        if transfer and self.outcome is NetworkOperationOutcome.SUCCEEDED:
            if self.bytes_transferred is None:
                raise NetworkQualificationValidationError(
                    "successful transfer truth requires a byte count"
                )
        elif self.bytes_transferred is not None:
            raise NetworkQualificationValidationError(
                "byte count is valid only for successful transfer truth"
            )


@dataclass(frozen=True)
class NetworkQualificationDnsTruth:
    ordinal: int
    cgroup_id: int
    network_namespace_inode: int
    pid: int
    tgid: int
    query_name: bytes
    outcome: NetworkOperationOutcome
    resolver_code: int
    answers: tuple[NetworkResolvedAddress, ...]
    query_truncated: bool
    answers_truncated: bool

    def __post_init__(self) -> None:
        for field in (
            "ordinal",
            "cgroup_id",
            "network_namespace_inode",
            "pid",
            "tgid",
        ):
            _positive(getattr(self, field), field)
        if (
            not isinstance(self.query_name, bytes)
            or not self.query_name
            or b"\0" in self.query_name
        ):
            raise NetworkQualificationValidationError("query_name is invalid")
        if not isinstance(self.outcome, NetworkOperationOutcome):
            raise NetworkQualificationValidationError("outcome is invalid")
        if isinstance(self.resolver_code, bool) or not isinstance(
            self.resolver_code, int
        ):
            raise NetworkQualificationValidationError(
                "resolver_code must be an integer"
            )
        if (self.outcome is NetworkOperationOutcome.SUCCEEDED) != (
            self.resolver_code == 0
        ):
            raise NetworkQualificationValidationError(
                "outcome and resolver_code disagree"
            )
        if not isinstance(self.answers, tuple) or any(
            not isinstance(item, NetworkResolvedAddress) for item in self.answers
        ):
            raise NetworkQualificationValidationError("answers are invalid")
        if self.outcome is not NetworkOperationOutcome.SUCCEEDED and self.answers:
            raise NetworkQualificationValidationError(
                "unsuccessful DNS truth cannot contain answers"
            )
        if not isinstance(self.query_truncated, bool) or not isinstance(
            self.answers_truncated, bool
        ):
            raise NetworkQualificationValidationError(
                "DNS truth truncation flags are invalid"
            )


@dataclass(frozen=True)
class NetworkQualificationWorkloadResult:
    profile: NetworkQualificationProfile
    attempts: int
    completed: int
    mismatched: int
    socket_truth: tuple[NetworkQualificationSocketTruth, ...]
    dns_truth: tuple[NetworkQualificationDnsTruth, ...]
    started_monotonic_ns: int
    finished_monotonic_ns: int
    schema_version: str = NETWORK_QUALIFICATION_WORKLOAD_SCHEMA_V01

    def __post_init__(self) -> None:
        if not isinstance(self.profile, NetworkQualificationProfile):
            raise NetworkQualificationValidationError("profile is invalid")
        _positive(self.attempts, "attempts")
        for field in ("completed", "mismatched"):
            value = getattr(self, field)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise NetworkQualificationValidationError(f"{field} is invalid")
        if self.completed > self.attempts or self.mismatched > self.completed:
            raise NetworkQualificationValidationError("workload counters are invalid")
        if not isinstance(self.socket_truth, tuple) or any(
            not isinstance(item, NetworkQualificationSocketTruth)
            for item in self.socket_truth
        ):
            raise NetworkQualificationValidationError("socket_truth is invalid")
        if not isinstance(self.dns_truth, tuple) or any(
            not isinstance(item, NetworkQualificationDnsTruth) for item in self.dns_truth
        ):
            raise NetworkQualificationValidationError("dns_truth is invalid")
        if self.profile in _DNS_PROFILES:
            if self.socket_truth or not self.dns_truth:
                raise NetworkQualificationValidationError("DNS workload truth is invalid")
            truth_ordinals = tuple(item.ordinal for item in self.dns_truth)
        else:
            if self.dns_truth or not self.socket_truth:
                raise NetworkQualificationValidationError("socket workload truth is invalid")
            truth_ordinals = tuple(item.ordinal for item in self.socket_truth)
        if truth_ordinals != tuple(range(1, len(truth_ordinals) + 1)):
            raise NetworkQualificationValidationError(
                "workload truth ordinals must be contiguous and ordered"
            )
        _positive(self.started_monotonic_ns, "started_monotonic_ns")
        _positive(self.finished_monotonic_ns, "finished_monotonic_ns")
        if self.finished_monotonic_ns < self.started_monotonic_ns:
            raise NetworkQualificationValidationError("workload finish predates start")
        if self.schema_version != NETWORK_QUALIFICATION_WORKLOAD_SCHEMA_V01:
            raise NetworkQualificationValidationError("unsupported workload schema")


@dataclass(frozen=True)
class NetworkQualificationResult:
    cell_id: str
    profile: NetworkQualificationProfile
    disposition: NetworkQualificationDisposition
    observed_events: int | None
    terminal_status: str | None
    failures: tuple[str, ...]
    schema_version: str = NETWORK_QUALIFICATION_RESULT_SCHEMA_V01

    def __post_init__(self) -> None:
        if not isinstance(self.profile, NetworkQualificationProfile):
            raise NetworkQualificationValidationError("profile is invalid")
        _cell_id(self.cell_id, self.profile)
        if not isinstance(self.disposition, NetworkQualificationDisposition):
            raise NetworkQualificationValidationError("disposition is invalid")
        if self.observed_events is not None and (
            isinstance(self.observed_events, bool)
            or not isinstance(self.observed_events, int)
            or self.observed_events < 0
        ):
            raise NetworkQualificationValidationError("observed_events is invalid")
        if self.terminal_status is not None and not self.terminal_status:
            raise NetworkQualificationValidationError("terminal_status is invalid")
        if tuple(sorted(set(self.failures))) != self.failures or any(
            not item for item in self.failures
        ):
            raise NetworkQualificationValidationError(
                "failures must be ordered and unique"
            )
        if (self.disposition is NetworkQualificationDisposition.PASS) == bool(
            self.failures
        ):
            raise NetworkQualificationValidationError(
                "disposition and failures disagree"
            )
        if self.schema_version != NETWORK_QUALIFICATION_RESULT_SCHEMA_V01:
            raise NetworkQualificationValidationError("unsupported result schema")


@dataclass(frozen=True)
class NetworkQualificationTopologyEvidence:
    cell_id: str
    profile: NetworkQualificationProfile
    target_cgroup_id: int
    target_cgroup_path: str
    workload_cgroup_id: int
    workload_cgroup_path: str
    host_network_namespace_inode: int
    workload_network_namespace_inode: int
    schema_version: str = NETWORK_QUALIFICATION_TOPOLOGY_SCHEMA_V01

    def __post_init__(self) -> None:
        if not isinstance(self.profile, NetworkQualificationProfile):
            raise NetworkQualificationValidationError("profile is invalid")
        _cell_id(self.cell_id, self.profile)
        for field in (
            "target_cgroup_id",
            "workload_cgroup_id",
            "host_network_namespace_inode",
            "workload_network_namespace_inode",
        ):
            _positive(getattr(self, field), field)
        _cgroup_path(self.target_cgroup_path, "target_cgroup_path")
        _cgroup_path(self.workload_cgroup_path, "workload_cgroup_path")

        descendant = self.profile is NetworkQualificationProfile.DESCENDANT_SCOPE
        outside = self.profile is NetworkQualificationProfile.OUTSIDE_SCOPE
        strict_child = self.workload_cgroup_path.startswith(
            f"{self.target_cgroup_path}/"
        )
        same_cgroup = (
            self.workload_cgroup_id == self.target_cgroup_id
            and self.workload_cgroup_path == self.target_cgroup_path
        )
        if descendant and (
            self.workload_cgroup_id == self.target_cgroup_id or not strict_child
        ):
            raise NetworkQualificationValidationError(
                "descendant topology requires a strict workload child"
            )
        if outside and (same_cgroup or strict_child):
            raise NetworkQualificationValidationError(
                "outside-scope topology must be outside the target hierarchy"
            )
        if not descendant and not outside and not same_cgroup:
            raise NetworkQualificationValidationError(
                "exact topology requires workload and target cgroups to agree"
            )

        isolated = self.profile is NetworkQualificationProfile.APPTAINER_NETWORK_NAMESPACE
        same_namespace = (
            self.host_network_namespace_inode
            == self.workload_network_namespace_inode
        )
        if isolated == same_namespace:
            raise NetworkQualificationValidationError(
                "network namespace topology disagrees with profile"
            )
        if self.schema_version != NETWORK_QUALIFICATION_TOPOLOGY_SCHEMA_V01:
            raise NetworkQualificationValidationError("unsupported topology schema")


@dataclass(frozen=True)
class NetworkQualificationResultBinding:
    """One immutable result file bound into a complete qualification campaign."""

    cell_id: str
    result_sha256: str

    def __post_init__(self) -> None:
        if not isinstance(self.cell_id, str) or not self.cell_id:
            raise NetworkQualificationValidationError("result binding cell_id is invalid")
        if (
            not isinstance(self.result_sha256, str)
            or len(self.result_sha256) != 64
            or any(character not in "0123456789abcdef" for character in self.result_sha256)
        ):
            raise NetworkQualificationValidationError(
                "result_sha256 must be lowercase SHA-256"
            )


@dataclass(frozen=True)
class NetworkQualificationCampaignOutcome:
    """The independently recomputed outcome for one complete matrix campaign."""

    campaign_id: str
    node_name: str
    matrix_sha256: str
    result_bindings: tuple[NetworkQualificationResultBinding, ...]
    disposition: NetworkQualificationDisposition
    failures: tuple[str, ...]
    schema_version: str = NETWORK_QUALIFICATION_CAMPAIGN_OUTCOME_SCHEMA_V01

    def __post_init__(self) -> None:
        for field in ("campaign_id", "node_name"):
            value = getattr(self, field)
            if not isinstance(value, str) or not value or value != value.strip():
                raise NetworkQualificationValidationError(f"{field} is invalid")
        if (
            not isinstance(self.matrix_sha256, str)
            or len(self.matrix_sha256) != 64
            or any(character not in "0123456789abcdef" for character in self.matrix_sha256)
        ):
            raise NetworkQualificationValidationError(
                "matrix_sha256 must be lowercase SHA-256"
            )
        if not isinstance(self.result_bindings, tuple) or any(
            not isinstance(item, NetworkQualificationResultBinding)
            for item in self.result_bindings
        ):
            raise NetworkQualificationValidationError(
                "result_bindings must contain result bindings"
            )
        expected_ids = tuple(item.cell_id for item in build_network_qualification_matrix())
        if tuple(item.cell_id for item in self.result_bindings) != expected_ids:
            raise NetworkQualificationValidationError(
                "result bindings must follow the complete frozen matrix"
            )
        if not isinstance(self.disposition, NetworkQualificationDisposition):
            raise NetworkQualificationValidationError("campaign disposition is invalid")
        if (
            not isinstance(self.failures, tuple)
            or any(not isinstance(item, str) or not item for item in self.failures)
            or tuple(sorted(set(self.failures))) != self.failures
        ):
            raise NetworkQualificationValidationError(
                "campaign failures must be unique and ordered"
            )
        if (self.disposition is NetworkQualificationDisposition.PASS) == bool(
            self.failures
        ):
            raise NetworkQualificationValidationError(
                "campaign disposition and failures disagree"
            )
        if self.schema_version != NETWORK_QUALIFICATION_CAMPAIGN_OUTCOME_SCHEMA_V01:
            raise NetworkQualificationValidationError(
                "unsupported network qualification campaign outcome schema"
            )


def build_network_qualification_matrix(
    *, normal_repeats: int = 3
) -> tuple[NetworkQualificationCell, ...]:
    """Return the fixed v0.1 network behavioral qualification matrix."""

    _positive(normal_repeats, "normal_repeats")
    exceptional = {
        NetworkQualificationProfile.LOSS_SENTINEL,
        NetworkQualificationProfile.INTERRUPTED_INFLIGHT,
    }
    regular = tuple(profile for profile in NetworkQualificationProfile if profile not in exceptional)
    attempts = {
        NetworkQualificationProfile.CONCURRENT_SOCKETS: 64,
        NetworkQualificationProfile.RAPID_SOCKET_CHURN: 128,
        NetworkQualificationProfile.FD_REUSE: 64,
    }
    cells: list[NetworkQualificationCell] = []
    for repeat in range(1, normal_repeats + 1):
        for profile in regular:
            cells.append(
                NetworkQualificationCell(
                    cell_id=f"{profile.value}-r{repeat}",
                    profile=profile,
                    repeat=repeat,
                    evidence_source=(
                        NetworkQualificationEvidenceSource.TRUSTED_DNS
                        if profile in _DNS_PROFILES
                        else NetworkQualificationEvidenceSource.KERNEL_SOCKET
                    ),
                    scope_match=(
                        NetworkSensorScopeMatch.TARGET_AND_DESCENDANTS
                        if profile is NetworkQualificationProfile.DESCENDANT_SCOPE
                        else NetworkSensorScopeMatch.EXACT
                    ),
                    namespace=(
                        NetworkQualificationNamespace.APPTAINER_ISOLATED
                        if profile is NetworkQualificationProfile.APPTAINER_NETWORK_NAMESPACE
                        else NetworkQualificationNamespace.HOST
                    ),
                    expected_attempts=attempts.get(profile, 1),
                    ring_capacity_bytes=262_144,
                    drain_interval_microseconds=1_000,
                )
            )
    cells.extend(
        (
            NetworkQualificationCell(
                cell_id="loss-sentinel-r1",
                profile=NetworkQualificationProfile.LOSS_SENTINEL,
                repeat=1,
                evidence_source=NetworkQualificationEvidenceSource.KERNEL_SOCKET,
                scope_match=NetworkSensorScopeMatch.EXACT,
                namespace=NetworkQualificationNamespace.HOST,
                expected_attempts=16_384,
                ring_capacity_bytes=4_096,
                drain_interval_microseconds=1_000_000,
            ),
            NetworkQualificationCell(
                cell_id="interrupted-inflight-r1",
                profile=NetworkQualificationProfile.INTERRUPTED_INFLIGHT,
                repeat=1,
                evidence_source=NetworkQualificationEvidenceSource.KERNEL_SOCKET,
                scope_match=NetworkSensorScopeMatch.EXACT,
                namespace=NetworkQualificationNamespace.HOST,
                expected_attempts=1,
                ring_capacity_bytes=262_144,
                drain_interval_microseconds=1_000,
            ),
        )
    )
    return tuple(cells)


def qualify_network_matrix(
    cells: tuple[NetworkQualificationCell, ...],
    results: tuple[NetworkQualificationResult, ...],
) -> tuple[str, ...]:
    """Return ordered campaign failures; an empty tuple means qualification."""

    expected = build_network_qualification_matrix()
    if cells != expected:
        raise NetworkQualificationValidationError(
            "qualification cells do not equal the frozen v0.1 matrix"
        )
    if len(results) != len(cells):
        raise NetworkQualificationValidationError(
            "every qualification cell must have exactly one result"
        )
    indexed = {item.cell_id: item for item in results}
    if len(indexed) != len(results) or set(indexed) != {item.cell_id for item in cells}:
        raise NetworkQualificationValidationError(
            "qualification result identities do not match the matrix"
        )
    failures: list[str] = []
    for cell in cells:
        result = indexed[cell.cell_id]
        if result.profile is not cell.profile:
            raise NetworkQualificationValidationError(
                f"{cell.cell_id} result profile disagrees"
            )
        if result.disposition is not NetworkQualificationDisposition.PASS:
            failures.append(f"{cell.cell_id}-{result.disposition.value}")
    return tuple(sorted(failures))
