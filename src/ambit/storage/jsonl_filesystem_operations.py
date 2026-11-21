"""Strict canonical JSONL for normalized filesystem operation v0.2 records."""

from __future__ import annotations

import base64
import binascii
import enum
import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Iterable

from ..identifiers import RawEvidenceReference, canonical_record_id
from ..schemas.canonical_records import CanonicalRecordEnvelope, RecordType
from ..schemas.filesystem_operation_records import (
    FILESYSTEM_OPERATION_SCHEMA_V02,
    CanonicalFilesystemOperation,
    FilesystemInitiatorStrength,
    FilesystemOpenOperationRecord,
    FilesystemOperationInitiator,
    FilesystemOperationResource,
    filesystem_open_operation_identity_content,
)
from ..schemas.filesystem_sensor_records import (
    FilesystemAccessMode,
    FilesystemObjectIdentity,
    FilesystemObjectReference,
    FilesystemOperationOutcome,
    FilesystemPathObservation,
    FilesystemPathResolution,
    FilesystemReferenceRole,
)
from ..schemas.operation_records import CorrelationStatus


class FilesystemOperationDecodeError(ValueError):
    """Raised when normalized filesystem JSON is invalid or noncanonical."""


class FilesystemOperationStreamError(ValueError):
    """Raised when individually valid operations do not form one stream."""


def _exact(value: object, fields: set[str], label: str) -> dict[str, object]:
    if not isinstance(value, dict) or set(value) != fields:
        raise FilesystemOperationDecodeError(f"{label} fields are invalid")
    return value


def _enum(kind: type[enum.Enum], value: object, label: str):
    try:
        return kind(value)
    except (TypeError, ValueError) as exc:
        raise FilesystemOperationDecodeError(f"{label} is invalid") from exc


def _binary(value: bytes | None) -> dict[str, str] | None:
    if value is None:
        return None
    return {"encoding": "base64", "data": base64.b64encode(value).decode("ascii")}


def _parse_binary(value: object, label: str) -> bytes | None:
    if value is None:
        return None
    data = _exact(value, {"encoding", "data"}, label)
    if data["encoding"] != "base64" or not isinstance(data["data"], str):
        raise FilesystemOperationDecodeError(f"{label} encoding is invalid")
    try:
        result = base64.b64decode(data["data"], validate=True)
    except (binascii.Error, ValueError) as exc:
        raise FilesystemOperationDecodeError(f"{label} base64 is invalid") from exc
    if base64.b64encode(result).decode("ascii") != data["data"]:
        raise FilesystemOperationDecodeError(f"{label} base64 is noncanonical")
    return result


def _timestamp(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.isoformat(timespec="microseconds").replace("+00:00", "Z")


def _parse_timestamp(value: object) -> datetime | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.endswith("Z"):
        raise FilesystemOperationDecodeError("wall time is invalid")
    try:
        result = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise FilesystemOperationDecodeError("wall time is invalid") from exc
    if _timestamp(result) != value:
        raise FilesystemOperationDecodeError("wall time is noncanonical")
    return result


def _reference_data(value: FilesystemObjectReference) -> dict[str, object]:
    identity = value.object_identity
    return {
        "role": value.role.value,
        "path": {
            "resolution": value.path.resolution.value,
            "path": _binary(value.path.path),
            "dirfd": value.path.dirfd,
            "truncated": value.path.truncated,
        },
        "object_identity": (
            {
                "mount_namespace_inode": identity.mount_namespace_inode,
                "mount_id": identity.mount_id,
                "device_major": identity.device_major,
                "device_minor": identity.device_minor,
                "inode": identity.inode,
            }
            if identity is not None
            else None
        ),
    }


def _parse_reference(value: object) -> FilesystemObjectReference:
    data = _exact(value, {"role", "path", "object_identity"}, "reference")
    path = _exact(
        data["path"], {"resolution", "path", "dirfd", "truncated"}, "path"
    )
    object_data = data["object_identity"]
    identity = None
    if object_data is not None:
        item = _exact(
            object_data,
            {"mount_namespace_inode", "mount_id", "device_major", "device_minor", "inode"},
            "object identity",
        )
        identity = FilesystemObjectIdentity(
            item["mount_namespace_inode"],
            item["mount_id"],
            item["device_major"],
            item["device_minor"],
            item["inode"],
        )
    return FilesystemObjectReference(
        role=_enum(FilesystemReferenceRole, data["role"], "role"),
        path=FilesystemPathObservation(
            resolution=_enum(
                FilesystemPathResolution, path["resolution"], "resolution"
            ),
            path=_parse_binary(path["path"], "path bytes"),
            dirfd=path["dirfd"],
            truncated=path["truncated"],
        ),
        object_identity=identity,
    )


def _record_data(value: FilesystemOpenOperationRecord) -> dict[str, object]:
    envelope = value.envelope
    return {
        "schema_version": FILESYSTEM_OPERATION_SCHEMA_V02,
        "record_type": "operation",
        "envelope": {
            "record_id": envelope.record_id,
            "run_id": envelope.run_id,
            "producer_id": envelope.producer_id,
            "producer_version": envelope.producer_version,
            "raw_evidence_references": [
                {"artifact_id": item.artifact_id, "record_locator": item.record_locator}
                for item in envelope.raw_evidence_references
            ],
            "observed_wall_time_utc": _timestamp(envelope.observed_wall_time_utc),
            "observed_monotonic_time_ns": envelope.observed_monotonic_time_ns,
            "source_host": envelope.source_host,
            "source_sequence": envelope.source_sequence,
            "clock_uncertainty_ns": envelope.clock_uncertainty_ns,
            "cause_record_ids": list(envelope.cause_record_ids),
        },
        "payload": {
            "initiator": {
                "boot_id": value.initiator.boot_id,
                "tgid": value.initiator.tgid,
                "tid": value.initiator.tid,
                "cgroup_id": value.initiator.cgroup_id,
                "uid": value.initiator.uid,
                "gid": value.initiator.gid,
                "comm": _binary(value.initiator.comm),
                "observed_identity": value.initiator.observed_identity,
                "process_join_key": value.initiator.process_join_key,
                "strength": value.initiator.strength.value,
            },
            "operation": value.operation.value,
            "resource": {
                "observed_identity": value.resource.observed_identity,
                "canonical_identity": value.resource.canonical_identity,
                "reference": _reference_data(value.resource.reference),
            },
            "outcome": value.outcome.value,
            "native_errno": value.native_errno,
            "access_modes": [item.value for item in value.access_modes],
            "source_observation": value.source_observation,
            "correlation_status": value.correlation_status.value,
        },
    }


def encode_filesystem_operation_record(value: FilesystemOpenOperationRecord) -> bytes:
    if not isinstance(value, FilesystemOpenOperationRecord):
        raise TypeError("value must be a FilesystemOpenOperationRecord")
    return (
        json.dumps(
            _record_data(value),
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def decode_filesystem_operation_record(payload: bytes) -> FilesystemOpenOperationRecord:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        root = _exact(
            json.loads(payload),
            {"schema_version", "record_type", "envelope", "payload"},
            "record",
        )
        if (
            root["schema_version"] != FILESYSTEM_OPERATION_SCHEMA_V02
            or root["record_type"] != "operation"
        ):
            raise FilesystemOperationDecodeError("record schema is unsupported")
        envelope_data = _exact(
            root["envelope"],
            {
                "record_id", "run_id", "producer_id", "producer_version",
                "raw_evidence_references", "observed_wall_time_utc",
                "observed_monotonic_time_ns", "source_host", "source_sequence",
                "clock_uncertainty_ns", "cause_record_ids",
            },
            "envelope",
        )
        references_data = envelope_data["raw_evidence_references"]
        if not isinstance(references_data, list):
            raise FilesystemOperationDecodeError("raw evidence references are invalid")
        evidence = tuple(
            RawEvidenceReference(
                **_exact(item, {"artifact_id", "record_locator"}, "raw evidence")
            )
            for item in references_data
        )
        body = _exact(
            root["payload"],
            {
                "initiator", "operation", "resource", "outcome", "native_errno",
                "access_modes", "source_observation", "correlation_status",
            },
            "payload",
        )
        initiator_data = _exact(
            body["initiator"],
            {
                "boot_id", "tgid", "tid", "cgroup_id", "uid", "gid", "comm",
                "observed_identity", "process_join_key", "strength",
            },
            "initiator",
        )
        initiator = FilesystemOperationInitiator(
            boot_id=initiator_data["boot_id"],
            tgid=initiator_data["tgid"],
            tid=initiator_data["tid"],
            cgroup_id=initiator_data["cgroup_id"],
            uid=initiator_data["uid"],
            gid=initiator_data["gid"],
            comm=_parse_binary(initiator_data["comm"], "comm"),
            observed_identity=initiator_data["observed_identity"],
            process_join_key=initiator_data["process_join_key"],
            strength=_enum(
                FilesystemInitiatorStrength,
                initiator_data["strength"],
                "initiator strength",
            ),
        )
        resource_data = _exact(
            body["resource"],
            {"observed_identity", "canonical_identity", "reference"},
            "resource",
        )
        resource = FilesystemOperationResource(
            resource_data["observed_identity"],
            resource_data["canonical_identity"],
            _parse_reference(resource_data["reference"]),
        )
        modes_data = body["access_modes"]
        if not isinstance(modes_data, list):
            raise FilesystemOperationDecodeError("access modes are invalid")
        record = FilesystemOpenOperationRecord(
            envelope=CanonicalRecordEnvelope(
                schema_version=FILESYSTEM_OPERATION_SCHEMA_V02,
                record_type=RecordType.OPERATION,
                record_id=envelope_data["record_id"],
                run_id=envelope_data["run_id"],
                producer_id=envelope_data["producer_id"],
                producer_version=envelope_data["producer_version"],
                raw_evidence_references=evidence,
                observed_wall_time_utc=_parse_timestamp(
                    envelope_data["observed_wall_time_utc"]
                ),
                observed_monotonic_time_ns=envelope_data["observed_monotonic_time_ns"],
                source_host=envelope_data["source_host"],
                source_sequence=envelope_data["source_sequence"],
                clock_uncertainty_ns=envelope_data["clock_uncertainty_ns"],
                cause_record_ids=tuple(envelope_data["cause_record_ids"]),
            ),
            initiator=initiator,
            operation=_enum(CanonicalFilesystemOperation, body["operation"], "operation"),
            resource=resource,
            outcome=_enum(FilesystemOperationOutcome, body["outcome"], "outcome"),
            native_errno=body["native_errno"],
            access_modes=tuple(
                _enum(FilesystemAccessMode, item, "access mode") for item in modes_data
            ),
            source_observation=body["source_observation"],
            correlation_status=_enum(
                CorrelationStatus, body["correlation_status"], "correlation status"
            ),
        )
        expected_id = canonical_record_id(
            schema_version=FILESYSTEM_OPERATION_SCHEMA_V02,
            producer_version=record.envelope.producer_version,
            content=filesystem_open_operation_identity_content(
                initiator=record.initiator,
                resource=record.resource,
                outcome=record.outcome.value,
                native_errno=record.native_errno,
                access_modes=tuple(item.value for item in record.access_modes),
                source_observation=record.source_observation,
                boot_ns=record.envelope.observed_monotonic_time_ns,
                source_host=record.envelope.source_host,
                source_sequence=record.envelope.source_sequence,
            ),
            evidence=record.envelope.raw_evidence_references,
        )
        if record.envelope.record_id != expected_id:
            raise FilesystemOperationDecodeError("record identity disagrees")
    except FilesystemOperationDecodeError:
        raise
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise FilesystemOperationDecodeError("record violates schema") from exc
    if encode_filesystem_operation_record(record) != payload:
        raise FilesystemOperationDecodeError("record is not canonical")
    return record


def validate_filesystem_operation_stream(
    records: Iterable[FilesystemOpenOperationRecord], *, expected_run_id: str,
    allow_sparse_source_sequences: bool = False,
) -> tuple[FilesystemOpenOperationRecord, ...]:
    result = tuple(records)
    if not result:
        raise FilesystemOperationStreamError("operation stream must not be empty")
    if not isinstance(expected_run_id, str) or not expected_run_id.strip():
        raise FilesystemOperationStreamError("expected_run_id must be non-empty")
    ids: set[str] = set()
    previous_sequence = 0
    for index, record in enumerate(result, 1):
        if not isinstance(record, FilesystemOpenOperationRecord):
            raise FilesystemOperationStreamError("stream record type is invalid")
        if record.envelope.run_id != expected_run_id:
            raise FilesystemOperationStreamError("run identity disagrees")
        sequence = record.envelope.source_sequence
        if allow_sparse_source_sequences:
            if sequence is None or sequence <= previous_sequence:
                raise FilesystemOperationStreamError("selected source sequences must strictly increase")
            previous_sequence = sequence
        elif sequence != index:
            raise FilesystemOperationStreamError("source sequence must be contiguous")
        if record.envelope.record_id in ids:
            raise FilesystemOperationStreamError("record identity is duplicated")
        ids.add(record.envelope.record_id)
    return result


def write_filesystem_operation_stream(
    path: Path,
    records: Iterable[FilesystemOpenOperationRecord],
    *,
    expected_run_id: str,
) -> None:
    destination = Path(path)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    if not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)
    validated = validate_filesystem_operation_stream(
        records, expected_run_id=expected_run_id
    )
    descriptor, name = tempfile.mkstemp(
        dir=destination.parent, prefix=f".{destination.name}.", suffix=".partial"
    )
    temporary = Path(name)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            for record in validated:
                stream.write(encode_filesystem_operation_record(record))
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def read_filesystem_operation_stream(
    path: Path, *, expected_run_id: str
) -> tuple[FilesystemOpenOperationRecord, ...]:
    source = Path(path)
    if source.is_symlink() or not source.is_file():
        raise FilesystemOperationDecodeError("stream must be a regular file")
    try:
        payload = source.read_bytes()
    except OSError as exc:
        raise FilesystemOperationDecodeError("cannot read stream") from exc
    return decode_filesystem_operation_stream(
        payload, expected_run_id=expected_run_id
    )


def decode_filesystem_operation_stream(
    payload: bytes, *, expected_run_id: str
) -> tuple[FilesystemOpenOperationRecord, ...]:
    """Decode and validate an already-read canonical operation stream."""

    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    records = []
    for number, line in enumerate(payload.splitlines(keepends=True), 1):
        if not line.strip():
            raise FilesystemOperationDecodeError(f"blank line at {number}")
        try:
            records.append(decode_filesystem_operation_record(line))
        except FilesystemOperationDecodeError as exc:
            raise FilesystemOperationDecodeError(f"{exc} at line {number}") from exc
    return validate_filesystem_operation_stream(records, expected_run_id=expected_run_id)
