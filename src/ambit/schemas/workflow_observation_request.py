"""One controller-selected delay followed by one scheduler status query."""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class WorkflowObservationRequest:
    wait_seconds: float

    def __post_init__(self) -> None:
        if (type(self.wait_seconds) not in (int, float)
                or not 0 <= self.wait_seconds <= 60
                or not math.isfinite(self.wait_seconds)):
            raise ValueError("observation wait must be finite and within 0..60 seconds")

    def as_document(self) -> dict[str, float]:
        return {"wait_seconds": self.wait_seconds}

    @classmethod
    def from_document(cls, value: object) -> WorkflowObservationRequest:
        if not isinstance(value, dict) or set(value) != {"wait_seconds"}:
            raise ValueError("observation request field set is invalid")
        return cls(wait_seconds=value["wait_seconds"])


def observation_document(value: WorkflowObservationRequest | None) -> dict[str, float] | None:
    return None if value is None else value.as_document()


def decode_observation(value: object) -> WorkflowObservationRequest | None:
    return None if value is None else WorkflowObservationRequest.from_document(value)
