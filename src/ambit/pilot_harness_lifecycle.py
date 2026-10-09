"""One uninterrupted pilot lifecycle with continuous collector ownership."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from .pilot_harness_collector_activation import (
    PilotHarnessCollectorConfiguration,
    activate_pilot_harness_collector_and_release_job,
)
from .pilot_harness_collector_linux import DefaultPilotHarnessCollectorActivationOperations
from .pilot_filesystem_channel_plan import PilotFilesystemChannelPlan
from .pilot_harness_dual_collector_activation import (
    activate_pilot_harness_dual_collectors_and_release_job,
)
from .pilot_harness_filesystem_collector_linux import (
    DefaultPilotFilesystemCollectorOperations,
)
from .pilot_harness_collector_terminal_coordinator import coordinate_pilot_harness_collector_terminal
from .pilot_harness_collector_terminal_linux import DefaultPilotHarnessCollectorTerminalOperations
from .pilot_harness_deployment_plan import PilotHarnessDeploymentPlan
from .pilot_harness_finalization import complete_pilot_harness_run
from .pilot_apptainer_invocation_plan import PilotApptainerInvocationPlan
from .pilot_harness_invocation_coordinator import (
    PilotHarnessInvocationCoordinationDisposition,
    coordinate_pilot_harness_apptainer_invocation,
)
from .pilot_harness_invocation_coordinator_linux import (
    DefaultPilotHarnessInvocationCoordinatorOperations,
)
from .pilot_harness_invocation_transition import (
    record_pilot_harness_invocation_failure,
    record_pilot_harness_qualified_invocation,
)
from .pilot_harness_job_coordinator import run_pilot_harness_job_verification
from .pilot_harness_step_coordinator import coordinate_pilot_harness_step_and_release_workload
from .pilot_harness_step_coordinator_linux import DefaultPilotHarnessStepCoordinatorOperations
from .pilot_harness_workload_completion_coordinator import coordinate_pilot_harness_workload_completion
from .pilot_harness_workload_completion_linux import DefaultPilotHarnessWorkloadCompletionOperations
from .schemas.pilot_barrier import BarrierRecordType
from .schemas.pilot_harness import (
    PILOT_HARNESS_TRANSITION_SCHEMA_V02,
    PilotHarnessPhase,
)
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


class DefaultPilotHarnessLifecycleV02Operations(
    DefaultPilotHarnessLifecycleOperations
):
    """Default lifecycle operations with pre-execution invocation qualification."""

    def __init__(
        self,
        configuration: PilotHarnessCollectorConfiguration,
        filesystem_plan: PilotFilesystemChannelPlan,
    ) -> None:
        super().__init__(configuration)
        if not isinstance(filesystem_plan, PilotFilesystemChannelPlan):
            raise TypeError("filesystem_plan must be a PilotFilesystemChannelPlan")
        self._filesystem_plan = filesystem_plan
        self._filesystem = DefaultPilotFilesystemCollectorOperations()
        self._invocation = DefaultPilotHarnessInvocationCoordinatorOperations(
            collector_operations=self._collector
        )

    def activate_collector(self, plan, ready, transition, configuration):
        return activate_pilot_harness_dual_collectors_and_release_job(
            plan,
            ready,
            transition,
            configuration,
            self._filesystem_plan,
            process_operations=self._collector,
            filesystem_operations=self._filesystem,
        )

    def coordinate_job(self, plan):
        phase = run_pilot_harness_job_verification(
            plan,
            transition_schema_version=PILOT_HARNESS_TRANSITION_SCHEMA_V02,
        )
        journal = read_pilot_harness_journal(plan.evidence_root / "journal")
        transition = journal[-1]
        ready = None
        if phase is PilotHarnessPhase.JOB_VERIFIED:
            ready = read_pilot_barrier_record(
                plan.coordination_root,
                expected_type=BarrierRecordType.JOB_READY,
                expected_run_id=plan.run_id,
                expected_nonce=plan.nonce,
            )
        return _JobStageResult(phase, ready, transition)

    def coordinate_invocation(self, plan, invocation, step):
        return coordinate_pilot_harness_apptainer_invocation(
            plan, invocation, step, operations=self._invocation
        )

    def record_qualified_invocation(self, plan, step, invocation):
        return record_pilot_harness_qualified_invocation(
            plan, step, invocation
        )

    def record_invocation_failure(self, plan, step, invocation):
        return record_pilot_harness_invocation_failure(
            plan, step, invocation
        )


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


def run_pilot_harness_lifecycle_v02(
    plan,
    configuration,
    invocation,
    filesystem_plan,
    *,
    operations=None,
):
    """Run v0.2 and release the in-container worker only after qualification."""

    if not isinstance(plan, PilotHarnessDeploymentPlan):
        raise TypeError("plan must be a PilotHarnessDeploymentPlan")
    if not isinstance(configuration, PilotHarnessCollectorConfiguration):
        raise TypeError("configuration must be a PilotHarnessCollectorConfiguration")
    if not isinstance(invocation, PilotApptainerInvocationPlan):
        raise TypeError("invocation must be a PilotApptainerInvocationPlan")
    if not isinstance(filesystem_plan, PilotFilesystemChannelPlan):
        raise TypeError("filesystem_plan must be a PilotFilesystemChannelPlan")
    system = operations or DefaultPilotHarnessLifecycleV02Operations(
        configuration,
        filesystem_plan,
    )
    job = system.coordinate_job(plan)
    if job.phase is not PilotHarnessPhase.JOB_VERIFIED:
        return PilotHarnessLifecycleResult(job.phase, job)
    if job.job_ready is None or job.transition is None:
        raise PilotHarnessLifecycleError("verified job result lacks identity")
    session = system.activate_collector(
        plan, job.job_ready, job.transition, configuration
    )
    step = system.coordinate_step(plan, job.job_ready, session)
    if step.phase is not PilotHarnessPhase.WORKLOAD_RELEASED:
        return PilotHarnessLifecycleResult(step.phase, step)
    observed = system.coordinate_invocation(plan, invocation, step)
    if (
        observed.disposition
        is not PilotHarnessInvocationCoordinationDisposition.RELEASED
    ):
        failed = system.record_invocation_failure(plan, step, observed)
        return PilotHarnessLifecycleResult(failed.phase, failed)
    qualified = system.record_qualified_invocation(plan, step, observed)
    if qualified.phase is not PilotHarnessPhase.INVOCATION_QUALIFIED:
        raise PilotHarnessLifecycleError(
            "released invocation was not journaled as qualified"
        )
    workload = system.complete_workload(plan, qualified)
    if workload.phase is not PilotHarnessPhase.WORKLOAD_FINISHED:
        return PilotHarnessLifecycleResult(workload.phase, workload)
    terminal = system.seal_collector(plan, workload)
    if terminal.phase is not PilotHarnessPhase.COLLECTOR_SEALED:
        return PilotHarnessLifecycleResult(terminal.phase, terminal)
    final = system.finalize(plan, terminal)
    if final.phase is not PilotHarnessPhase.COMPLETED:
        raise PilotHarnessLifecycleError("v0.2 finalization did not complete")
    if (
        final.transition.schema_version
        != PILOT_HARNESS_TRANSITION_SCHEMA_V02
        or final.transition.invocation_evidence_sha256
        != qualified.invocation_evidence_sha256
    ):
        raise PilotHarnessLifecycleError(
            "completed run lost its invocation evidence binding"
        )
    return PilotHarnessLifecycleResult(final.phase, final)
