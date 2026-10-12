"""Strict result contract for the read-only network BPF capability probe."""

from __future__ import annotations

import json
from dataclasses import dataclass


NETWORK_CAPABILITY_PROBE_SCHEMA_V01 = "ambit.network-capability-probe/v0.1"
NETWORK_CAPABILITY_PROBE_SCOPE_V01 = "load-attach-and-minimal-sockaddr-read"
NETWORK_CAPABILITY_DNS_SOURCE_V01 = "not-tested-by-kernel-hook-probe"
NETWORK_CAPABILITY_STAGE_NOT_ATTEMPTED_V01 = -125
NETWORK_CAPABILITY_CANDIDATES_V01 = (
    ("ambit_probe_trace_enter_connect_sockaddr", "trace-enter-connect-sockaddr"),
    ("ambit_probe_trace_exit_connect", "trace-exit-connect"),
    ("ambit_probe_trace_enter_bind_sockaddr", "trace-enter-bind-sockaddr"),
    ("ambit_probe_trace_exit_bind", "trace-exit-bind"),
    ("ambit_probe_trace_enter_listen", "trace-enter-listen"),
    ("ambit_probe_trace_exit_listen", "trace-exit-listen"),
    ("ambit_probe_trace_enter_accept4", "trace-enter-accept4"),
    ("ambit_probe_trace_exit_accept4", "trace-exit-accept4"),
    ("ambit_probe_trace_enter_sendto_sockaddr", "trace-enter-sendto-sockaddr"),
    ("ambit_probe_trace_exit_sendto", "trace-exit-sendto"),
    ("ambit_probe_trace_enter_recvfrom", "trace-enter-recvfrom"),
    ("ambit_probe_trace_exit_recvfrom", "trace-exit-recvfrom"),
    ("ambit_probe_trace_enter_shutdown", "trace-enter-shutdown"),
    ("ambit_probe_trace_exit_shutdown", "trace-exit-shutdown"),
    (
        "ambit_probe_fentry_security_socket_bind_sockaddr",
        "fentry-security-socket-bind-sockaddr",
    ),
    (
        "ambit_probe_fentry_security_socket_connect_sockaddr",
        "fentry-security-socket-connect-sockaddr",
    ),
    ("ambit_probe_fentry_security_socket_listen", "fentry-security-socket-listen"),
    ("ambit_probe_fentry_security_socket_accept", "fentry-security-socket-accept"),
    ("ambit_probe_fentry_security_socket_sendmsg", "fentry-security-socket-sendmsg"),
    ("ambit_probe_fentry_security_socket_recvmsg", "fentry-security-socket-recvmsg"),
    (
        "ambit_probe_fentry_security_socket_shutdown",
        "fentry-security-socket-shutdown",
    ),
    ("ambit_probe_lsm_socket_bind_sockaddr", "lsm-socket-bind-sockaddr"),
    ("ambit_probe_lsm_socket_connect_sockaddr", "lsm-socket-connect-sockaddr"),
    ("ambit_probe_lsm_socket_listen", "lsm-socket-listen"),
    ("ambit_probe_lsm_socket_accept", "lsm-socket-accept"),
    ("ambit_probe_lsm_socket_sendmsg", "lsm-socket-sendmsg"),
    ("ambit_probe_lsm_socket_recvmsg", "lsm-socket-recvmsg"),
    ("ambit_probe_lsm_socket_shutdown", "lsm-socket-shutdown"),
)


class NetworkCapabilityProbeValidationError(ValueError):
    """Raised when probe output is incomplete, contradictory, or noncanonical."""


def _status(value: object, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value > 0:
        raise NetworkCapabilityProbeValidationError(
            f"{field} must be zero or a negative error code"
        )
    return value


@dataclass(frozen=True)
class NetworkCapabilityProbeCandidate:
    name: str
    capability: str
    open_status: int
    program_status: int
    load_status: int
    attach_status: int
    supported: bool

    def __post_init__(self) -> None:
        if (self.name, self.capability) not in NETWORK_CAPABILITY_CANDIDATES_V01:
            raise NetworkCapabilityProbeValidationError("unknown probe candidate")
        statuses = tuple(
            _status(getattr(self, field), field)
            for field in ("open_status", "program_status", "load_status", "attach_status")
        )
        if not isinstance(self.supported, bool):
            raise NetworkCapabilityProbeValidationError("supported must be boolean")
        if self.supported and any(statuses):
            raise NetworkCapabilityProbeValidationError(
                "supported candidate requires four successful stages"
            )
        if not self.supported and not any(statuses):
            raise NetworkCapabilityProbeValidationError(
                "unsupported candidate requires a failed stage"
            )
        failed_index = next(
            (index for index, status in enumerate(statuses) if status != 0), None
        )
        if failed_index is not None and any(
            status != NETWORK_CAPABILITY_STAGE_NOT_ATTEMPTED_V01
            for status in statuses[failed_index + 1 :]
        ):
            raise NetworkCapabilityProbeValidationError(
                "probe stage pipeline is contradictory"
            )


@dataclass(frozen=True)
class NetworkCapabilityProbeResult:
    candidates: tuple[NetworkCapabilityProbeCandidate, ...]
    dns_semantic_source: str = NETWORK_CAPABILITY_DNS_SOURCE_V01
    probe_scope: str = NETWORK_CAPABILITY_PROBE_SCOPE_V01
    schema_version: str = NETWORK_CAPABILITY_PROBE_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != NETWORK_CAPABILITY_PROBE_SCHEMA_V01:
            raise NetworkCapabilityProbeValidationError("unsupported probe-result schema")
        if self.probe_scope != NETWORK_CAPABILITY_PROBE_SCOPE_V01:
            raise NetworkCapabilityProbeValidationError("unsupported probe scope")
        if self.dns_semantic_source != NETWORK_CAPABILITY_DNS_SOURCE_V01:
            raise NetworkCapabilityProbeValidationError("unsupported DNS semantic source")
        if not isinstance(self.candidates, tuple) or not all(
            isinstance(item, NetworkCapabilityProbeCandidate) for item in self.candidates
        ):
            raise NetworkCapabilityProbeValidationError("probe candidates are invalid")
        observed = tuple((item.name, item.capability) for item in self.candidates)
        if observed != NETWORK_CAPABILITY_CANDIDATES_V01:
            raise NetworkCapabilityProbeValidationError(
                "probe candidate set or order disagrees with v0.1"
            )


def _candidate_data(value: NetworkCapabilityProbeCandidate) -> dict[str, object]:
    return {
        "attach_status": value.attach_status,
        "capability": value.capability,
        "load_status": value.load_status,
        "name": value.name,
        "open_status": value.open_status,
        "program_status": value.program_status,
        "supported": value.supported,
    }


def encode_network_capability_probe_result(value: NetworkCapabilityProbeResult) -> bytes:
    if not isinstance(value, NetworkCapabilityProbeResult):
        raise TypeError("value must be NetworkCapabilityProbeResult")
    return (
        json.dumps(
            {
                "candidates": [_candidate_data(item) for item in value.candidates],
                "dns_semantic_source": value.dns_semantic_source,
                "probe_scope": value.probe_scope,
                "schema_version": value.schema_version,
            },
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def _exact(value: object, fields: set[str], label: str) -> dict[str, object]:
    if not isinstance(value, dict) or set(value) != fields:
        raise NetworkCapabilityProbeValidationError(f"{label} field set is invalid")
    return value


def decode_network_capability_probe_result(payload: bytes) -> NetworkCapabilityProbeResult:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        root = _exact(
            json.loads(payload),
            {"candidates", "dns_semantic_source", "probe_scope", "schema_version"},
            "probe result",
        )
        if not isinstance(root["candidates"], list):
            raise NetworkCapabilityProbeValidationError("candidates must be a list")
        candidates = []
        for raw in root["candidates"]:
            item = _exact(
                raw,
                {
                    "attach_status",
                    "capability",
                    "load_status",
                    "name",
                    "open_status",
                    "program_status",
                    "supported",
                },
                "candidate",
            )
            candidates.append(NetworkCapabilityProbeCandidate(**item))
        result = NetworkCapabilityProbeResult(
            candidates=tuple(candidates),
            dns_semantic_source=root["dns_semantic_source"],
            probe_scope=root["probe_scope"],
            schema_version=root["schema_version"],
        )
    except NetworkCapabilityProbeValidationError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError) as exc:
        raise NetworkCapabilityProbeValidationError("probe result JSON is invalid") from exc
    if encode_network_capability_probe_result(result) != payload:
        raise NetworkCapabilityProbeValidationError("probe result JSON is not canonical")
    return result
