"""Controller-selected uniform process topology, independent of any workload."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class WorkflowLaunchRequest:
    """An execution request, not a task requirement or proof of actual allocation.

    The current executor supports uniform process placement. Other resource
    settings remain explicit frozen runtime conditions until their executor and
    evidence semantics are implemented.
    """

    nodes: int
    tasks: int

    def __post_init__(self) -> None:
        if (
            type(self.nodes) is not int
            or type(self.tasks) is not int
            or self.nodes < 1
            or self.tasks < self.nodes
            or self.tasks % self.nodes
        ):
            raise ValueError("launch topology must be positive and uniform")

    def as_document(self) -> dict[str, int]:
        """Return the complete request, without inferred or default values."""

        return {"nodes": self.nodes, "tasks": self.tasks}

    @classmethod
    def from_document(cls, value: object) -> WorkflowLaunchRequest:
        """Reject missing, unknown, boolean, or unsupported topology fields."""

        if not isinstance(value, dict) or set(value) != {"nodes", "tasks"}:
            raise ValueError("launch topology field set is invalid")
        return cls(nodes=value["nodes"], tasks=value["tasks"])


def launch_document(value: WorkflowLaunchRequest | None) -> dict[str, int] | None:
    return None if value is None else value.as_document()


def decode_launch(value: object) -> WorkflowLaunchRequest | None:
    return None if value is None else WorkflowLaunchRequest.from_document(value)
