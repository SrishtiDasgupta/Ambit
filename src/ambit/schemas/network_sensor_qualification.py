"""Frozen behavioral qualification matrix for the network-service sensor."""

from __future__ import annotations

import enum
from dataclasses import dataclass

from .network_sensor_records import NetworkSensorScopeMatch


NETWORK_QUALIFICATION_CELL_SCHEMA_V01 = "ambit.network-sensor-qualification-cell/v0.1"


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
