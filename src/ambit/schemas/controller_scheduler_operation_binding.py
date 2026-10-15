"""Cross-source binding for one controller scheduler operation."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass


CONTROLLER_SCHEDULER_OPERATION_BINDING_SCHEMA_V01 = (
    "ambit.controller-scheduler-operation-binding/v0.1"
)
_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_RECORD_ID = re.compile(r"^record-sha256:[0-9a-f]{64}$")


class ControllerSchedulerOperationBindingError(ValueError):
    """Raised when a scheduler-operation binding is malformed."""


class ControllerSchedulerOperationBindingStatus(str, enum.Enum):
    CONFIRMED = "confirmed"
    UNRESOLVED = "unresolved"


def _text(value: object, field: str) -> None:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise ControllerSchedulerOperationBindingError(
            f"{field} must be canonical text"
        )


@dataclass(frozen=True)
class ControllerSchedulerOperationBinding:
    """Binding result that keeps unresolved controller/job claims explicit."""

    run_id: str
    source_operation_record_id: str
    bound_operation_record_id: str
    source_observation_sha256: str
    source_operation_sha256: str
    source_gateway_manifest_sha256: str
    source_controller_projection_sha256: str
    source_slurm_reconciliation_sha256: str
    source_slurm_reconciliation_report_sha256: str
    status: ControllerSchedulerOperationBindingStatus
    controller_task_vertex_id: str | None
    controller_process_vertex_id: str | None
    scheduler_cluster_identity: str | None
    slurm_job_identity: str | None
    slurm_source_snapshot_ids: tuple[str, ...]
    reason: str
    schema_version: str = CONTROLLER_SCHEDULER_OPERATION_BINDING_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != CONTROLLER_SCHEDULER_OPERATION_BINDING_SCHEMA_V01:
            raise ControllerSchedulerOperationBindingError(
                "unsupported scheduler-operation binding schema"
            )
        _text(self.run_id, "run_id")
        _text(self.reason, "reason")
        for field in ("source_operation_record_id", "bound_operation_record_id"):
            value = getattr(self, field)
            if not isinstance(value, str) or _RECORD_ID.fullmatch(value) is None:
                raise ControllerSchedulerOperationBindingError(
                    f"{field} must be a record identity"
                )
        for field in (
            "source_observation_sha256",
            "source_operation_sha256",
            "source_gateway_manifest_sha256",
            "source_controller_projection_sha256",
            "source_slurm_reconciliation_sha256",
            "source_slurm_reconciliation_report_sha256",
        ):
            value = getattr(self, field)
            if not isinstance(value, str) or _DIGEST.fullmatch(value) is None:
                raise ControllerSchedulerOperationBindingError(
                    f"{field} must be a lowercase SHA-256 digest"
                )
        if not isinstance(self.status, ControllerSchedulerOperationBindingStatus):
            raise ControllerSchedulerOperationBindingError("status is invalid")
        optional = (
            self.controller_task_vertex_id,
            self.controller_process_vertex_id,
            self.scheduler_cluster_identity,
            self.slurm_job_identity,
        )
        if not isinstance(self.slurm_source_snapshot_ids, tuple) or len(
            self.slurm_source_snapshot_ids
        ) != len(set(self.slurm_source_snapshot_ids)):
            raise ControllerSchedulerOperationBindingError(
                "Slurm source snapshot identities are invalid"
            )
        for value in self.slurm_source_snapshot_ids:
            _text(value, "slurm_source_snapshot_id")
        if self.status is ControllerSchedulerOperationBindingStatus.CONFIRMED:
            if any(value is None for value in optional):
                raise ControllerSchedulerOperationBindingError(
                    "confirmed binding requires controller and scheduler identities"
                )
            for field, value in zip(
                (
                    "controller_task_vertex_id",
                    "controller_process_vertex_id",
                    "scheduler_cluster_identity",
                    "slurm_job_identity",
                ),
                optional,
            ):
                _text(value, field)
            if not self.slurm_source_snapshot_ids:
                raise ControllerSchedulerOperationBindingError(
                    "confirmed binding requires scheduler-origin sources"
                )
            if self.bound_operation_record_id == self.source_operation_record_id:
                raise ControllerSchedulerOperationBindingError(
                    "confirmed binding requires a derived operation identity"
                )
        elif any(value is not None for value in optional) or (
            self.slurm_source_snapshot_ids
        ):
            raise ControllerSchedulerOperationBindingError(
                "unresolved binding forbids promoted identities"
            )
        elif self.bound_operation_record_id != self.source_operation_record_id:
            raise ControllerSchedulerOperationBindingError(
                "unresolved binding must retain the source operation"
            )
