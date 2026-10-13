"""Evidence-bounded joins from network initiators to process projections."""

from __future__ import annotations

import enum
import re
import uuid
from dataclasses import dataclass


NETWORK_PROCESS_BINDING_SCHEMA_V01 = "ambit.network-process-binding/v0.1"
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_RECORD_ID = re.compile(r"^record-sha256:[0-9a-f]{64}$")
_TASK_ID = re.compile(r"^linux-task-observation-sha256:[0-9a-f]{64}$")


class NetworkProcessBindingValidationError(ValueError):
    """Raised when a network/process join overstates or loses evidence."""


class NetworkProcessBindingStatus(str, enum.Enum):
    CONFIRMED_TASK_AND_PROCESS = "confirmed-task-and-process"
    CONFIRMED_PROCESS_ONLY = "confirmed-process-only"
    UNRESOLVED_PROCESS = "unresolved-process"
    AMBIGUOUS_PROCESS = "ambiguous-process"


def _text(value: object, field: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise NetworkProcessBindingValidationError(f"{field} must be non-empty")


def _positive(value: object, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise NetworkProcessBindingValidationError(f"{field} must be positive")


@dataclass(frozen=True)
class NetworkProcessBinding:
    operation_record_id: str
    operation_source_sequence: int
    operation_boot_ns: int
    initiator_observed_identity: str
    boot_id: str
    tgid: int
    tid: int
    status: NetworkProcessBindingStatus
    process_vertex_id: str | None
    task_vertex_id: str | None
    candidate_process_vertex_ids: tuple[str, ...]
    supporting_process_sequences: tuple[int, ...]
    reason: str

    def __post_init__(self) -> None:
        if not isinstance(self.operation_record_id, str) or _RECORD_ID.fullmatch(
            self.operation_record_id
        ) is None:
            raise NetworkProcessBindingValidationError("operation record ID is invalid")
        _positive(self.operation_source_sequence, "operation_source_sequence")
        if (
            isinstance(self.operation_boot_ns, bool)
            or not isinstance(self.operation_boot_ns, int)
            or self.operation_boot_ns < 0
        ):
            raise NetworkProcessBindingValidationError("operation time is invalid")
        if not isinstance(self.initiator_observed_identity, str) or _TASK_ID.fullmatch(
            self.initiator_observed_identity
        ) is None:
            raise NetworkProcessBindingValidationError("initiator identity is invalid")
        try:
            parsed = uuid.UUID(self.boot_id)
        except (TypeError, ValueError) as exc:
            raise NetworkProcessBindingValidationError("boot ID is invalid") from exc
        if str(parsed) != self.boot_id:
            raise NetworkProcessBindingValidationError("boot ID is invalid")
        _positive(self.tgid, "tgid")
        _positive(self.tid, "tid")
        if not isinstance(self.status, NetworkProcessBindingStatus):
            raise NetworkProcessBindingValidationError("status is invalid")
        _text(self.reason, "reason")
        for field, values in (
            ("candidate_process_vertex_ids", self.candidate_process_vertex_ids),
            ("supporting_process_sequences", self.supporting_process_sequences),
        ):
            if not isinstance(values, tuple) or len(values) != len(set(values)):
                raise NetworkProcessBindingValidationError(f"{field} is invalid")
        if not all(isinstance(item, str) and item for item in self.candidate_process_vertex_ids):
            raise NetworkProcessBindingValidationError("candidate process is invalid")
        if not all(
            isinstance(item, int) and not isinstance(item, bool) and item > 0
            for item in self.supporting_process_sequences
        ):
            raise NetworkProcessBindingValidationError("process support is invalid")
        confirmed = self.status in (
            NetworkProcessBindingStatus.CONFIRMED_TASK_AND_PROCESS,
            NetworkProcessBindingStatus.CONFIRMED_PROCESS_ONLY,
        )
        if confirmed:
            _text(self.process_vertex_id, "process_vertex_id")
            if self.candidate_process_vertex_ids != (self.process_vertex_id,):
                raise NetworkProcessBindingValidationError(
                    "confirmed binding requires its selected candidate"
                )
        elif self.process_vertex_id is not None or self.task_vertex_id is not None:
            raise NetworkProcessBindingValidationError(
                "unconfirmed binding cannot select an endpoint"
            )
        if self.status is NetworkProcessBindingStatus.CONFIRMED_TASK_AND_PROCESS:
            _text(self.task_vertex_id, "task_vertex_id")
        elif self.task_vertex_id is not None:
            raise NetworkProcessBindingValidationError(
                "only an exact binding may select a task"
            )
        if (
            self.status is NetworkProcessBindingStatus.UNRESOLVED_PROCESS
            and self.candidate_process_vertex_ids
        ):
            raise NetworkProcessBindingValidationError(
                "unresolved binding cannot retain candidates"
            )
        if (
            self.status is NetworkProcessBindingStatus.AMBIGUOUS_PROCESS
            and len(self.candidate_process_vertex_ids) < 2
        ):
            raise NetworkProcessBindingValidationError(
                "ambiguous binding requires multiple candidates"
            )
        object.__setattr__(self, "candidate_process_vertex_ids", tuple(sorted(
            self.candidate_process_vertex_ids
        )))
        object.__setattr__(self, "supporting_process_sequences", tuple(sorted(
            self.supporting_process_sequences
        )))


@dataclass(frozen=True)
class NetworkProcessBindingSet:
    run_id: str
    boot_id: str
    source_operation_stream_sha256: str
    source_process_projection_sha256: str
    source_process_stream_sha256: str
    bindings: tuple[NetworkProcessBinding, ...]
    schema_version: str = NETWORK_PROCESS_BINDING_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != NETWORK_PROCESS_BINDING_SCHEMA_V01:
            raise NetworkProcessBindingValidationError("binding schema is unsupported")
        _text(self.run_id, "run_id")
        try:
            parsed = uuid.UUID(self.boot_id)
        except (TypeError, ValueError) as exc:
            raise NetworkProcessBindingValidationError("boot ID is invalid") from exc
        if str(parsed) != self.boot_id:
            raise NetworkProcessBindingValidationError("boot ID is invalid")
        for field in (
            "source_operation_stream_sha256", "source_process_projection_sha256",
            "source_process_stream_sha256",
        ):
            value = getattr(self, field)
            if not isinstance(value, str) or _SHA256.fullmatch(value) is None:
                raise NetworkProcessBindingValidationError(f"{field} is invalid")
        if not isinstance(self.bindings, tuple) or not all(
            isinstance(item, NetworkProcessBinding) for item in self.bindings
        ):
            raise NetworkProcessBindingValidationError("bindings are invalid")
        record_ids = [item.operation_record_id for item in self.bindings]
        sequences = [item.operation_source_sequence for item in self.bindings]
        if len(record_ids) != len(set(record_ids)):
            raise NetworkProcessBindingValidationError("operation binding is duplicated")
        if sequences != list(range(1, len(sequences) + 1)):
            raise NetworkProcessBindingValidationError("binding accounting is incomplete")
        if any(item.boot_id != self.boot_id for item in self.bindings):
            raise NetworkProcessBindingValidationError("binding boot ID disagrees")
