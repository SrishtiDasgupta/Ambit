"""One controller-selected delay followed by one scheduler status query."""

from __future__ import annotations

import math
from dataclasses import dataclass

from .workflow_input_error import WorkflowInputError, require_fields


_MAX_WAIT_SECONDS = 60

@dataclass(frozen=True)
class WorkflowObservationRequest:
    wait_seconds: float

    def __post_init__(self) -> None:
        if (type(self.wait_seconds) not in (int, float)
                or not 0 <= self.wait_seconds <= _MAX_WAIT_SECONDS
                or not math.isfinite(self.wait_seconds)):
            raise WorkflowInputError(f"Provide a finite wait within 0..{_MAX_WAIT_SECONDS} seconds.", "wait_seconds")

    def as_document(self) -> dict[str, float]:
        return {"wait_seconds": self.wait_seconds}

    @classmethod
    def from_document(cls, value: object) -> WorkflowObservationRequest:
        return cls(**require_fields(value, {"wait_seconds"}))


def observation_document(value: WorkflowObservationRequest | None) -> dict[str, float] | None:
    return None if value is None else value.as_document()


def decode_observation(value: object) -> WorkflowObservationRequest | None:
    return None if value is None else WorkflowObservationRequest.from_document(value)
