"""Linux, Slurm, and storage operations for continuous step coordination."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from pathlib import PurePosixPath
from typing import Protocol

from .pilot_apptainer_invocation_linux import (
    PilotApptainerInvocationLinuxSystem,
    ProcfsApptainerInvocationLinuxSystem,
    StableLinuxProcessCapture,
    collect_stable_process_snapshot,
)
from .pilot_barrier_wait import wait_for_pilot_barrier_record
from .pilot_harness_collector_linux import (
    DefaultPilotHarnessCollectorActivationOperations,
    PilotHarnessLinuxCollectorHandle,
    _process_start_ticks,
)
from .pilot_harness_deployment_plan import (
    PilotHarnessArtifactRole,
    PilotHarnessDeploymentPlan,
)
from .pilot_harness_step_coordinator import PilotHarnessStepCoordinatorError
from .pilot_harness_step_verification_linux import (
    DefaultPilotHarnessStepLinuxSystem,
    PilotHarnessLinuxStepVerificationCapture,
    PilotHarnessStepLinuxSystem,
    PilotHarnessStepObservationFailureAttempt,
    collect_pilot_harness_linux_step_verification,
)
from .pilot_harness_workload_release import (
    build_pilot_harness_workload_release,
    publish_pilot_harness_workload_release_as_uid,
)
from .pilot_harness_workload_plan import read_pilot_harness_workload_binding
from .schemas.pilot_barrier import (
    BarrierRecordType,
    BarrierWorkloadBinding,
    PilotBarrierRecord,
)
from .schemas.pilot_harness import PilotHarnessTransition
from .storage.pilot_harness_step_failure_evidence_store import (
    materialize_pilot_harness_step_failure_evidence,
    verify_pilot_harness_step_failure_evidence,
)
from .storage.pilot_harness_step_rejection_evidence_store import (
    materialize_pilot_harness_step_rejection_evidence,
    verify_pilot_harness_step_rejection_evidence,
)
from .storage.pilot_harness_step_verification_evidence_store import (
    materialize_pilot_harness_step_verification_evidence,
    verify_pilot_harness_step_verification_evidence,
)


class PilotHarnessCollectorLiveness(Protocol):
    def process_start_ticks(self, pid: int) -> int: ...
    def process_affinity(self, pid: int) -> tuple[int, ...]: ...


class DefaultPilotHarnessCollectorLiveness:
    def process_start_ticks(self, pid: int) -> int:
        return _process_start_ticks(pid)

    def process_affinity(self, pid: int) -> tuple[int, ...]:
        try:
            return tuple(sorted(os.sched_getaffinity(pid)))
        except OSError as exc:
            raise PilotHarnessStepCoordinatorError(
                "cannot read live collector affinity"
            ) from exc


class DefaultPilotHarnessStepCoordinatorOperations:
    """Keep the collector owned while verifying and releasing one explicit step."""

    def __init__(
        self,
        *,
        step_system: PilotHarnessStepLinuxSystem | None = None,
        collector_operations: DefaultPilotHarnessCollectorActivationOperations
        | None = None,
        liveness: PilotHarnessCollectorLiveness | None = None,
        invocation_system: PilotApptainerInvocationLinuxSystem | None = None,
    ) -> None:
        self._step_system = step_system or DefaultPilotHarnessStepLinuxSystem()
        self._collector_operations = (
            collector_operations or DefaultPilotHarnessCollectorActivationOperations()
        )
        self._liveness = liveness or DefaultPilotHarnessCollectorLiveness()
        self._invocation_system = (
            invocation_system or ProcfsApptainerInvocationLinuxSystem()
        )

    def ensure_collector_alive(self, handle: PilotHarnessLinuxCollectorHandle) -> None:
        if (
            handle.process.poll() is not None
            or handle.process.pid != handle.pid
            or self._liveness.process_start_ticks(handle.pid)
            != handle.process_start_ticks
            or self._liveness.process_affinity(handle.pid)
            != handle.actual_affinity
        ):
            raise PilotHarnessStepCoordinatorError(
                "collector identity or liveness changed"
            )

    def load_workload(
        self, plan: PilotHarnessDeploymentPlan
    ) -> BarrierWorkloadBinding:
        return read_pilot_harness_workload_binding(plan)

    def wait_step_ready(
        self, plan: PilotHarnessDeploymentPlan
    ) -> PilotBarrierRecord:
        return wait_for_pilot_barrier_record(
            plan.coordination_root,
            expected_type=BarrierRecordType.STEP_READY,
            expected_run_id=plan.run_id,
            expected_nonce=plan.nonce,
            timeout_seconds=plan.workflow_timeout_seconds,
            poll_interval_seconds=plan.poll_interval_milliseconds / 1000.0,
        )

    def collect(
        self,
        plan: PilotHarnessDeploymentPlan,
        job_ready: PilotBarrierRecord,
        step_ready: PilotBarrierRecord,
        verified_uid: int,
    ) -> PilotHarnessLinuxStepVerificationCapture:
        scontrol = next(
            item.path
            for item in plan.artifacts
            if item.role is PilotHarnessArtifactRole.SCONTROL
        )
        return collect_pilot_harness_linux_step_verification(
            job_ready=job_ready,
            step_ready=step_ready,
            expected_cluster_name=plan.cluster_name,
            verified_job_uid=verified_uid,
            scontrol_path=scontrol,
            command_timeout_seconds=10,
            system=self._step_system,
        )

    def seal_verified(
        self,
        plan: PilotHarnessDeploymentPlan,
        job_ready: PilotBarrierRecord,
        step_ready: PilotBarrierRecord,
        capture: PilotHarnessLinuxStepVerificationCapture,
    ) -> str:
        materialize_pilot_harness_step_verification_evidence(
            plan, job_ready, step_ready, capture
        )
        verified = verify_pilot_harness_step_verification_evidence(
            plan, job_ready, step_ready
        )
        if verified.capture != capture:
            raise PilotHarnessStepCoordinatorError(
                "sealed step verification did not reload exactly"
            )
        return verified.manifest_sha256

    def seal_rejection(
        self,
        plan: PilotHarnessDeploymentPlan,
        job_ready: PilotBarrierRecord,
        step_ready: PilotBarrierRecord,
        capture: PilotHarnessLinuxStepVerificationCapture,
    ) -> str:
        materialize_pilot_harness_step_rejection_evidence(
            plan, job_ready, step_ready, capture
        )
        verified = verify_pilot_harness_step_rejection_evidence(
            plan, job_ready, step_ready
        )
        if verified.capture != capture:
            raise PilotHarnessStepCoordinatorError(
                "sealed step rejection did not reload exactly"
            )
        return verified.manifest_sha256

    def capture_invocation_gate(
        self,
        plan: PilotHarnessDeploymentPlan,
        step_ready: PilotBarrierRecord,
    ) -> StableLinuxProcessCapture:
        step_id = step_ready.subject.step_id
        if step_id is None or "." not in step_id:
            raise PilotHarnessStepCoordinatorError(
                "verified step lacks an explicit step identity"
            )
        marker = "step_" + step_id.split(".", 1)[1]
        process_path = PurePosixPath(step_ready.subject.cgroup_path)
        indices = [
            index for index, value in enumerate(process_path.parts)
            if value == marker
        ]
        if len(indices) != 1:
            raise PilotHarnessStepCoordinatorError(
                "verified step cgroup lacks one exact step root"
            )
        step_root = PurePosixPath(*process_path.parts[: indices[0] + 1]).as_posix()
        try:
            capture = collect_stable_process_snapshot(
                pid=step_ready.subject.pid,
                expected_step_cgroup_path=step_root,
                system=self._invocation_system,
            )
        except Exception as exc:
            raise PilotHarnessStepCoordinatorError(
                "cannot capture stable pre-Apptainer step gate"
            ) from exc
        if (
            capture.snapshot.process_identity
            != (
                f"linux-process:{step_ready.subject.boot_id}:"
                f"{step_ready.subject.pid}:start:"
                f"{step_ready.subject.process_start_ticks}"
            )
            or capture.snapshot.cgroup_path != step_ready.subject.cgroup_path
            or capture.snapshot.cgroup_id != step_ready.subject.cgroup_id
        ):
            raise PilotHarnessStepCoordinatorError(
                "pre-Apptainer snapshot disagrees with verified step gate"
            )
        return capture

    def seal_observation_failure(
        self,
        plan: PilotHarnessDeploymentPlan,
        step_ready: PilotBarrierRecord,
        attempt: PilotHarnessStepObservationFailureAttempt,
    ) -> str:
        materialize_pilot_harness_step_failure_evidence(plan, step_ready, attempt)
        verified = verify_pilot_harness_step_failure_evidence(plan, step_ready)
        if verified.attempt != attempt:
            raise PilotHarnessStepCoordinatorError(
                "sealed step observation failure did not reload exactly"
            )
        return verified.manifest_sha256

    def publish_workload_release(
        self,
        plan: PilotHarnessDeploymentPlan,
        step_ready: PilotBarrierRecord,
        workload: BarrierWorkloadBinding,
        transition: PilotHarnessTransition,
        verified_uid: int,
    ) -> PilotBarrierRecord:
        record = build_pilot_harness_workload_release(
            plan,
            step_ready,
            transition,
            workload=workload,
            created_at_utc=self.clock(),
        )
        publish_pilot_harness_workload_release_as_uid(
            plan.coordination_root,
            record,
            verified_uid,
        )
        return record

    def stop_collector(self, handle: PilotHarnessLinuxCollectorHandle) -> None:
        self._collector_operations.stop(handle)

    def clock(self) -> datetime:
        return datetime.now(timezone.utc)
