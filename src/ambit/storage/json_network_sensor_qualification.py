"""Canonical private write-once JSON for network qualification cells."""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import tempfile
from pathlib import Path

from ..schemas.network_sensor_qualification import (
    NetworkQualificationCampaignOutcome,
    NetworkQualificationCell,
    NetworkQualificationDisposition,
    NetworkQualificationDnsTruth,
    NetworkQualificationEvidenceSource,
    NetworkQualificationNamespace,
    NetworkQualificationProfile,
    NetworkQualificationResult,
    NetworkQualificationResultBinding,
    NetworkQualificationSocketTruth,
    NetworkQualificationTopologyEvidence,
    NetworkQualificationValidationError,
    NetworkQualificationWorkloadResult,
)
from ..schemas.network_sensor_records import (
    NetworkAddressFamily,
    NetworkOperation,
    NetworkOperationOutcome,
    NetworkResolvedAddress,
    NetworkSensorScopeMatch,
    NetworkSocketEndpoint,
    NetworkTransport,
    NetworkUnixAddressType,
)


class NetworkQualificationDecodeError(ValueError):
    """Raised when network qualification JSON is invalid or noncanonical."""


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def _exact(value: object, fields: set[str]) -> dict[str, object]:
    if not isinstance(value, dict) or set(value) != fields:
        raise NetworkQualificationDecodeError(
            "network qualification fields are invalid"
        )
    return value


def _decode(payload: bytes) -> object:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        return json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise NetworkQualificationDecodeError(
            "network qualification JSON is invalid"
        ) from exc


def encode_network_qualification_cell(value: NetworkQualificationCell) -> bytes:
    if not isinstance(value, NetworkQualificationCell):
        raise TypeError("value must be NetworkQualificationCell")
    return _canonical(
        {
            "schema_version": value.schema_version,
            "cell_id": value.cell_id,
            "profile": value.profile.value,
            "repeat": value.repeat,
            "evidence_source": value.evidence_source.value,
            "scope_match": value.scope_match.value,
            "namespace": value.namespace.value,
            "expected_attempts": value.expected_attempts,
            "ring_capacity_bytes": value.ring_capacity_bytes,
            "drain_interval_microseconds": value.drain_interval_microseconds,
        }
    )


def _binary(value: bytes) -> str:
    return base64.b64encode(value).decode("ascii")


def _unbinary(value: object) -> bytes:
    if not isinstance(value, str):
        raise NetworkQualificationDecodeError("binary value is invalid")
    try:
        result = base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise NetworkQualificationDecodeError("binary value is invalid") from exc
    if _binary(result) != value:
        raise NetworkQualificationDecodeError("binary value is noncanonical")
    return result


def _endpoint_data(value: NetworkSocketEndpoint | None) -> object:
    if value is None:
        return None
    return {
        "family": value.family.value,
        "transport": value.transport.value,
        "address_base64": _binary(value.address),
        "port": value.port,
        "unix_address_type": (
            None
            if value.unix_address_type is None
            else value.unix_address_type.value
        ),
        "truncated": value.truncated,
    }


def _endpoint(value: object) -> NetworkSocketEndpoint | None:
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != {
        "family",
        "transport",
        "address_base64",
        "port",
        "unix_address_type",
        "truncated",
    }:
        raise NetworkQualificationDecodeError("endpoint fields are invalid")
    unix_type = value["unix_address_type"]
    return NetworkSocketEndpoint(
        family=NetworkAddressFamily(value["family"]),
        transport=NetworkTransport(value["transport"]),
        address=_unbinary(value["address_base64"]),
        port=value["port"],
        unix_address_type=(
            None if unix_type is None else NetworkUnixAddressType(unix_type)
        ),
        truncated=value["truncated"],
    )


def encode_network_qualification_workload(
    value: NetworkQualificationWorkloadResult,
) -> bytes:
    if not isinstance(value, NetworkQualificationWorkloadResult):
        raise TypeError("value must be NetworkQualificationWorkloadResult")
    return _canonical(
        {
            "schema_version": value.schema_version,
            "profile": value.profile.value,
            "attempts": value.attempts,
            "completed": value.completed,
            "mismatched": value.mismatched,
            "socket_truth": [
                {
                    "ordinal": item.ordinal,
                    "cgroup_id": item.cgroup_id,
                    "network_namespace_inode": item.network_namespace_inode,
                    "pid": item.pid,
                    "tgid": item.tgid,
                    "socket_fd": item.socket_fd,
                    "socket_cookie": item.socket_cookie,
                    "operation": item.operation.value,
                    "outcome": item.outcome.value,
                    "result_code": item.result_code,
                    "local_endpoint": _endpoint_data(item.local_endpoint),
                    "remote_endpoint": _endpoint_data(item.remote_endpoint),
                    "bytes_transferred": item.bytes_transferred,
                }
                for item in value.socket_truth
            ],
            "dns_truth": [
                {
                    "ordinal": item.ordinal,
                    "cgroup_id": item.cgroup_id,
                    "network_namespace_inode": item.network_namespace_inode,
                    "pid": item.pid,
                    "tgid": item.tgid,
                    "query_name_base64": _binary(item.query_name),
                    "outcome": item.outcome.value,
                    "resolver_code": item.resolver_code,
                    "query_truncated": item.query_truncated,
                    "answers_truncated": item.answers_truncated,
                    "answers": [
                        {
                            "family": answer.family.value,
                            "address_base64": _binary(answer.address),
                        }
                        for answer in item.answers
                    ],
                }
                for item in value.dns_truth
            ],
            "started_monotonic_ns": value.started_monotonic_ns,
            "finished_monotonic_ns": value.finished_monotonic_ns,
        }
    )


def encode_network_qualification_result(value: NetworkQualificationResult) -> bytes:
    if not isinstance(value, NetworkQualificationResult):
        raise TypeError("value must be NetworkQualificationResult")
    return _canonical(
        {
            "schema_version": value.schema_version,
            "cell_id": value.cell_id,
            "profile": value.profile.value,
            "disposition": value.disposition.value,
            "observed_events": value.observed_events,
            "terminal_status": value.terminal_status,
            "failures": list(value.failures),
        }
    )


def encode_network_qualification_topology(
    value: NetworkQualificationTopologyEvidence,
) -> bytes:
    if not isinstance(value, NetworkQualificationTopologyEvidence):
        raise TypeError("value must be NetworkQualificationTopologyEvidence")
    return _canonical(
        {
            "schema_version": value.schema_version,
            "cell_id": value.cell_id,
            "profile": value.profile.value,
            "target_cgroup_id": value.target_cgroup_id,
            "target_cgroup_path": value.target_cgroup_path,
            "workload_cgroup_id": value.workload_cgroup_id,
            "workload_cgroup_path": value.workload_cgroup_path,
            "host_network_namespace_inode": value.host_network_namespace_inode,
            "workload_network_namespace_inode": value.workload_network_namespace_inode,
        }
    )


def encode_network_qualification_campaign_outcome(
    value: NetworkQualificationCampaignOutcome,
) -> bytes:
    if not isinstance(value, NetworkQualificationCampaignOutcome):
        raise TypeError("value must be NetworkQualificationCampaignOutcome")
    return _canonical(
        {
            "schema_version": value.schema_version,
            "campaign_id": value.campaign_id,
            "node_name": value.node_name,
            "matrix_sha256": value.matrix_sha256,
            "result_bindings": [
                {"cell_id": item.cell_id, "result_sha256": item.result_sha256}
                for item in value.result_bindings
            ],
            "disposition": value.disposition.value,
            "failures": list(value.failures),
        }
    )


def decode_network_qualification_cell(payload: bytes) -> NetworkQualificationCell:
    try:
        data = _exact(
            _decode(payload),
            {
                "schema_version",
                "cell_id",
                "profile",
                "repeat",
                "evidence_source",
                "scope_match",
                "namespace",
                "expected_attempts",
                "ring_capacity_bytes",
                "drain_interval_microseconds",
            },
        )
        result = NetworkQualificationCell(
            cell_id=data["cell_id"],
            profile=NetworkQualificationProfile(data["profile"]),
            repeat=data["repeat"],
            evidence_source=NetworkQualificationEvidenceSource(
                data["evidence_source"]
            ),
            scope_match=NetworkSensorScopeMatch(data["scope_match"]),
            namespace=NetworkQualificationNamespace(data["namespace"]),
            expected_attempts=data["expected_attempts"],
            ring_capacity_bytes=data["ring_capacity_bytes"],
            drain_interval_microseconds=data["drain_interval_microseconds"],
            schema_version=data["schema_version"],
        )
    except (
        UnicodeDecodeError,
        json.JSONDecodeError,
        KeyError,
        TypeError,
        ValueError,
        NetworkQualificationValidationError,
    ) as exc:
        if isinstance(exc, NetworkQualificationDecodeError):
            raise
        raise NetworkQualificationDecodeError(
            "network qualification cell is invalid"
        ) from exc
    if encode_network_qualification_cell(result) != payload:
        raise NetworkQualificationDecodeError(
            "network qualification cell is noncanonical"
        )
    return result


def _socket_truth(value: object) -> NetworkQualificationSocketTruth:
    data = _exact(
        value,
        {
            "ordinal",
            "cgroup_id",
            "network_namespace_inode",
            "pid",
            "tgid",
            "socket_fd",
            "socket_cookie",
            "operation",
            "outcome",
            "result_code",
            "local_endpoint",
            "remote_endpoint",
            "bytes_transferred",
        },
    )
    return NetworkQualificationSocketTruth(
        ordinal=data["ordinal"],
        cgroup_id=data["cgroup_id"],
        network_namespace_inode=data["network_namespace_inode"],
        pid=data["pid"],
        tgid=data["tgid"],
        socket_fd=data["socket_fd"],
        socket_cookie=data["socket_cookie"],
        operation=NetworkOperation(data["operation"]),
        outcome=NetworkOperationOutcome(data["outcome"]),
        result_code=data["result_code"],
        local_endpoint=_endpoint(data["local_endpoint"]),
        remote_endpoint=_endpoint(data["remote_endpoint"]),
        bytes_transferred=data["bytes_transferred"],
    )


def _dns_truth(value: object) -> NetworkQualificationDnsTruth:
    data = _exact(
        value,
        {
            "ordinal",
            "cgroup_id",
            "network_namespace_inode",
            "pid",
            "tgid",
            "query_name_base64",
            "outcome",
            "resolver_code",
            "answers",
            "query_truncated",
            "answers_truncated",
        },
    )
    raw_answers = data["answers"]
    if not isinstance(raw_answers, list):
        raise NetworkQualificationDecodeError("DNS answers are invalid")
    answers = tuple(
        NetworkResolvedAddress(
            family=NetworkAddressFamily(
                _exact(item, {"family", "address_base64"})["family"]
            ),
            address=_unbinary(item["address_base64"]),
        )
        for item in raw_answers
    )
    return NetworkQualificationDnsTruth(
        ordinal=data["ordinal"],
        cgroup_id=data["cgroup_id"],
        network_namespace_inode=data["network_namespace_inode"],
        pid=data["pid"],
        tgid=data["tgid"],
        query_name=_unbinary(data["query_name_base64"]),
        outcome=NetworkOperationOutcome(data["outcome"]),
        resolver_code=data["resolver_code"],
        answers=answers,
        query_truncated=data["query_truncated"],
        answers_truncated=data["answers_truncated"],
    )


def decode_network_qualification_workload(
    payload: bytes,
) -> NetworkQualificationWorkloadResult:
    try:
        data = _exact(
            _decode(payload),
            {
                "schema_version",
                "profile",
                "attempts",
                "completed",
                "mismatched",
                "socket_truth",
                "dns_truth",
                "started_monotonic_ns",
                "finished_monotonic_ns",
            },
        )
        raw_socket = data["socket_truth"]
        raw_dns = data["dns_truth"]
        if not isinstance(raw_socket, list) or not isinstance(raw_dns, list):
            raise NetworkQualificationDecodeError(
                "network qualification truth lists are invalid"
            )
        result = NetworkQualificationWorkloadResult(
            profile=NetworkQualificationProfile(data["profile"]),
            attempts=data["attempts"],
            completed=data["completed"],
            mismatched=data["mismatched"],
            socket_truth=tuple(_socket_truth(item) for item in raw_socket),
            dns_truth=tuple(_dns_truth(item) for item in raw_dns),
            started_monotonic_ns=data["started_monotonic_ns"],
            finished_monotonic_ns=data["finished_monotonic_ns"],
            schema_version=data["schema_version"],
        )
    except (
        KeyError,
        TypeError,
        ValueError,
        NetworkQualificationValidationError,
    ) as exc:
        if isinstance(exc, NetworkQualificationDecodeError):
            raise
        raise NetworkQualificationDecodeError(
            "network qualification workload is invalid"
        ) from exc
    if encode_network_qualification_workload(result) != payload:
        raise NetworkQualificationDecodeError(
            "network qualification workload is noncanonical"
        )
    return result


def decode_network_qualification_result(
    payload: bytes,
) -> NetworkQualificationResult:
    try:
        data = _exact(
            _decode(payload),
            {
                "schema_version",
                "cell_id",
                "profile",
                "disposition",
                "observed_events",
                "terminal_status",
                "failures",
            },
        )
        failures = data["failures"]
        if not isinstance(failures, list):
            raise NetworkQualificationDecodeError(
                "network qualification failures are invalid"
            )
        result = NetworkQualificationResult(
            cell_id=data["cell_id"],
            profile=NetworkQualificationProfile(data["profile"]),
            disposition=NetworkQualificationDisposition(data["disposition"]),
            observed_events=data["observed_events"],
            terminal_status=data["terminal_status"],
            failures=tuple(failures),
            schema_version=data["schema_version"],
        )
    except (
        KeyError,
        TypeError,
        ValueError,
        NetworkQualificationValidationError,
    ) as exc:
        if isinstance(exc, NetworkQualificationDecodeError):
            raise
        raise NetworkQualificationDecodeError(
            "network qualification result is invalid"
        ) from exc
    if encode_network_qualification_result(result) != payload:
        raise NetworkQualificationDecodeError(
            "network qualification result is noncanonical"
        )
    return result


def decode_network_qualification_topology(
    payload: bytes,
) -> NetworkQualificationTopologyEvidence:
    try:
        data = _exact(
            _decode(payload),
            {
                "schema_version",
                "cell_id",
                "profile",
                "target_cgroup_id",
                "target_cgroup_path",
                "workload_cgroup_id",
                "workload_cgroup_path",
                "host_network_namespace_inode",
                "workload_network_namespace_inode",
            },
        )
        result = NetworkQualificationTopologyEvidence(
            cell_id=data["cell_id"],
            profile=NetworkQualificationProfile(data["profile"]),
            target_cgroup_id=data["target_cgroup_id"],
            target_cgroup_path=data["target_cgroup_path"],
            workload_cgroup_id=data["workload_cgroup_id"],
            workload_cgroup_path=data["workload_cgroup_path"],
            host_network_namespace_inode=data["host_network_namespace_inode"],
            workload_network_namespace_inode=data["workload_network_namespace_inode"],
            schema_version=data["schema_version"],
        )
    except (
        KeyError,
        TypeError,
        ValueError,
        NetworkQualificationValidationError,
    ) as exc:
        if isinstance(exc, NetworkQualificationDecodeError):
            raise
        raise NetworkQualificationDecodeError(
            "network qualification topology is invalid"
        ) from exc
    if encode_network_qualification_topology(result) != payload:
        raise NetworkQualificationDecodeError(
            "network qualification topology is noncanonical"
        )
    return result


def decode_network_qualification_campaign_outcome(
    payload: bytes,
) -> NetworkQualificationCampaignOutcome:
    try:
        data = _exact(
            _decode(payload),
            {
                "schema_version",
                "campaign_id",
                "node_name",
                "matrix_sha256",
                "result_bindings",
                "disposition",
                "failures",
            },
        )
        raw_bindings = data["result_bindings"]
        failures = data["failures"]
        if not isinstance(raw_bindings, list) or not isinstance(failures, list):
            raise NetworkQualificationDecodeError(
                "network qualification campaign lists are invalid"
            )
        result = NetworkQualificationCampaignOutcome(
            campaign_id=data["campaign_id"],
            node_name=data["node_name"],
            matrix_sha256=data["matrix_sha256"],
            result_bindings=tuple(
                NetworkQualificationResultBinding(
                    cell_id=_exact(item, {"cell_id", "result_sha256"})["cell_id"],
                    result_sha256=item["result_sha256"],
                )
                for item in raw_bindings
            ),
            disposition=NetworkQualificationDisposition(data["disposition"]),
            failures=tuple(failures),
            schema_version=data["schema_version"],
        )
    except (
        KeyError,
        TypeError,
        ValueError,
        NetworkQualificationValidationError,
    ) as exc:
        if isinstance(exc, NetworkQualificationDecodeError):
            raise
        raise NetworkQualificationDecodeError(
            "network qualification campaign outcome is invalid"
        ) from exc
    if encode_network_qualification_campaign_outcome(result) != payload:
        raise NetworkQualificationDecodeError(
            "network qualification campaign outcome is noncanonical"
        )
    return result


def network_qualification_cell_sha256(value: NetworkQualificationCell) -> str:
    return hashlib.sha256(encode_network_qualification_cell(value)).hexdigest()


def _write_once(path: Path, payload: bytes) -> None:
    destination = Path(path)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    if not destination.parent.is_dir() or destination.parent.is_symlink():
        raise NetworkQualificationDecodeError(
            "qualification parent must be a real directory"
        )
    descriptor, name = tempfile.mkstemp(
        dir=destination.parent,
        prefix=f".{destination.name}.",
        suffix=".partial",
    )
    temporary = Path(name)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def _read(path: Path) -> bytes:
    source = Path(path)
    if source.is_symlink() or not source.is_file():
        raise NetworkQualificationDecodeError(
            "qualification artifact must be a regular file"
        )
    try:
        return source.read_bytes()
    except OSError as exc:
        raise NetworkQualificationDecodeError(
            "qualification artifact cannot be read"
        ) from exc


def write_network_qualification_cell(
    path: Path, value: NetworkQualificationCell
) -> None:
    _write_once(path, encode_network_qualification_cell(value))


def write_network_qualification_result(
    path: Path, value: NetworkQualificationResult
) -> None:
    _write_once(path, encode_network_qualification_result(value))


def write_network_qualification_topology(
    path: Path,
    value: NetworkQualificationTopologyEvidence,
) -> None:
    _write_once(path, encode_network_qualification_topology(value))


def write_network_qualification_campaign_outcome(
    path: Path,
    value: NetworkQualificationCampaignOutcome,
) -> None:
    _write_once(path, encode_network_qualification_campaign_outcome(value))


def read_network_qualification_cell(path: Path) -> NetworkQualificationCell:
    return decode_network_qualification_cell(_read(path))


def read_network_qualification_workload(
    path: Path,
) -> NetworkQualificationWorkloadResult:
    return decode_network_qualification_workload(_read(path))


def read_network_qualification_result(path: Path) -> NetworkQualificationResult:
    return decode_network_qualification_result(_read(path))


def read_network_qualification_topology(
    path: Path,
) -> NetworkQualificationTopologyEvidence:
    return decode_network_qualification_topology(_read(path))


def read_network_qualification_campaign_outcome(
    path: Path,
) -> NetworkQualificationCampaignOutcome:
    return decode_network_qualification_campaign_outcome(_read(path))
