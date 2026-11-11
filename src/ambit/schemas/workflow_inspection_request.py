"""Workload-neutral bounded inspection in the current run's declared directories."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class WorkflowInspectionRequest:
    scope: str
    path: str
    operation: str
    offset: int
    limit: int

    def __post_init__(self) -> None:
        if self.scope not in ("workspace", "scratch"):
            raise ValueError("inspection scope is invalid")
        if (
            not isinstance(self.path, str)
            or not self.path
            or len(self.path.encode("utf-8")) > 4096
            or "\x00" in self.path
            or (self.path != "." and any(part in ("", ".", "..") for part in self.path.split("/")))
        ):
            raise ValueError("inspection path must be canonical and relative")
        if self.operation not in ("read", "list"):
            raise ValueError("inspection operation is invalid")
        if type(self.offset) is not int or not 0 <= self.offset <= 2**63 - 65536:
            raise ValueError("inspection offset is invalid")
        if self.operation == "list" and self.offset != 0:
            raise ValueError("directory inspection does not accept an offset")
        maximum = 65536 if self.operation == "read" else 256
        if type(self.limit) is not int or not 1 <= self.limit <= maximum:
            raise ValueError("inspection limit is invalid")

    def as_document(self) -> dict[str, object]:
        return {"scope": self.scope, "path": self.path, "operation": self.operation,
                "offset": self.offset, "limit": self.limit}

    @classmethod
    def from_document(cls, value: object) -> WorkflowInspectionRequest:
        if not isinstance(value, dict) or set(value) != {"scope", "path", "operation", "offset", "limit"}:
            raise ValueError("inspection request field set is invalid")
        return cls(**value)


def inspection_document(value: WorkflowInspectionRequest | None) -> dict[str, object] | None:
    return None if value is None else value.as_document()


def decode_inspection(value: object) -> WorkflowInspectionRequest | None:
    return None if value is None else WorkflowInspectionRequest.from_document(value)
