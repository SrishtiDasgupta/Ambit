"""Independent support records for canonical authority-operation task bindings."""

from __future__ import annotations

import re
from dataclasses import dataclass


AUTHORITY_OPERATION_BINDING_SUPPORT_SCHEMA_V01 = (
    "ambit.authority-operation-binding-support-set/v0.1"
)
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_RECORD_ID = re.compile(r"^record-sha256:[0-9a-f]{64}$")


class AuthorityOperationBindingSupportError(ValueError):
    """Raised when task-binding support is incomplete or ambiguous."""


def _text(value: object, field: str) -> None:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise AuthorityOperationBindingSupportError(
            f"{field} must be canonical text"
        )


def _record_id(value: object, field: str) -> None:
    if not isinstance(value, str) or _RECORD_ID.fullmatch(value) is None:
        raise AuthorityOperationBindingSupportError(
            f"{field} must be a record identity"
        )


def _positive(value: object, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise AuthorityOperationBindingSupportError(f"{field} must be positive")


@dataclass(frozen=True)
class AuthorityOperationBindingSupport:
    """One independently derived task/process support record."""

    record_id: str
    operation_record_id: str
    operation_source_sequence: int
    task_vertex_id: str
    process_vertex_id: str
    source_task_id: str
    source_process_id: str
    reason: str

    def __post_init__(self) -> None:
        _record_id(self.record_id, "record_id")
        _record_id(self.operation_record_id, "operation_record_id")
        _positive(self.operation_source_sequence, "operation_source_sequence")
        for field in (
            "task_vertex_id",
            "process_vertex_id",
            "source_task_id",
            "source_process_id",
            "reason",
        ):
            _text(getattr(self, field), field)
        if self.record_id == self.operation_record_id:
            raise AuthorityOperationBindingSupportError(
                "support record must be independent of its operation"
            )


@dataclass(frozen=True)
class AuthorityOperationBindingSupportSet:
    """Complete support records derived from one exact projection and stream."""

    run_id: str
    source_operation_stream_sha256: str
    source_task_projection_sha256: str
    supports: tuple[AuthorityOperationBindingSupport, ...]
    schema_version: str = AUTHORITY_OPERATION_BINDING_SUPPORT_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != AUTHORITY_OPERATION_BINDING_SUPPORT_SCHEMA_V01:
            raise AuthorityOperationBindingSupportError(
                "unsupported binding-support schema"
            )
        _text(self.run_id, "run_id")
        for field in (
            "source_operation_stream_sha256",
            "source_task_projection_sha256",
        ):
            value = getattr(self, field)
            if not isinstance(value, str) or _SHA256.fullmatch(value) is None:
                raise AuthorityOperationBindingSupportError(
                    f"{field} must be a lowercase SHA-256 digest"
                )
        if not isinstance(self.supports, tuple) or any(
            not isinstance(item, AuthorityOperationBindingSupport)
            for item in self.supports
        ):
            raise AuthorityOperationBindingSupportError("supports are invalid")
        record_ids = tuple(item.record_id for item in self.supports)
        operation_ids = tuple(item.operation_record_id for item in self.supports)
        if len(record_ids) != len(set(record_ids)):
            raise AuthorityOperationBindingSupportError(
                "support record identities must be unique"
            )
        if len(operation_ids) != len(set(operation_ids)):
            raise AuthorityOperationBindingSupportError(
                "an operation can have at most one binding support record"
            )
