"""Evidence-bound task and clock attribution for canonical authority operations."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass


AUTHORITY_OPERATION_BINDING_SCHEMA_V01 = (
    "ambit.authority-operation-binding-set/v0.1"
)
_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_RECORD_ID = re.compile(r"^record-sha256:[0-9a-f]{64}$")


class AuthorityOperationBindingError(ValueError):
    """Raised when canonical-operation attribution is incomplete or ambiguous."""


class AuthorityOperationBindingStatus(str, enum.Enum):
    CONFIRMED_TASK = "confirmed-task"
    UNRESOLVED_TASK = "unresolved-task"


def _text(value: object, field: str) -> None:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise AuthorityOperationBindingError(f"{field} must be canonical text")


def _record_id(value: object, field: str) -> None:
    if not isinstance(value, str) or _RECORD_ID.fullmatch(value) is None:
        raise AuthorityOperationBindingError(f"{field} must be a record identity")


def _nonnegative(value: object, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise AuthorityOperationBindingError(f"{field} must be non-negative")


@dataclass(frozen=True)
class AuthorityOperationBinding:
    operation_record_id: str
    operation_source_sequence: int
    operation_monotonic_time_ns: int
    source_host: str
    clock_domain_id: str
    status: AuthorityOperationBindingStatus
    task_vertex_id: str | None
    supporting_record_ids: tuple[str, ...]
    reason: str

    def __post_init__(self) -> None:
        _record_id(self.operation_record_id, "operation_record_id")
        _nonnegative(self.operation_source_sequence, "operation_source_sequence")
        _nonnegative(
            self.operation_monotonic_time_ns, "operation_monotonic_time_ns"
        )
        _text(self.source_host, "source_host")
        _text(self.clock_domain_id, "clock_domain_id")
        if not isinstance(self.status, AuthorityOperationBindingStatus):
            raise AuthorityOperationBindingError("status is invalid")
        if self.task_vertex_id is not None:
            _text(self.task_vertex_id, "task_vertex_id")
        if (
            not isinstance(self.supporting_record_ids, tuple)
            or self.supporting_record_ids
            != tuple(sorted(set(self.supporting_record_ids)))
        ):
            raise AuthorityOperationBindingError(
                "supporting_record_ids must be unique and ordered"
            )
        for record_id in self.supporting_record_ids:
            _record_id(record_id, "supporting_record_id")
        if self.operation_record_id in self.supporting_record_ids:
            raise AuthorityOperationBindingError(
                "operation cannot independently support its own task binding"
            )
        _text(self.reason, "reason")
        if self.status is AuthorityOperationBindingStatus.CONFIRMED_TASK:
            if self.task_vertex_id is None or not self.supporting_record_ids:
                raise AuthorityOperationBindingError(
                    "confirmed task binding requires identity and independent support"
                )
        elif self.task_vertex_id is not None or self.supporting_record_ids:
            raise AuthorityOperationBindingError(
                "unresolved task binding forbids task identity and support"
            )


@dataclass(frozen=True)
class AuthorityOperationBindingSet:
    run_id: str
    source_operation_stream_sha256: str
    source_task_projection_sha256: str
    bindings: tuple[AuthorityOperationBinding, ...]
    schema_version: str = AUTHORITY_OPERATION_BINDING_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != AUTHORITY_OPERATION_BINDING_SCHEMA_V01:
            raise AuthorityOperationBindingError("unsupported binding schema")
        _text(self.run_id, "run_id")
        for field in (
            "source_operation_stream_sha256",
            "source_task_projection_sha256",
        ):
            value = getattr(self, field)
            if not isinstance(value, str) or _DIGEST.fullmatch(value) is None:
                raise AuthorityOperationBindingError(
                    f"{field} must be a lowercase SHA-256 digest"
                )
        if not isinstance(self.bindings, tuple) or any(
            not isinstance(item, AuthorityOperationBinding) for item in self.bindings
        ):
            raise AuthorityOperationBindingError("bindings are invalid")
        operation_ids = tuple(item.operation_record_id for item in self.bindings)
        if len(operation_ids) != len(set(operation_ids)):
            raise AuthorityOperationBindingError(
                "binding operation identities must be unique"
            )
