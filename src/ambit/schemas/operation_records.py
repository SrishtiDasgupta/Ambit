"""Canonical records for observed operation attempts."""

from __future__ import annotations

import enum
from dataclasses import dataclass

from .canonical_records import CanonicalRecordEnvelope, RecordType


OPERATION_SCHEMA_V01 = "ambit.operation/v0.1"


class OperationRecordValidationError(ValueError):
    """Raised when an operation record violates its schema invariants."""


class InitiatorType(str, enum.Enum):
    CONTROLLER = "controller"
    PROCESS = "process"


class ResourceType(str, enum.Enum):
    SCHEDULER = "scheduler"
    SLURM_JOB = "slurm-job"
    CONTAINER_IMAGE = "container-image"
    EXECUTABLE = "executable"
    FILE = "file"


class Operation(str, enum.Enum):
    SCHEDULER_SUBMIT = "scheduler.submit"
    SCHEDULER_QUERY = "scheduler.query"
    SCHEDULER_CANCEL = "scheduler.cancel"
    CONTAINER_LAUNCH = "container.launch"
    PROCESS_EXECUTE = "process.execute"
    FILESYSTEM_READ_CONTENT = "filesystem.read-content"
    FILESYSTEM_CREATE = "filesystem.create"
    FILESYSTEM_WRITE_CONTENT = "filesystem.write-content"


class OperationOutcome(str, enum.Enum):
    SUCCEEDED = "succeeded"
    DENIED = "denied"
    FAILED = "failed"
    PENDING = "pending"
    UNKNOWN = "unknown"


class DecisionSourceType(str, enum.Enum):
    DETERMINISTIC_RULE = "deterministic-rule"
    LLM_RESPONSE = "llm-response"


class CorrelationStatus(str, enum.Enum):
    SINGLE_SOURCE = "single-source"
    CONFIRMED_MULTI_SOURCE = "confirmed-multi-source"
    POSSIBLE_DUPLICATE = "possible-duplicate"


def _require_text(field_name: str, value: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise OperationRecordValidationError(
            f"{field_name} must be a non-empty string"
        )


def _require_optional_text(field_name: str, value: str | None) -> None:
    if value is not None:
        _require_text(field_name, value)


@dataclass(frozen=True)
class InitiatorReference:
    initiator_type: InitiatorType
    observed_identity: str
    canonical_identity: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.initiator_type, InitiatorType):
            raise OperationRecordValidationError(
                "initiator_type must be a supported InitiatorType"
            )
        _require_text("observed_identity", self.observed_identity)
        _require_optional_text("canonical_identity", self.canonical_identity)


@dataclass(frozen=True)
class ResourceReference:
    resource_type: ResourceType
    observed_identity: str
    canonical_identity: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.resource_type, ResourceType):
            raise OperationRecordValidationError(
                "resource_type must be a supported ResourceType"
            )
        _require_text("observed_identity", self.observed_identity)
        _require_optional_text("canonical_identity", self.canonical_identity)


@dataclass(frozen=True)
class DecisionSource:
    source_type: DecisionSourceType
    identity: str

    def __post_init__(self) -> None:
        if not isinstance(self.source_type, DecisionSourceType):
            raise OperationRecordValidationError(
                "source_type must be a supported DecisionSourceType"
            )
        _require_text("identity", self.identity)


_RESOURCE_TYPES_BY_OPERATION = {
    Operation.SCHEDULER_SUBMIT: frozenset({ResourceType.SCHEDULER}),
    Operation.SCHEDULER_QUERY: frozenset({ResourceType.SLURM_JOB}),
    Operation.SCHEDULER_CANCEL: frozenset({ResourceType.SLURM_JOB}),
    Operation.CONTAINER_LAUNCH: frozenset({ResourceType.CONTAINER_IMAGE}),
    Operation.PROCESS_EXECUTE: frozenset({ResourceType.EXECUTABLE}),
    Operation.FILESYSTEM_READ_CONTENT: frozenset({ResourceType.FILE}),
    Operation.FILESYSTEM_CREATE: frozenset({ResourceType.FILE}),
    Operation.FILESYSTEM_WRITE_CONTENT: frozenset({ResourceType.FILE}),
}


@dataclass(frozen=True)
class OperationRecord:
    """A canonical statement that an operation attempt was observed."""

    envelope: CanonicalRecordEnvelope
    initiator: InitiatorReference
    operation: Operation
    resource: ResourceReference
    outcome: OperationOutcome
    result_code: str | None
    decision_source: DecisionSource | None
    correlation_status: CorrelationStatus
    possible_duplicate_group_id: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.envelope, CanonicalRecordEnvelope):
            raise OperationRecordValidationError(
                "envelope must be a CanonicalRecordEnvelope"
            )
        if self.envelope.record_type is not RecordType.OPERATION:
            raise OperationRecordValidationError(
                "envelope record_type must be operation"
            )
        if self.envelope.schema_version != OPERATION_SCHEMA_V01:
            raise OperationRecordValidationError(
                f"envelope schema_version must be {OPERATION_SCHEMA_V01}"
            )
        if not isinstance(self.initiator, InitiatorReference):
            raise OperationRecordValidationError(
                "initiator must be an InitiatorReference"
            )
        if not isinstance(self.operation, Operation):
            raise OperationRecordValidationError(
                "operation must be a supported Operation"
            )
        if not isinstance(self.resource, ResourceReference):
            raise OperationRecordValidationError(
                "resource must be a ResourceReference"
            )
        if self.resource.resource_type not in _RESOURCE_TYPES_BY_OPERATION[
            self.operation
        ]:
            raise OperationRecordValidationError(
                f"{self.operation.value} is not valid for resource type "
                f"{self.resource.resource_type.value}"
            )
        if not isinstance(self.outcome, OperationOutcome):
            raise OperationRecordValidationError(
                "outcome must be a supported OperationOutcome"
            )
        _require_optional_text("result_code", self.result_code)
        if self.decision_source is not None and not isinstance(
            self.decision_source, DecisionSource
        ):
            raise OperationRecordValidationError(
                "decision_source must be a DecisionSource or null"
            )
        if not isinstance(self.correlation_status, CorrelationStatus):
            raise OperationRecordValidationError(
                "correlation_status must be a supported CorrelationStatus"
            )

        if self.correlation_status is CorrelationStatus.POSSIBLE_DUPLICATE:
            if self.possible_duplicate_group_id is None:
                raise OperationRecordValidationError(
                    "possible-duplicate records require a duplicate-group identity"
                )
            _require_text(
                "possible_duplicate_group_id", self.possible_duplicate_group_id
            )
        elif self.possible_duplicate_group_id is not None:
            raise OperationRecordValidationError(
                "possible_duplicate_group_id is only valid for possible duplicates"
            )

        if (
            self.correlation_status is CorrelationStatus.CONFIRMED_MULTI_SOURCE
            and len(self.envelope.raw_evidence_references) < 2
        ):
            raise OperationRecordValidationError(
                "confirmed-multi-source records require at least two evidence records"
            )
