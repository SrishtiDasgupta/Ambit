"""Resource vertices and operation assertions for filesystem graph v0.2 input."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass

from .filesystem_operation_records import (
    CanonicalFilesystemOperation,
    FilesystemOperationResource,
)
from .filesystem_sensor_records import FilesystemAccessMode, FilesystemOperationOutcome
from .filesystem_process_bindings import FilesystemProcessBindingStatus


FILESYSTEM_OPERATION_GRAPH_SCHEMA_V01 = (
    "ambit.job-graph-filesystem-projection/v0.1"
)
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_RECORD_ID = re.compile(r"^record-sha256:[0-9a-f]{64}$")
_VERTEX_ID = re.compile(r"^filesystem-resource-vertex-sha256:[0-9a-f]{64}$")
_ASSERTION_ID = re.compile(r"^filesystem-operation-assertion-sha256:[0-9a-f]{64}$")


class FilesystemOperationGraphValidationError(ValueError):
    """Raised when a filesystem graph projection loses or strengthens evidence."""


class FilesystemResourceIdentityStrength(str, enum.Enum):
    KERNEL_OBJECT = "kernel-object"
    PATH_OBSERVATION = "path-observation"


def _text(value: object, field: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise FilesystemOperationGraphValidationError(f"{field} must be non-empty")


def _digest(value: object, field: str) -> None:
    if not isinstance(value, str) or _SHA256.fullmatch(value) is None:
        raise FilesystemOperationGraphValidationError(f"{field} must be SHA-256")


@dataclass(frozen=True)
class FilesystemResourceVertex:
    vertex_id: str
    resource: FilesystemOperationResource
    identity_strength: FilesystemResourceIdentityStrength
    supporting_operation_record_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.vertex_id, str) or _VERTEX_ID.fullmatch(
            self.vertex_id
        ) is None:
            raise FilesystemOperationGraphValidationError("resource vertex ID is invalid")
        if not isinstance(self.resource, FilesystemOperationResource):
            raise FilesystemOperationGraphValidationError("resource is invalid")
        if not isinstance(self.identity_strength, FilesystemResourceIdentityStrength):
            raise FilesystemOperationGraphValidationError(
                "resource identity strength is invalid"
            )
        expected = (
            FilesystemResourceIdentityStrength.KERNEL_OBJECT
            if self.resource.canonical_identity is not None
            else FilesystemResourceIdentityStrength.PATH_OBSERVATION
        )
        if self.identity_strength is not expected:
            raise FilesystemOperationGraphValidationError(
                "resource strength disagrees with source evidence"
            )
        if (
            not isinstance(self.supporting_operation_record_ids, tuple)
            or not self.supporting_operation_record_ids
            or len(self.supporting_operation_record_ids)
            != len(set(self.supporting_operation_record_ids))
            or not all(
                isinstance(item, str) and _RECORD_ID.fullmatch(item)
                for item in self.supporting_operation_record_ids
            )
        ):
            raise FilesystemOperationGraphValidationError(
                "resource support records are invalid"
            )
        object.__setattr__(
            self,
            "supporting_operation_record_ids",
            tuple(sorted(self.supporting_operation_record_ids)),
        )


@dataclass(frozen=True)
class FilesystemOperationAssertion:
    assertion_id: str
    operation_record_id: str
    operation_source_sequence: int
    observed_monotonic_time_ns: int
    operation: CanonicalFilesystemOperation
    outcome: FilesystemOperationOutcome
    native_errno: int
    access_modes: tuple[FilesystemAccessMode, ...]
    binding_status: FilesystemProcessBindingStatus
    process_vertex_id: str | None
    task_vertex_id: str | None
    resource_vertex_id: str
    supporting_process_sequences: tuple[int, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.assertion_id, str) or _ASSERTION_ID.fullmatch(
            self.assertion_id
        ) is None:
            raise FilesystemOperationGraphValidationError("assertion ID is invalid")
        if not isinstance(self.operation_record_id, str) or _RECORD_ID.fullmatch(
            self.operation_record_id
        ) is None:
            raise FilesystemOperationGraphValidationError("operation record ID is invalid")
        for field in ("operation_source_sequence",):
            value = getattr(self, field)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise FilesystemOperationGraphValidationError(f"{field} must be positive")
        if (
            isinstance(self.observed_monotonic_time_ns, bool)
            or not isinstance(self.observed_monotonic_time_ns, int)
            or self.observed_monotonic_time_ns < 0
        ):
            raise FilesystemOperationGraphValidationError("operation time is invalid")
        if self.operation is not CanonicalFilesystemOperation.OPEN:
            raise FilesystemOperationGraphValidationError("operation is unsupported")
        if not isinstance(self.outcome, FilesystemOperationOutcome):
            raise FilesystemOperationGraphValidationError("outcome is invalid")
        if (
            isinstance(self.native_errno, bool)
            or not isinstance(self.native_errno, int)
            or self.native_errno < 0
        ):
            raise FilesystemOperationGraphValidationError("native errno is invalid")
        if not self.access_modes or not all(
            isinstance(item, FilesystemAccessMode) for item in self.access_modes
        ) or len(self.access_modes) != len(set(self.access_modes)):
            raise FilesystemOperationGraphValidationError("access modes are invalid")
        if not isinstance(self.binding_status, FilesystemProcessBindingStatus):
            raise FilesystemOperationGraphValidationError("binding status is invalid")
        if not isinstance(self.resource_vertex_id, str) or _VERTEX_ID.fullmatch(
            self.resource_vertex_id
        ) is None:
            raise FilesystemOperationGraphValidationError("resource endpoint is invalid")
        if self.binding_status is FilesystemProcessBindingStatus.CONFIRMED_TASK_AND_PROCESS:
            _text(self.process_vertex_id, "process_vertex_id")
            _text(self.task_vertex_id, "task_vertex_id")
        elif self.binding_status is FilesystemProcessBindingStatus.CONFIRMED_PROCESS_ONLY:
            _text(self.process_vertex_id, "process_vertex_id")
            if self.task_vertex_id is not None:
                raise FilesystemOperationGraphValidationError(
                    "process-only assertion cannot name a task"
                )
        elif self.process_vertex_id is not None or self.task_vertex_id is not None:
            raise FilesystemOperationGraphValidationError(
                "unconfirmed assertion cannot select an initiator"
            )
        if (
            not isinstance(self.supporting_process_sequences, tuple)
            or len(self.supporting_process_sequences)
            != len(set(self.supporting_process_sequences))
            or not all(
                isinstance(item, int) and not isinstance(item, bool) and item > 0
                for item in self.supporting_process_sequences
            )
        ):
            raise FilesystemOperationGraphValidationError(
                "process sequence support is invalid"
            )
        object.__setattr__(
            self, "access_modes", tuple(sorted(self.access_modes, key=lambda item: item.value))
        )
        object.__setattr__(
            self, "supporting_process_sequences", tuple(sorted(self.supporting_process_sequences))
        )


@dataclass(frozen=True)
class FilesystemOperationGraphProjection:
    run_id: str
    source_operation_stream_sha256: str
    source_binding_set_sha256: str
    resources: tuple[FilesystemResourceVertex, ...]
    assertions: tuple[FilesystemOperationAssertion, ...]
    schema_version: str = FILESYSTEM_OPERATION_GRAPH_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != FILESYSTEM_OPERATION_GRAPH_SCHEMA_V01:
            raise FilesystemOperationGraphValidationError("projection schema is unsupported")
        _text(self.run_id, "run_id")
        _digest(self.source_operation_stream_sha256, "source_operation_stream_sha256")
        _digest(self.source_binding_set_sha256, "source_binding_set_sha256")
        if not self.resources or not all(
            isinstance(item, FilesystemResourceVertex) for item in self.resources
        ):
            raise FilesystemOperationGraphValidationError("resources are invalid")
        if not self.assertions or not all(
            isinstance(item, FilesystemOperationAssertion) for item in self.assertions
        ):
            raise FilesystemOperationGraphValidationError("assertions are invalid")
        vertex_ids = [item.vertex_id for item in self.resources]
        assertion_ids = [item.assertion_id for item in self.assertions]
        operation_ids = [item.operation_record_id for item in self.assertions]
        sequences = [item.operation_source_sequence for item in self.assertions]
        if len(vertex_ids) != len(set(vertex_ids)):
            raise FilesystemOperationGraphValidationError("resource vertex is duplicated")
        if len(assertion_ids) != len(set(assertion_ids)) or len(
            operation_ids
        ) != len(set(operation_ids)):
            raise FilesystemOperationGraphValidationError("operation assertion is duplicated")
        if sorted(sequences) != list(range(1, len(sequences) + 1)):
            raise FilesystemOperationGraphValidationError("operation accounting is incomplete")
        resources = {item.vertex_id: item for item in self.resources}
        expected_support: dict[str, set[str]] = {item.vertex_id: set() for item in self.resources}
        for assertion in self.assertions:
            if assertion.resource_vertex_id not in resources:
                raise FilesystemOperationGraphValidationError("assertion resource is missing")
            expected_support[assertion.resource_vertex_id].add(assertion.operation_record_id)
        if any(
            set(resources[key].supporting_operation_record_ids) != expected
            for key, expected in expected_support.items()
        ):
            raise FilesystemOperationGraphValidationError("resource support accounting disagrees")
        object.__setattr__(
            self,
            "resources",
            tuple(sorted(self.resources, key=lambda item: item.vertex_id)),
        )
        object.__setattr__(
            self,
            "assertions",
            tuple(sorted(self.assertions, key=lambda item: item.operation_source_sequence)),
        )
