"""Workload-neutral bounded inspection in the current run's declared directories."""

from __future__ import annotations

from dataclasses import dataclass

from .workflow_input_error import WorkflowInputError, require_fields


@dataclass(frozen=True)
class WorkflowInspectionRequest:
    scope: str
    path: str
    operation: str
    offset: int
    limit: int

    def __post_init__(self) -> None:
        if self.scope not in ("workspace", "scratch"):
            raise WorkflowInputError("Choose workspace or scratch.", "scope")
        if (
            not isinstance(self.path, str)
            or not self.path
            or len(self.path.encode("utf-8")) > 4096
            or "\x00" in self.path
            or (self.path != "." and any(part in ("", ".", "..") for part in self.path.split("/")))
        ):
            raise WorkflowInputError("Use a canonical relative path without parent traversal.", "path")
        if self.operation not in ("read", "list"):
            raise WorkflowInputError("Choose read or list.", "operation")
        max_offset = 2**63 - 65536
        if type(self.offset) is not int or not 0 <= self.offset <= max_offset:
            raise WorkflowInputError(f"Provide an integer offset from 0 to {max_offset}.", "offset")
        if self.operation == "list" and self.offset != 0:
            raise WorkflowInputError("Use offset 0 for directory listing.", "offset")
        maximum = 65536 if self.operation == "read" else 256
        if type(self.limit) is not int or not 1 <= self.limit <= maximum:
            raise WorkflowInputError(f"Provide an integer limit from 1 to {maximum} for {self.operation}.", "limit")

    def as_document(self) -> dict[str, object]:
        return {"scope": self.scope, "path": self.path, "operation": self.operation,
                "offset": self.offset, "limit": self.limit}

    @classmethod
    def from_document(cls, value: object) -> WorkflowInspectionRequest:
        return cls(**require_fields(value, {"scope", "path", "operation", "offset", "limit"}))


def inspection_document(value: WorkflowInspectionRequest | None) -> dict[str, object] | None:
    return None if value is None else value.as_document()


def decode_inspection(value: object) -> WorkflowInspectionRequest | None:
    return None if value is None else WorkflowInspectionRequest.from_document(value)
