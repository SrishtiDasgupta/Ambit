"""Bounded polling for one exact pilot coordination record."""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path

from .schemas.pilot_barrier import (
    PILOT_BARRIER_TIMEOUT_SECONDS_V01,
    BarrierRecordType,
    PilotBarrierRecord,
)
from .storage.pilot_barrier_store import (
    PILOT_BARRIER_FILENAMES_V01,
    read_pilot_barrier_record,
)


PILOT_BARRIER_POLL_INTERVAL_SECONDS_V01 = 0.1


class PilotBarrierTimeoutError(TimeoutError):
    """Raised when a final coordination record is not visible by its deadline."""

    def __init__(
        self,
        *,
        record_type: BarrierRecordType,
        timeout_seconds: int,
        elapsed_seconds: float,
    ) -> None:
        self.record_type = record_type
        self.timeout_seconds = timeout_seconds
        self.elapsed_seconds = elapsed_seconds
        super().__init__(
            f"timed out waiting for {record_type.value} after "
            f"{elapsed_seconds:.6f} seconds"
        )


def _visible(path: Path) -> bool:
    try:
        path.lstat()
    except FileNotFoundError:
        return False
    return True


def wait_for_pilot_barrier_record(
    coordination_root: Path,
    *,
    expected_type: BarrierRecordType,
    expected_run_id: str,
    expected_nonce: str,
    monotonic: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> PilotBarrierRecord:
    if not isinstance(expected_type, BarrierRecordType):
        raise TypeError("expected_type must be a BarrierRecordType")
    if not callable(monotonic) or not callable(sleep):
        raise TypeError("monotonic and sleep must be callable")

    root = Path(coordination_root)
    final = root / PILOT_BARRIER_FILENAMES_V01[expected_type]
    started = monotonic()
    deadline = started + PILOT_BARRIER_TIMEOUT_SECONDS_V01

    if _visible(final):
        return read_pilot_barrier_record(
            root,
            expected_type=expected_type,
            expected_run_id=expected_run_id,
            expected_nonce=expected_nonce,
        )

    while True:
        observed = monotonic()
        if observed >= deadline:
            raise PilotBarrierTimeoutError(
                record_type=expected_type,
                timeout_seconds=PILOT_BARRIER_TIMEOUT_SECONDS_V01,
                elapsed_seconds=max(0.0, observed - started),
            )
        if _visible(final):
            return read_pilot_barrier_record(
                root,
                expected_type=expected_type,
                expected_run_id=expected_run_id,
                expected_nonce=expected_nonce,
            )
        sleep(
            min(
                PILOT_BARRIER_POLL_INTERVAL_SECONDS_V01,
                deadline - observed,
            )
        )
