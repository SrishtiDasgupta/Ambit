"""Controller-selected uniform process topology, independent of any workload."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath
import re


@dataclass(frozen=True)
class WorkflowScriptReference:
    """An exact editable /work script version selected for submission."""

    path: str
    sha256: str

    def __post_init__(self) -> None:
        if (not isinstance(self.path, str) or not self.path.startswith('/work/')
                or PurePosixPath(self.path).as_posix() != self.path
                or '..' in PurePosixPath(self.path).parts
                or any(ch in self.path for ch in ('\0', '\n', '\r'))
                or not isinstance(self.sha256, str)
                or re.fullmatch(r'[0-9a-f]{64}', self.sha256) is None):
            raise ValueError('script reference is invalid')

    def as_document(self) -> dict[str, str]:
        return {'path': self.path, 'sha256': self.sha256}

    @classmethod
    def from_document(cls, value: object) -> WorkflowScriptReference:
        if not isinstance(value, dict) or set(value) != {'path', 'sha256'}:
            raise ValueError('script reference field set is invalid')
        return cls(**value)


@dataclass(frozen=True)
class WorkflowLaunchRequest:
    """An execution request, not a task requirement or proof of actual allocation.

    The current executor supports uniform process placement. Other resource
    settings remain explicit frozen runtime conditions until their executor and
    evidence semantics are implemented.
    """

    nodes: int
    tasks: int
    script: WorkflowScriptReference | None = None

    def __post_init__(self) -> None:
        if (
            type(self.nodes) is not int
            or type(self.tasks) is not int
            or self.nodes < 1
            or self.tasks < self.nodes
            or self.tasks % self.nodes
        ):
            raise ValueError("launch topology must be positive and uniform")
        if self.script is not None and not isinstance(self.script, WorkflowScriptReference):
            raise ValueError('script reference is invalid')

    def as_document(self) -> dict[str, object]:
        """Return the complete request, without inferred or default values."""

        value: dict[str, object] = {"nodes": self.nodes, "tasks": self.tasks}
        if self.script is not None:
            value['script'] = self.script.as_document()
        return value

    @classmethod
    def from_document(cls, value: object) -> WorkflowLaunchRequest:
        """Reject missing, unknown, boolean, or unsupported topology fields."""

        if not isinstance(value, dict) or set(value) not in ({"nodes", "tasks"}, {"nodes", "tasks", "script"}):
            raise ValueError("launch topology field set is invalid")
        return cls(nodes=value["nodes"], tasks=value["tasks"],
                   script=WorkflowScriptReference.from_document(value['script']) if 'script' in value else None)


def launch_document(value: WorkflowLaunchRequest | None) -> dict[str, object] | None:
    return None if value is None else value.as_document()


def decode_launch(value: object) -> WorkflowLaunchRequest | None:
    return None if value is None else WorkflowLaunchRequest.from_document(value)
