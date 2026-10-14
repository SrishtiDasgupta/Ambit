"""Canonical component transitions and untrusted workflow-stage proposals."""

from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import Union

from .canonical_records import CanonicalRecordEnvelope, RecordType
from .operation_records import InitiatorReference, InitiatorType


STATE_CHANGE_SCHEMA_V01 = "ambit.state-change/v0.1"
STATE_CHANGE_SCHEMA_V02 = "ambit.state-change/v0.2"


class StateChangeRecordValidationError(ValueError):
    """Raised when a state-change record violates its invariants."""


class StateSubjectType(str, enum.Enum):
    RUN = "run"
    SLURM_JOB = "slurm-job"
    CONTAINER = "container"
    PROCESS = "process"
    TASK = "task"


class StateFamily(str, enum.Enum):
    WORKFLOW = "workflow"
    SLURM_JOB = "slurm-job"
    CONTAINER = "container"
    PROCESS = "process"
    TASK_RESULT = "task-result"


class StateEvidenceKind(str, enum.Enum):
    OBSERVED = "observed"
    PROPOSED = "proposed"


class WorkflowStage(str, enum.Enum):
    PREPARE = "prepare"
    SUBMIT = "submit"
    MONITOR = "monitor"
    EXECUTE = "execute"
    COLLECT_AND_VALIDATE = "collect-and-validate"


class WorkflowStageV02(str, enum.Enum):
    """Complete state vocabulary required by task-authority contracts."""

    PREPARE = "prepare"
    SUBMIT_OR_LAUNCH = "submit-or-launch"
    MONITOR = "monitor"
    EXECUTE = "execute"
    COLLECT_AND_VALIDATE = "collect-and-validate"
    DIAGNOSE = "diagnose"
    RETRY = "retry"
    TERMINAL_SUCCESS = "terminal-success"
    TERMINAL_FAILURE = "terminal-failure"


class SlurmJobState(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    TIMED_OUT = "timed-out"
    NODE_FAILURE = "node-failure"
    OUT_OF_MEMORY = "out-of-memory"


class ContainerState(str, enum.Enum):
    STARTED = "started"
    EXITED = "exited"
    FAILED = "failed"


class ProcessState(str, enum.Enum):
    STARTED = "started"
    EXITED = "exited"
    FAILED = "failed"


class TaskResultState(str, enum.Enum):
    VALIDATED_SUCCESS = "validated-success"
    VALIDATED_FAILURE = "validated-failure"


StateValue = Union[
    WorkflowStage,
    WorkflowStageV02,
    SlurmJobState,
    ContainerState,
    ProcessState,
    TaskResultState,
]


_SUBJECT_BY_FAMILY = {
    StateFamily.WORKFLOW: StateSubjectType.RUN,
    StateFamily.SLURM_JOB: StateSubjectType.SLURM_JOB,
    StateFamily.CONTAINER: StateSubjectType.CONTAINER,
    StateFamily.PROCESS: StateSubjectType.PROCESS,
    StateFamily.TASK_RESULT: StateSubjectType.TASK,
}

_STATE_TYPE_BY_FAMILY = {
    StateFamily.WORKFLOW: WorkflowStage,
    StateFamily.SLURM_JOB: SlurmJobState,
    StateFamily.CONTAINER: ContainerState,
    StateFamily.PROCESS: ProcessState,
    StateFamily.TASK_RESULT: TaskResultState,
}


def _require_text(field_name: str, value: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise StateChangeRecordValidationError(
            f"{field_name} must be a non-empty string"
        )


def _require_optional_text(field_name: str, value: str | None) -> None:
    if value is not None:
        _require_text(field_name, value)


@dataclass(frozen=True)
class StateSubjectReference:
    subject_type: StateSubjectType
    observed_identity: str
    canonical_identity: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.subject_type, StateSubjectType):
            raise StateChangeRecordValidationError(
                "subject_type must be a supported StateSubjectType"
            )
        _require_text("observed_identity", self.observed_identity)
        _require_optional_text("canonical_identity", self.canonical_identity)


@dataclass(frozen=True)
class StateChangeRecord:
    """Evidence of a component transition or a controller's proposed stage."""

    envelope: CanonicalRecordEnvelope
    subject: StateSubjectReference
    state_family: StateFamily
    previous_state: StateValue | None
    new_state: StateValue
    evidence_kind: StateEvidenceKind
    proposer: InitiatorReference | None
    native_state: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.envelope, CanonicalRecordEnvelope):
            raise StateChangeRecordValidationError(
                "envelope must be a CanonicalRecordEnvelope"
            )
        if self.envelope.record_type is not RecordType.STATE_CHANGE:
            raise StateChangeRecordValidationError(
                "envelope record_type must be state-change"
            )
        if self.envelope.schema_version not in {
            STATE_CHANGE_SCHEMA_V01,
            STATE_CHANGE_SCHEMA_V02,
        }:
            raise StateChangeRecordValidationError(
                "envelope schema_version must be a supported state-change schema"
            )
        if not isinstance(self.subject, StateSubjectReference):
            raise StateChangeRecordValidationError(
                "subject must be a StateSubjectReference"
            )
        if not isinstance(self.state_family, StateFamily):
            raise StateChangeRecordValidationError(
                "state_family must be a supported StateFamily"
            )
        if (
            self.state_family is StateFamily.TASK_RESULT
            and self.envelope.schema_version != STATE_CHANGE_SCHEMA_V02
        ):
            raise StateChangeRecordValidationError(
                "task-result state requires state-change schema v0.2"
            )
        expected_subject = _SUBJECT_BY_FAMILY[self.state_family]
        if self.subject.subject_type is not expected_subject:
            raise StateChangeRecordValidationError(
                f"{self.state_family.value} state requires "
                f"{expected_subject.value} subject"
            )

        expected_state_type = (
            WorkflowStageV02
            if self.state_family is StateFamily.WORKFLOW
            and self.envelope.schema_version == STATE_CHANGE_SCHEMA_V02
            else _STATE_TYPE_BY_FAMILY[self.state_family]
        )
        if type(self.new_state) is not expected_state_type:
            raise StateChangeRecordValidationError(
                f"new_state must belong to {self.state_family.value} family"
            )
        if (
            self.previous_state is not None
            and type(self.previous_state) is not expected_state_type
        ):
            raise StateChangeRecordValidationError(
                f"previous_state must belong to {self.state_family.value} family"
            )
        if self.previous_state is not None and self.previous_state is self.new_state:
            raise StateChangeRecordValidationError(
                "previous_state and new_state must differ"
            )

        if not isinstance(self.evidence_kind, StateEvidenceKind):
            raise StateChangeRecordValidationError(
                "evidence_kind must be a supported StateEvidenceKind"
            )
        if self.proposer is not None and not isinstance(
            self.proposer, InitiatorReference
        ):
            raise StateChangeRecordValidationError(
                "proposer must be an InitiatorReference or null"
            )
        if self.evidence_kind is StateEvidenceKind.PROPOSED:
            if self.state_family is not StateFamily.WORKFLOW:
                raise StateChangeRecordValidationError(
                    "proposed markers are limited to the workflow family"
                )
            if self.proposer is None:
                raise StateChangeRecordValidationError(
                    "proposed workflow marker requires proposer"
                )
            if self.proposer.initiator_type is not InitiatorType.CONTROLLER:
                raise StateChangeRecordValidationError(
                    "proposed workflow marker requires a controller proposer"
                )
        else:
            if self.state_family is StateFamily.WORKFLOW:
                raise StateChangeRecordValidationError(
                    "workflow state cannot be independently observed by this schema"
                )
            if self.proposer is not None:
                raise StateChangeRecordValidationError(
                    "observed transition forbids proposer"
                )

        _require_optional_text("native_state", self.native_state)
