"""Canonical private write-once JSON for network qualification cells."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path

from ..schemas.network_sensor_qualification import (
    NetworkQualificationCell,
    NetworkQualificationEvidenceSource,
    NetworkQualificationNamespace,
    NetworkQualificationProfile,
    NetworkQualificationValidationError,
)
from ..schemas.network_sensor_records import NetworkSensorScopeMatch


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


def decode_network_qualification_cell(payload: bytes) -> NetworkQualificationCell:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        data = json.loads(payload)
        expected = {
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
        }
        if not isinstance(data, dict) or set(data) != expected:
            raise NetworkQualificationDecodeError(
                "network qualification fields are invalid"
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


def network_qualification_cell_sha256(value: NetworkQualificationCell) -> str:
    return hashlib.sha256(encode_network_qualification_cell(value)).hexdigest()


def write_network_qualification_cell(
    path: Path, value: NetworkQualificationCell
) -> None:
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
            stream.write(encode_network_qualification_cell(value))
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def read_network_qualification_cell(path: Path) -> NetworkQualificationCell:
    source = Path(path)
    if source.is_symlink() or not source.is_file():
        raise NetworkQualificationDecodeError(
            "qualification artifact must be a regular file"
        )
    try:
        payload = source.read_bytes()
    except OSError as exc:
        raise NetworkQualificationDecodeError(
            "qualification artifact cannot be read"
        ) from exc
    return decode_network_qualification_cell(payload)
