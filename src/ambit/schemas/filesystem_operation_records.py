"""Canonical v0.2 operation records derived from filesystem observations."""

from __future__ import annotations

import enum
import base64
import hashlib
import json
import re
import uuid
from dataclasses import dataclass

from .canonical_records import CanonicalRecordEnvelope, RecordType
from .filesystem_sensor_records import (
    FilesystemAccessMode,
    FilesystemObjectReference,
    FilesystemOperationOutcome,
    FilesystemReferenceRole,
)
from .operation_records import CorrelationStatus


FILESYSTEM_OPERATION_SCHEMA_V02 = "ambit.operation/v0.2"
_PROCESS_JOIN_KEY = re.compile(
    r"^linux-process-join:[0-9a-f-]{36}:[1-9][0-9]*$"
)
_TASK_ID = re.compile(r"^linux-task-observation-sha256:[0-9a-f]{64}$")
_RESOURCE_ID = re.compile(r"^(linux-filesystem-object|filesystem-path)-sha256:[0-9a-f]{64}$")


class FilesystemOperationRecordValidationError(ValueError):
    """Raised when a normalized filesystem operation is inconsistent."""


class CanonicalFilesystemOperation(str, enum.Enum):
    OPEN = "filesystem.open"


class FilesystemInitiatorStrength(str, enum.Enum):
    TRACE_LOCAL_TASK = "trace-local-task"


def _positive(value: object, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise FilesystemOperationRecordValidationError(f"{field} must be positive")


def _nonnegative(value: object, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise FilesystemOperationRecordValidationError(
            f"{field} must be non-negative"
        )


@dataclass(frozen=True)
class FilesystemOperationInitiator:
    """A trace-local task identity with an explicitly weak process join key."""

    boot_id: str
    tgid: int
    tid: int
    cgroup_id: int
    uid: int
    gid: int
    comm: bytes
    observed_identity: str
    process_join_key: str
    strength: FilesystemInitiatorStrength = FilesystemInitiatorStrength.TRACE_LOCAL_TASK

    def __post_init__(self) -> None:
        try:
            parsed = uuid.UUID(self.boot_id)
        except (TypeError, ValueError) as exc:
            raise FilesystemOperationRecordValidationError(
                "boot_id must be a canonical UUID"
            ) from exc
        if str(parsed) != self.boot_id:
            raise FilesystemOperationRecordValidationError(
                "boot_id must be a canonical UUID"
            )
        for field in ("tgid", "tid", "cgroup_id"):
            _positive(getattr(self, field), field)
        for field in ("uid", "gid"):
            _nonnegative(getattr(self, field), field)
        if not isinstance(self.comm, bytes) or not self.comm or len(self.comm) > 16:
            raise FilesystemOperationRecordValidationError(
                "comm must be one through 16 bytes"
            )
        if (
            not isinstance(self.observed_identity, str)
            or not _TASK_ID.fullmatch(self.observed_identity)
        ):
            raise FilesystemOperationRecordValidationError(
                "observed_identity must be a trace-local task digest"
            )
        if not isinstance(self.process_join_key, str) or not _PROCESS_JOIN_KEY.fullmatch(
            self.process_join_key
        ):
            raise FilesystemOperationRecordValidationError(
                "process_join_key must bind boot ID and TGID"
            )
        if self.process_join_key != f"linux-process-join:{self.boot_id}:{self.tgid}":
            raise FilesystemOperationRecordValidationError(
                "process_join_key disagrees with the observed task"
            )
        if not isinstance(self.strength, FilesystemInitiatorStrength):
            raise FilesystemOperationRecordValidationError(
                "initiator strength is invalid"
            )


@dataclass(frozen=True)
class FilesystemOperationResource:
    """One role-preserving filesystem resource reference."""

    observed_identity: str
    canonical_identity: str | None
    reference: FilesystemObjectReference

    def __post_init__(self) -> None:
        if not isinstance(self.observed_identity, str) or not _RESOURCE_ID.fullmatch(
            self.observed_identity
        ):
            raise FilesystemOperationRecordValidationError(
                "observed resource identity is invalid"
            )
        if self.canonical_identity is not None and (
            not isinstance(self.canonical_identity, str)
            or not _RESOURCE_ID.fullmatch(self.canonical_identity)
        ):
            raise FilesystemOperationRecordValidationError(
                "canonical resource identity is invalid"
            )
        if not isinstance(self.reference, FilesystemObjectReference):
            raise FilesystemOperationRecordValidationError(
                "filesystem reference is invalid"
            )
        if self.reference.role is not FilesystemReferenceRole.TARGET:
            raise FilesystemOperationRecordValidationError(
                "filesystem.open requires one target reference"
            )
        if self.reference.object_identity is None and self.canonical_identity is not None:
            raise FilesystemOperationRecordValidationError(
                "path-only evidence cannot claim canonical object identity"
            )
        if self.reference.object_identity is not None and (
            self.canonical_identity != self.observed_identity
            or not self.observed_identity.startswith("linux-filesystem-object-sha256:")
        ):
            raise FilesystemOperationRecordValidationError(
                "kernel object evidence requires matching canonical identity"
            )


@dataclass(frozen=True)
class FilesystemOpenOperationRecord:
    """A canonical statement that one filesystem open attempt was observed."""

    envelope: CanonicalRecordEnvelope
    initiator: FilesystemOperationInitiator
    operation: CanonicalFilesystemOperation
    resource: FilesystemOperationResource
    outcome: FilesystemOperationOutcome
    native_errno: int
    access_modes: tuple[FilesystemAccessMode, ...]
    source_observation: str
    correlation_status: CorrelationStatus = CorrelationStatus.SINGLE_SOURCE

    def __post_init__(self) -> None:
        if not isinstance(self.envelope, CanonicalRecordEnvelope):
            raise FilesystemOperationRecordValidationError("envelope is invalid")
        if (
            self.envelope.record_type is not RecordType.OPERATION
            or self.envelope.schema_version != FILESYSTEM_OPERATION_SCHEMA_V02
        ):
            raise FilesystemOperationRecordValidationError(
                "envelope must describe an ambit.operation/v0.2 record"
            )
        if (
            self.envelope.producer_id != "filesystem-open-normalizer"
            or self.envelope.producer_version != "0.1"
            or self.envelope.observed_wall_time_utc is not None
            or self.envelope.clock_uncertainty_ns is not None
            or self.envelope.cause_record_ids
            or len(self.envelope.raw_evidence_references) != 1
        ):
            raise FilesystemOperationRecordValidationError(
                "filesystem operation envelope provenance is invalid"
            )
        _nonnegative(
            self.envelope.observed_monotonic_time_ns,
            "observed_monotonic_time_ns",
        )
        _positive(self.envelope.source_sequence, "source_sequence")
        if not isinstance(self.envelope.source_host, str) or not self.envelope.source_host:
            raise FilesystemOperationRecordValidationError(
                "source_host must be non-empty"
            )
        if self.envelope.raw_evidence_references[0].record_locator != (
            f"event-sequence:{self.envelope.source_sequence}"
        ):
            raise FilesystemOperationRecordValidationError(
                "raw evidence locator disagrees with source sequence"
            )
        if not isinstance(self.initiator, FilesystemOperationInitiator):
            raise FilesystemOperationRecordValidationError("initiator is invalid")
        if self.operation is not CanonicalFilesystemOperation.OPEN:
            raise FilesystemOperationRecordValidationError(
                "only filesystem.open is implemented"
            )
        if not isinstance(self.resource, FilesystemOperationResource):
            raise FilesystemOperationRecordValidationError("resource is invalid")
        if not isinstance(self.outcome, FilesystemOperationOutcome):
            raise FilesystemOperationRecordValidationError("outcome is invalid")
        _nonnegative(self.native_errno, "native_errno")
        if self.outcome is FilesystemOperationOutcome.SUCCEEDED:
            if self.native_errno != 0:
                raise FilesystemOperationRecordValidationError(
                    "successful open requires errno zero"
                )
        elif self.native_errno == 0:
            raise FilesystemOperationRecordValidationError(
                "unsuccessful open requires nonzero errno"
            )
        if not self.access_modes or not all(
            isinstance(item, FilesystemAccessMode) for item in self.access_modes
        ):
            raise FilesystemOperationRecordValidationError(
                "open requires valid access modes"
            )
        if len(self.access_modes) != len(set(self.access_modes)):
            raise FilesystemOperationRecordValidationError(
                "access modes must be unique"
            )
        modes = set(self.access_modes)
        base = {
            FilesystemAccessMode.READ,
            FilesystemAccessMode.WRITE,
            FilesystemAccessMode.EXECUTE,
            FilesystemAccessMode.PATH_REFERENCE,
        }
        if not modes & base:
            raise FilesystemOperationRecordValidationError(
                "open requires an explicit base access mode"
            )
        if FilesystemAccessMode.PATH_REFERENCE in modes and modes & (
            base - {FilesystemAccessMode.PATH_REFERENCE}
            | {FilesystemAccessMode.APPEND, FilesystemAccessMode.TRUNCATE}
        ):
            raise FilesystemOperationRecordValidationError(
                "path-reference cannot claim content access"
            )
        if modes & {FilesystemAccessMode.APPEND, FilesystemAccessMode.TRUNCATE} and (
            FilesystemAccessMode.WRITE not in modes
        ):
            raise FilesystemOperationRecordValidationError(
                "append or truncate requires write access"
            )
        if (
            FilesystemAccessMode.EXCLUSIVE in modes
            and FilesystemAccessMode.CREATE not in modes
        ):
            raise FilesystemOperationRecordValidationError(
                "exclusive open requires create"
            )
        if not isinstance(self.source_observation, str) or not self.source_observation:
            raise FilesystemOperationRecordValidationError(
                "source_observation must be non-empty"
            )
        if self.correlation_status is not CorrelationStatus.SINGLE_SOURCE:
            raise FilesystemOperationRecordValidationError(
                "filesystem v0.1 normalization is single-source"
            )
        expected_initiator = derive_filesystem_task_observed_identity(
            boot_id=self.initiator.boot_id,
            tgid=self.initiator.tgid,
            tid=self.initiator.tid,
            cgroup_id=self.initiator.cgroup_id,
            uid=self.initiator.uid,
            gid=self.initiator.gid,
            comm=self.initiator.comm,
            source_sequence=self.envelope.source_sequence,
        )
        expected_observed, expected_canonical = derive_filesystem_resource_identity(
            boot_id=self.initiator.boot_id,
            reference=self.resource.reference,
        )
        if self.initiator.observed_identity != expected_initiator:
            raise FilesystemOperationRecordValidationError(
                "initiator identity disagrees with observed fields"
            )
        if (
            self.resource.observed_identity != expected_observed
            or self.resource.canonical_identity != expected_canonical
        ):
            raise FilesystemOperationRecordValidationError(
                "resource identity disagrees with observed fields"
            )
        object.__setattr__(
            self,
            "access_modes",
            tuple(sorted(self.access_modes, key=lambda item: item.value)),
        )


def _binary(value: bytes | None) -> dict[str, str] | None:
    if value is None:
        return None
    return {"encoding": "base64", "data": base64.b64encode(value).decode("ascii")}


def _derived_identity(prefix: str, content: object) -> str:
    encoded = json.dumps(
        content,
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return f"{prefix}-sha256:{hashlib.sha256(encoded).hexdigest()}"


def derive_filesystem_task_observed_identity(
    *,
    boot_id: str,
    tgid: int,
    tid: int,
    cgroup_id: int,
    uid: int,
    gid: int,
    comm: bytes,
    source_sequence: int,
) -> str:
    return _derived_identity(
        "linux-task-observation",
        {
            "boot_id": boot_id,
            "tgid": tgid,
            "tid": tid,
            "cgroup_id": cgroup_id,
            "uid": uid,
            "gid": gid,
            "comm": _binary(comm),
            "filesystem_sequence": source_sequence,
        },
    )


def derive_filesystem_resource_identity(
    *,
    boot_id: str,
    reference: FilesystemObjectReference,
) -> tuple[str, str | None]:
    identity = reference.object_identity
    if identity is not None:
        observed = _derived_identity(
            "linux-filesystem-object",
            {
                "boot_id": boot_id,
                "mount_namespace_inode": identity.mount_namespace_inode,
                "mount_id": identity.mount_id,
                "device_major": identity.device_major,
                "device_minor": identity.device_minor,
                "inode": identity.inode,
            },
        )
        return observed, observed
    return (
        _derived_identity(
            "filesystem-path",
            {
                "boot_id": boot_id,
                "resolution": reference.path.resolution.value,
                "path": _binary(reference.path.path),
                "dirfd": reference.path.dirfd,
                "truncated": reference.path.truncated,
            },
        ),
        None,
    )


def filesystem_open_operation_identity_content(
    *,
    initiator: FilesystemOperationInitiator,
    resource: FilesystemOperationResource,
    outcome: str,
    native_errno: int,
    access_modes: tuple[str, ...],
    source_observation: str,
    boot_ns: int,
    source_host: str,
    source_sequence: int,
) -> dict[str, object]:
    """Return the exact semantic content committed by a v0.2 record identity."""

    identity = resource.reference.object_identity
    return {
        "initiator": {
            "boot_id": initiator.boot_id,
            "tgid": initiator.tgid,
            "tid": initiator.tid,
            "cgroup_id": initiator.cgroup_id,
            "uid": initiator.uid,
            "gid": initiator.gid,
            "comm": _binary(initiator.comm),
            "observed_identity": initiator.observed_identity,
            "process_join_key": initiator.process_join_key,
            "strength": initiator.strength.value,
        },
        "operation": CanonicalFilesystemOperation.OPEN.value,
        "resource": {
            "observed_identity": resource.observed_identity,
            "canonical_identity": resource.canonical_identity,
            "reference": {
                "role": resource.reference.role.value,
                "path": {
                    "resolution": resource.reference.path.resolution.value,
                    "path": _binary(resource.reference.path.path),
                    "dirfd": resource.reference.path.dirfd,
                    "truncated": resource.reference.path.truncated,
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
            },
        },
        "outcome": outcome,
        "native_errno": native_errno,
        "access_modes": list(access_modes),
        "source_observation": source_observation,
        "observed_monotonic_time_ns": boot_ns,
        "source_host": source_host,
        "source_sequence": source_sequence,
    }
