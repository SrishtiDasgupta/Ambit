"""Fail-closed recovery record for an interrupted scheduler gateway attempt."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass


CONTROLLER_SCHEDULER_OPERATION_RECOVERY_SCHEMA_V01 = (
    "ambit.controller-scheduler-operation-recovery/v0.1"
)
_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_RECORD_ID = re.compile(r"^record-sha256:[0-9a-f]{64}$")


class ControllerSchedulerOperationRecoveryError(ValueError):
    """Raised when recovery would obscure an interrupted attempt."""


class ControllerSchedulerOperationRecoveryPhase(str, enum.Enum):
    REQUEST_RECORDED = "request-recorded"
    STDOUT_RECORDED = "stdout-recorded"
    OUTPUTS_RECORDED = "outputs-recorded"
    OBSERVATION_RECORDED = "observation-recorded"
    OPERATION_RECORDED = "operation-recorded"
    PROVENANCE_RECORDED = "provenance-recorded"
    SEALED_UNPUBLISHED = "sealed-unpublished"


class ControllerSchedulerOperationRecoveryDisposition(str, enum.Enum):
    INTERRUPTED_UNKNOWN = "interrupted-unknown"
    COMPLETED_UNPUBLISHED = "completed-unpublished"


def _text(value: object, field: str) -> None:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise ControllerSchedulerOperationRecoveryError(
            f"{field} must be canonical text"
        )


@dataclass(frozen=True)
class ControllerSchedulerOperationRecovery:
    """One derived record that never rewrites or resumes its partial source."""

    run_id: str
    operation_id: str
    source_sequence: int
    source_partial_manifest_sha256: str
    source_file_names: tuple[str, ...]
    phase: ControllerSchedulerOperationRecoveryPhase
    disposition: ControllerSchedulerOperationRecoveryDisposition
    recovered_operation_record_id: str
    command_completion_confirmed: bool
    original_publication_completed: bool
    schema_version: str = CONTROLLER_SCHEDULER_OPERATION_RECOVERY_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != CONTROLLER_SCHEDULER_OPERATION_RECOVERY_SCHEMA_V01:
            raise ControllerSchedulerOperationRecoveryError(
                "unsupported recovery schema"
            )
        _text(self.run_id, "run_id")
        _text(self.operation_id, "operation_id")
        if (
            isinstance(self.source_sequence, bool)
            or not isinstance(self.source_sequence, int)
            or self.source_sequence < 1
        ):
            raise ControllerSchedulerOperationRecoveryError(
                "source_sequence must be positive"
            )
        if (
            not isinstance(self.source_partial_manifest_sha256, str)
            or _DIGEST.fullmatch(self.source_partial_manifest_sha256) is None
        ):
            raise ControllerSchedulerOperationRecoveryError(
                "source partial manifest digest is invalid"
            )
        if (
            not isinstance(self.source_file_names, tuple)
            or not self.source_file_names
            or len(self.source_file_names) != len(set(self.source_file_names))
        ):
            raise ControllerSchedulerOperationRecoveryError(
                "source file names are invalid"
            )
        for name in self.source_file_names:
            _text(name, "source file name")
            if "/" in name or name in {".", ".."}:
                raise ControllerSchedulerOperationRecoveryError(
                    "source file name is unsafe"
                )
        if not isinstance(self.phase, ControllerSchedulerOperationRecoveryPhase):
            raise ControllerSchedulerOperationRecoveryError("phase is invalid")
        if not isinstance(
            self.disposition, ControllerSchedulerOperationRecoveryDisposition
        ):
            raise ControllerSchedulerOperationRecoveryError(
                "disposition is invalid"
            )
        if (
            not isinstance(self.recovered_operation_record_id, str)
            or _RECORD_ID.fullmatch(self.recovered_operation_record_id) is None
        ):
            raise ControllerSchedulerOperationRecoveryError(
                "recovered operation record identity is invalid"
            )
        if not isinstance(self.command_completion_confirmed, bool) or not isinstance(
            self.original_publication_completed, bool
        ):
            raise ControllerSchedulerOperationRecoveryError(
                "recovery flags must be boolean"
            )
        if self.original_publication_completed:
            raise ControllerSchedulerOperationRecoveryError(
                "recovery cannot claim original publication"
            )
        completed = (
            self.phase
            is ControllerSchedulerOperationRecoveryPhase.SEALED_UNPUBLISHED
        )
        if completed != self.command_completion_confirmed or completed != (
            self.disposition
            is ControllerSchedulerOperationRecoveryDisposition.COMPLETED_UNPUBLISHED
        ):
            raise ControllerSchedulerOperationRecoveryError(
                "recovery completion semantics disagree"
            )
