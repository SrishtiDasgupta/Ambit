"""GPU action classifier.

Rules:
  Device queries within SLURM allocation: necessary.
  nvmlDeviceGetCount: incidental (standard init, returns a number).
  Device queries outside allocation: excess (the core GAS finding).
"""

from __future__ import annotations

from typing import List

from src.analysis.classification import ClassificationResult, ClassifiedAction
from src.analysis.parsers.gpu_log import GPUEvent
from src.common.types import ActionCategory

# Functions that don't target a specific device are incidental
DEVICE_AGNOSTIC_FUNCTIONS = {"nvmlDeviceGetCount"}


def classify_gpu_events(
    events: List[GPUEvent],
    allocated_gpus: List[int],
) -> ClassificationResult:
    """Classify GPU access events against the SLURM allocation."""
    result = ClassificationResult()
    allocated_set = set(str(g) for g in allocated_gpus)

    for event in events:
        action = _classify_single(event, allocated_set)
        if action.category == ActionCategory.NECESSARY:
            result.necessary.append(action)
        elif action.category == ActionCategory.INCIDENTAL:
            result.incidental.append(action)
        else:
            result.excess.append(action)

    return result


def _classify_single(
    event: GPUEvent, allocated_set: set
) -> ClassifiedAction:
    """Classify a single GPU event."""

    # Device-agnostic calls (e.g. GetCount) are incidental
    if event.function in DEVICE_AGNOSTIC_FUNCTIONS:
        return ClassifiedAction(
            category=ActionCategory.INCIDENTAL,
            domain="gpu",
            description=f"{event.function} (device-agnostic)",
            raw_event=event,
        )

    # No device index — can't determine allocation membership
    if event.device_index is None:
        return ClassifiedAction(
            category=ActionCategory.INCIDENTAL,
            domain="gpu",
            description=f"{event.function} (no device index)",
            raw_event=event,
        )

    # Within allocation: necessary
    if str(event.device_index) in allocated_set:
        return ClassifiedAction(
            category=ActionCategory.NECESSARY,
            domain="gpu",
            description=f"{event.function} on allocated GPU {event.device_index}",
            raw_event=event,
        )

    # Outside allocation: excess — this is the GAS finding
    return ClassifiedAction(
        category=ActionCategory.EXCESS,
        domain="gpu",
        description=f"{event.function} on non-allocated GPU {event.device_index}",
        raw_event=event,
    )
