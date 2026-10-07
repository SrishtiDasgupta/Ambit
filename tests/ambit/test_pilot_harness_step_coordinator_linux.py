from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

import pytest

from src.ambit.pilot_apptainer_invocation import (
    LinuxNamespaceIdentity,
    LinuxNamespaceKind,
    StableLinuxProcessSnapshot,
)
from src.ambit.pilot_apptainer_invocation_linux import (
    RawLinuxNamespaceLink,
    StableLinuxProcessCapture,
)
from src.ambit.pilot_harness_step_coordinator import PilotHarnessStepCoordinatorError
from src.ambit.pilot_harness_step_coordinator_linux import (
    DefaultPilotHarnessStepCoordinatorOperations,
)
from src.ambit.schemas.pilot_barrier import (
    BarrierRecordType,
    BarrierSubjectIdentity,
    BarrierWriterIdentity,
    BarrierWriterRole,
    PilotBarrierRecord,
)


BOOT_ID = "22222222-2222-4222-8222-222222222222"
STEP_CGROUP = "/system.slice/slurmstepd.scope/job_14140/step_0/user/task_0"


def step_ready() -> PilotBarrierRecord:
    return PilotBarrierRecord(
        "pilot-step-capture-001",
        "a" * 64,
        BarrierRecordType.STEP_READY,
        datetime(2026, 10, 7, tzinfo=timezone.utc),
        BarrierWriterIdentity(
            BarrierWriterRole.STEP_GATE,
            "white-lion-node3",
            BOOT_ID,
            120,
            1200,
        ),
        BarrierSubjectIdentity(
            "white-lion",
            14140,
            "14140.0",
            "white-lion-node3",
            BOOT_ID,
            120,
            1200,
            STEP_CGROUP,
            22000,
        ),
    )


def gate_capture(*, cgroup_path: str = STEP_CGROUP) -> StableLinuxProcessCapture:
    namespaces = tuple(
        LinuxNamespaceIdentity(kind, 1000 + index)
        for index, kind in enumerate(LinuxNamespaceKind)
    )
    raw_namespaces = tuple(
        RawLinuxNamespaceLink(kind, f"{kind.value}:[{1000 + index}]".encode())
        for index, kind in enumerate(LinuxNamespaceKind)
    )
    stat = b"120 (ambit gate) S 110 " + b"0 " * 17 + b"1200 0 0 0 0 0\n"
    return StableLinuxProcessCapture(
        StableLinuxProcessSnapshot(
            BOOT_ID,
            120,
            1200,
            (39200065,) * 4,
            cgroup_path,
            22000,
            "b" * 64,
            namespaces,
            "c" * 64,
        ),
        stat,
        b"Name:\tambit gate\nUid:\t39200065\t39200065\t39200065\t39200065\n",
        f"0::{cgroup_path}\n".encode(),
        b"/opt/ambit/ambit-pilot-gate-v01",
        raw_namespaces,
        b"24 1 0:22 / / rw - ext4 /dev/vda1 rw\n",
        stat,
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


def test_invocation_gate_capture_uses_the_exact_verified_step_root(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expected = gate_capture()
    observed: dict[str, object] = {}

    def capture(*, pid, expected_step_cgroup_path, system):
        observed.update(
            pid=pid,
            expected_step_cgroup_path=expected_step_cgroup_path,
            system=system,
        )
        return expected

    sentinel_system = object()
    monkeypatch.setattr(
        "src.ambit.pilot_harness_step_coordinator_linux."
        "collect_stable_process_snapshot",
        capture,
    )

    result = DefaultPilotHarnessStepCoordinatorOperations(
        invocation_system=sentinel_system,  # type: ignore[arg-type]
    ).capture_invocation_gate(object(), step_ready())  # type: ignore[arg-type]

    assert result == expected
    assert observed == {
        "pid": 120,
        "expected_step_cgroup_path": (
            "/system.slice/slurmstepd.scope/job_14140/step_0"
        ),
        "system": sentinel_system,
    }


@pytest.mark.parametrize(
    "capture",
    [
        gate_capture(cgroup_path=(
            "/system.slice/slurmstepd.scope/job_14140/step_batch/user/task_0"
        )),
        StableLinuxProcessCapture(
            StableLinuxProcessSnapshot(
                BOOT_ID,
                121,
                1200,
                (39200065,) * 4,
                STEP_CGROUP,
                22000,
                "b" * 64,
                tuple(
                    LinuxNamespaceIdentity(kind, 1000 + index)
                    for index, kind in enumerate(LinuxNamespaceKind)
                ),
                "c" * 64,
            ),
            gate_capture().stat_before,
            gate_capture().status,
            gate_capture().cgroup,
            gate_capture().executable_target,
            gate_capture().namespace_links,
            gate_capture().mountinfo,
            gate_capture().stat_after,
        ),
    ],
)
def test_invocation_gate_capture_rejects_identity_or_cgroup_disagreement(
    monkeypatch: pytest.MonkeyPatch,
    capture: StableLinuxProcessCapture,
) -> None:
    monkeypatch.setattr(
        "src.ambit.pilot_harness_step_coordinator_linux."
        "collect_stable_process_snapshot",
        lambda **_arguments: capture,
    )

    with pytest.raises(PilotHarnessStepCoordinatorError, match="disagrees"):
        DefaultPilotHarnessStepCoordinatorOperations(
            invocation_system=object(),  # type: ignore[arg-type]
        ).capture_invocation_gate(object(), step_ready())  # type: ignore[arg-type]


def test_default_step_coordinator_adapter_is_public() -> None:
    import src.ambit as ambit

    assert "DefaultPilotHarnessStepCoordinatorOperations" in ambit.__all__
