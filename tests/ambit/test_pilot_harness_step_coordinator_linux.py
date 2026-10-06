from __future__ import annotations

from dataclasses import dataclass

import pytest

from src.ambit.pilot_harness_step_coordinator import PilotHarnessStepCoordinatorError
from src.ambit.pilot_harness_step_coordinator_linux import (
    DefaultPilotHarnessStepCoordinatorOperations,
)


@dataclass
class Process:
    returncode: int | None = None
    pid: int = 17_101

    def poll(self):
        return self.returncode


@dataclass
class Handle:
    process: Process
    pid: int = 17_101
    process_start_ticks: int = 987_999
    actual_affinity: tuple[int, ...] = (1,)


class Liveness:
    def __init__(self, *, ticks=987_999, affinity=(1,)):
        self.ticks = ticks
        self.affinity = affinity

    def process_start_ticks(self, pid):
        return self.ticks

    def process_affinity(self, pid):
        return self.affinity


def test_live_collector_requires_running_pid_start_time_and_affinity() -> None:
    handle = Handle(Process())
    DefaultPilotHarnessStepCoordinatorOperations(
        liveness=Liveness()
    ).ensure_collector_alive(handle)

    for changed_handle, changed_liveness in (
        (Handle(Process(0)), Liveness()),
        (handle, Liveness(ticks=988_000)),
        (handle, Liveness(affinity=(0, 1))),
    ):
        with pytest.raises(PilotHarnessStepCoordinatorError):
            DefaultPilotHarnessStepCoordinatorOperations(
                liveness=changed_liveness
            ).ensure_collector_alive(changed_handle)


def test_default_step_coordinator_adapter_is_public() -> None:
    import src.ambit as ambit

    assert "DefaultPilotHarnessStepCoordinatorOperations" in ambit.__all__
