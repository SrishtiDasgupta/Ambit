"""One uninterrupted pilot lifecycle with continuous collector ownership."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from .pilot_harness_collector_activation import (
    PilotHarnessCollectorConfiguration,
    activate_pilot_harness_collector_and_release_job,
)
from .pilot_harness_collector_linux import DefaultPilotHarnessCollectorActivationOperations
from .pilot_harness_collector_terminal_coordinator import coordinate_pilot_harness_collector_terminal
from .pilot_harness_collector_terminal_linux import DefaultPilotHarnessCollectorTerminalOperations
from .pilot_harness_deployment_plan import PilotHarnessDeploymentPlan
from .pilot_harness_finalization import complete_pilot_harness_run
from .pilot_harness_job_coordinator import run_pilot_harness_job_verification
from .pilot_harness_step_coordinator import coordinate_pilot_harness_step_and_release_workload
from .pilot_harness_step_coordinator_linux import DefaultPilotHarnessStepCoordinatorOperations
from .pilot_harness_workload_completion_coordinator import coordinate_pilot_harness_workload_completion
from .pilot_harness_workload_completion_linux import DefaultPilotHarnessWorkloadCompletionOperations
from .schemas.pilot_barrier import BarrierRecordType
from .schemas.pilot_harness import PilotHarnessPhase
from .storage.pilot_barrier_store import read_pilot_barrier_record
from .storage.pilot_harness_journal_store import read_pilot_harness_journal


class PilotHarnessLifecycleError(RuntimeError):
    """Raised when the composed lifecycle loses its exact stage binding."""


@dataclass(frozen=True)
class PilotHarnessLifecycleResult:
    phase: PilotHarnessPhase
    stage_result: object


class PilotHarnessLifecycleOperations(Protocol):
    def coordinate_job(self, plan): ...
    def activate_collector(self, plan, ready, transition, configuration): ...
    def coordinate_step(self, plan, ready, session): ...
    def complete_workload(self, plan, coordinated): ...
    def seal_collector(self, plan, completed): ...
    def finalize(self, plan, terminal): ...


@dataclass(frozen=True)
class _JobStageResult:
    phase: PilotHarnessPhase
    job_ready: object | None
    transition: object


class DefaultPilotHarnessLifecycleOperations:
    def __init__(self, configuration: PilotHarnessCollectorConfiguration) -> None:
        self._configuration = configuration
        self._collector = DefaultPilotHarnessCollectorActivationOperations()
        self._step = DefaultPilotHarnessStepCoordinatorOperations(
            collector_operations=self._collector
        )
        self._completion = DefaultPilotHarnessWorkloadCompletionOperations(
            collector_operations=self._collector
        )
        self._terminal = DefaultPilotHarnessCollectorTerminalOperations(
            configuration, collector_operations=self._collector
        )

    def coordinate_job(self, plan):
        phase = run_pilot_harness_job_verification(plan)
        journal = read_pilot_harness_journal(plan.evidence_root / "journal")
        transition = journal[-1]
        ready = None
        if phase is PilotHarnessPhase.JOB_VERIFIED:
            ready = read_pilot_barrier_record(
                plan.coordination_root, expected_type=BarrierRecordType.JOB_READY,
                expected_run_id=plan.run_id, expected_nonce=plan.nonce,
            )
        return _JobStageResult(phase, ready, transition)

    def activate_collector(self, plan, ready, transition, configuration):
        return activate_pilot_harness_collector_and_release_job(
            plan, ready, transition, configuration, operations=self._collector
        )

    def coordinate_step(self, plan, ready, session):
        return coordinate_pilot_harness_step_and_release_workload(
            plan, ready, session, operations=self._step
        )

    def complete_workload(self, plan, coordinated):
        return coordinate_pilot_harness_workload_completion(
            plan, coordinated, operations=self._completion
        )

    def seal_collector(self, plan, completed):
        return coordinate_pilot_harness_collector_terminal(
            plan, completed, operations=self._terminal
        )

    def finalize(self, plan, terminal):
        return complete_pilot_harness_run(plan, terminal)


def run_pilot_harness_lifecycle(plan, configuration, *, operations=None):
    """Run every allocated-node stage in order without surrendering the collector."""
    if not isinstance(plan, PilotHarnessDeploymentPlan):
        raise TypeError("plan must be a PilotHarnessDeploymentPlan")
    if not isinstance(configuration, PilotHarnessCollectorConfiguration):
        raise TypeError("configuration must be a PilotHarnessCollectorConfiguration")
    system = operations or DefaultPilotHarnessLifecycleOperations(configuration)
    job = system.coordinate_job(plan)
    if job.phase is not PilotHarnessPhase.JOB_VERIFIED:
        return PilotHarnessLifecycleResult(job.phase, job)
    if job.job_ready is None or job.transition is None:
        raise PilotHarnessLifecycleError("verified job result lacks identity")
    session = system.activate_collector(plan, job.job_ready, job.transition, configuration)
    step = system.coordinate_step(plan, job.job_ready, session)
    if step.phase is not PilotHarnessPhase.WORKLOAD_RELEASED:
        return PilotHarnessLifecycleResult(step.phase, step)
    workload = system.complete_workload(plan, step)
    if workload.phase is not PilotHarnessPhase.WORKLOAD_FINISHED:
        return PilotHarnessLifecycleResult(workload.phase, workload)
    terminal = system.seal_collector(plan, workload)
    if terminal.phase is not PilotHarnessPhase.COLLECTOR_SEALED:
        return PilotHarnessLifecycleResult(terminal.phase, terminal)
    final = system.finalize(plan, terminal)
    if final.phase is not PilotHarnessPhase.COMPLETED:
        raise PilotHarnessLifecycleError("finalization did not complete")
    return PilotHarnessLifecycleResult(final.phase, final)
