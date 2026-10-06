from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.ambit.pilot_harness_collector_activation import PilotHarnessCollectorConfiguration
from src.ambit.pilot_harness_deployment_plan import (
    PilotHarnessArtifactBinding,
    PilotHarnessArtifactRole,
    PilotHarnessDeploymentPlan,
)
from src.ambit.pilot_harness_lifecycle import run_pilot_harness_lifecycle
from src.ambit.schemas.pilot_harness import PilotHarnessPhase


def configuration() -> PilotHarnessCollectorConfiguration:
    return PilotHarnessCollectorConfiguration(
        collector_cpu=1,
        ring_capacity_bytes=262_144,
        drain_interval_microseconds=100_000,
        readiness_timeout_seconds=30,
        stop_timeout_seconds=30,
        process_stream_path=Path("/var/lib/ambit/evidence/collector-runtime/process.jsonl"),
        collector_stderr_path=Path("/var/lib/ambit/evidence/collector-runtime/collector.stderr"),
    )


def plan() -> PilotHarnessDeploymentPlan:
    return PilotHarnessDeploymentPlan(
        run_id="pilot-lifecycle-001", nonce="a" * 64, cluster_name="white-lion",
        expected_submitter_uid=39_200_065,
        batch_plan_path=Path("/var/lib/ambit/run/batch.json"),
        batch_plan_sha256="b" * 64,
        coordination_root=Path("/var/lib/ambit/run/coordination"),
        evidence_root=Path("/var/lib/ambit/evidence"),
        eligible_nodes=("white-lion-node3",),
        artifacts=tuple(
            PilotHarnessArtifactBinding(
                role, Path("/opt/ambit") / role.value, "c" * 64,
                0o400 if role is PilotHarnessArtifactRole.BPF_OBJECT else 0o500,
            )
            for role in PilotHarnessArtifactRole
        ),
        poll_interval_milliseconds=100, job_ready_timeout_seconds=120,
        workflow_timeout_seconds=600,
    )


@dataclass
class Operations:
    terminal_phase: PilotHarnessPhase = PilotHarnessPhase.COMPLETED

    def __post_init__(self) -> None:
        self.calls: list[str] = []

    def coordinate_job(self, plan):
        self.calls.append("job")
        return SimpleNamespace(
            phase=PilotHarnessPhase.JOB_VERIFIED,
            job_ready="ready",
            transition="job-verified",
        )

    def activate_collector(self, plan, ready, transition, config):
        self.calls.append("activate")
        assert (ready, transition, config) == ("ready", "job-verified", configuration())
        return "session"

    def coordinate_step(self, plan, ready, session):
        self.calls.append("step")
        return SimpleNamespace(phase=PilotHarnessPhase.WORKLOAD_RELEASED)

    def complete_workload(self, plan, coordinated):
        self.calls.append("workload")
        return SimpleNamespace(phase=PilotHarnessPhase.WORKLOAD_FINISHED)

    def seal_collector(self, plan, completed):
        self.calls.append("terminal")
        return SimpleNamespace(phase=PilotHarnessPhase.COLLECTOR_SEALED)

    def finalize(self, plan, terminal):
        self.calls.append("finalize")
        return SimpleNamespace(phase=self.terminal_phase)


def test_allocated_run_executes_one_uninterrupted_ordered_lifecycle() -> None:
    operations = Operations()
    result = run_pilot_harness_lifecycle(
        plan(), configuration(), operations=operations
    )

    assert result.phase is PilotHarnessPhase.COMPLETED
    assert operations.calls == [
        "job", "activate", "step", "workload", "terminal", "finalize"
    ]


@pytest.mark.parametrize(
    ("stopping_phase", "calls"),
    (
        (PilotHarnessPhase.NOT_ALLOCATED, ["job"]),
        (PilotHarnessPhase.FAILED, ["job"]),
        (PilotHarnessPhase.TIMED_OUT, ["job"]),
    ),
)
def test_job_terminal_states_never_start_a_collector(stopping_phase, calls) -> None:
    operations = Operations()
    operations.coordinate_job = lambda plan: (
        operations.calls.append("job")
        or SimpleNamespace(phase=stopping_phase, job_ready=None, transition=None)
    )

    result = run_pilot_harness_lifecycle(plan(), configuration(), operations=operations)

    assert result.phase is stopping_phase
    assert operations.calls == calls


@pytest.mark.parametrize(
    ("method", "phase", "expected"),
    (
        ("coordinate_step", PilotHarnessPhase.FAILED, ["job", "activate", "step"]),
        ("complete_workload", PilotHarnessPhase.TIMED_OUT, ["job", "activate", "step", "workload"]),
        ("seal_collector", PilotHarnessPhase.FAILED, ["job", "activate", "step", "workload", "terminal"]),
    ),
)
def test_terminal_stage_result_short_circuits_later_stages(method, phase, expected) -> None:
    operations = Operations()
    original = getattr(operations, method)

    def stop(*args):
        original(*args)
        return SimpleNamespace(phase=phase)

    setattr(operations, method, stop)
    result = run_pilot_harness_lifecycle(plan(), configuration(), operations=operations)

    assert result.phase is phase
    assert operations.calls == expected
