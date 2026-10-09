"""Continuous pilot coordination from job release through workload release."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Generic, Protocol, TypeVar

from .pilot_barrier_wait import PilotBarrierTimeoutError
from .pilot_apptainer_invocation_linux import StableLinuxProcessCapture
from .pilot_harness_collector_activation import (
    PilotHarnessCollectorHandle,
    PilotHarnessCollectorSession,
)
from .pilot_harness_dual_collector_activation import (
    ensure_pilot_harness_all_collectors_alive,
    stop_pilot_harness_all_collectors,
)
from .pilot_harness_deployment_plan import (
    PilotHarnessDeploymentPlan,
    pilot_harness_deployment_plan_sha256,
)
from .pilot_harness_step_verification import PilotHarnessStepDisposition
from .pilot_harness_step_verification_linux import (
    PilotHarnessLinuxStepVerificationCapture,
    PilotHarnessStepLinuxObservationError,
    PilotHarnessStepObservationFailureAttempt,
)
from .schemas.pilot_barrier import (
    BarrierRecordType,
    BarrierWorkloadBinding,
    PilotBarrierRecord,
)
from .schemas.pilot_harness import PilotHarnessPhase, PilotHarnessTransition
from .storage.json_pilot_harness import encode_pilot_harness_transition
from .storage.pilot_harness_journal_store import (
    PilotHarnessJournalStoreError,
    append_pilot_harness_transition,
    read_pilot_harness_journal,
)


_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class PilotHarnessStepCoordinatorError(RuntimeError):
    """Raised when the live collector and step lifecycle cannot remain safe."""


Handle = TypeVar("Handle", bound=PilotHarnessCollectorHandle)


class PilotHarnessStepCoordinatorOperations(Protocol[Handle]):
    def ensure_collector_alive(self, handle: Handle) -> None: ...

    def load_workload(
        self, plan: PilotHarnessDeploymentPlan
    ) -> BarrierWorkloadBinding: ...

    def wait_step_ready(
        self, plan: PilotHarnessDeploymentPlan
    ) -> PilotBarrierRecord: ...

    def collect(
        self,
        plan: PilotHarnessDeploymentPlan,
        job_ready: PilotBarrierRecord,
        step_ready: PilotBarrierRecord,
        verified_uid: int,
    ) -> PilotHarnessLinuxStepVerificationCapture: ...

    def seal_verified(
        self,
        plan: PilotHarnessDeploymentPlan,
        job_ready: PilotBarrierRecord,
        step_ready: PilotBarrierRecord,
        capture: PilotHarnessLinuxStepVerificationCapture,
    ) -> str: ...

    def seal_rejection(
        self,
        plan: PilotHarnessDeploymentPlan,
        job_ready: PilotBarrierRecord,
        step_ready: PilotBarrierRecord,
        capture: PilotHarnessLinuxStepVerificationCapture,
    ) -> str: ...

    def capture_invocation_gate(
        self,
        plan: PilotHarnessDeploymentPlan,
        step_ready: PilotBarrierRecord,
    ) -> StableLinuxProcessCapture: ...

    def seal_observation_failure(
        self,
        plan: PilotHarnessDeploymentPlan,
        step_ready: PilotBarrierRecord,
        attempt: PilotHarnessStepObservationFailureAttempt,
    ) -> str: ...

    def publish_workload_release(
        self,
        plan: PilotHarnessDeploymentPlan,
        step_ready: PilotBarrierRecord,
        workload: BarrierWorkloadBinding,
        transition: PilotHarnessTransition,
        verified_uid: int,
    ) -> PilotBarrierRecord: ...

    def stop_collector(self, handle: Handle) -> None: ...

    def clock(self) -> datetime: ...


@dataclass(frozen=True)
class PilotHarnessStepCoordinationResult(Generic[Handle]):
    phase: PilotHarnessPhase
    collector_session: PilotHarnessCollectorSession[Handle] | None
    step_ready: PilotBarrierRecord | None
    workload_release: PilotBarrierRecord | None
    evidence_sha256: str | None
    gate_process_capture: StableLinuxProcessCapture | None = None


def _digest(value: object, field: str) -> str:
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
        raise PilotHarnessStepCoordinatorError(f"{field} is not a SHA-256 digest")
    return value


def _require_session(
    plan: PilotHarnessDeploymentPlan,
    job_ready: PilotBarrierRecord,
    session: PilotHarnessCollectorSession[Handle],
) -> None:
    try:
        journal = read_pilot_harness_journal(plan.evidence_root / "journal")
    except PilotHarnessJournalStoreError as exc:
        raise PilotHarnessStepCoordinatorError(
            "cannot verify the live collector journal"
        ) from exc
    previous = session.transition
    release = session.release
    if (
        not journal
        or journal[-1] != previous
        or previous.phase is not PilotHarnessPhase.JOB_RELEASED
        or previous.plan_sha256 != pilot_harness_deployment_plan_sha256(plan)
        or not (previous.run_id == plan.run_id == job_ready.run_id)
        or not (previous.nonce == plan.nonce == job_ready.nonce)
        or previous.job_id != job_ready.subject.job_id
        or previous.node_name != job_ready.subject.node_name
        or previous.verified_job_uid != plan.expected_submitter_uid
        or previous.collector_context_sha256 != session.durable_context_sha256
        or release.record_type is not BarrierRecordType.JOB_RELEASE
        or release.run_id != plan.run_id
        or release.nonce != plan.nonce
        or release.subject != job_ready.subject
        or release.collector_binding is None
        or release.collector_binding.durable_context_sha256
        != session.durable_context_sha256
    ):
        raise PilotHarnessStepCoordinatorError(
            "step coordination does not follow the live released job"
        )


def _transition(
    previous: PilotHarnessTransition,
    phase: PilotHarnessPhase,
    created_at: datetime,
    *,
    step_id: str | None = None,
    publication_fs_uid: int | None = None,
    step_verification_sha256: str | None = None,
    failure_code: str | None = None,
    failure_evidence_sha256: str | None = None,
) -> PilotHarnessTransition:
    return PilotHarnessTransition(
        run_id=previous.run_id,
        nonce=previous.nonce,
        plan_sha256=previous.plan_sha256,
        sequence_number=previous.sequence_number + 1,
        phase=phase,
        created_at_utc=created_at,
        node_name=previous.node_name,
        boot_id=previous.boot_id,
        harness_pid=previous.harness_pid,
        process_start_ticks=previous.process_start_ticks,
        previous_record_sha256=hashlib.sha256(
            encode_pilot_harness_transition(previous)
        ).hexdigest(),
        job_id=previous.job_id,
        step_id=step_id,
        verified_job_uid=previous.verified_job_uid,
        publication_fs_uid=publication_fs_uid,
        collector_context_sha256=previous.collector_context_sha256,
        job_verification_sha256=previous.job_verification_sha256,
        step_verification_sha256=step_verification_sha256,
        failure_code=failure_code,
        failure_evidence_sha256=failure_evidence_sha256,
        schema_version=previous.schema_version,
        invocation_evidence_sha256=previous.invocation_evidence_sha256,
    )


def _append(plan: PilotHarnessDeploymentPlan, value: PilotHarnessTransition) -> None:
    try:
        append_pilot_harness_transition(plan.evidence_root / "journal", value)
    except PilotHarnessJournalStoreError as exc:
        raise PilotHarnessStepCoordinatorError(
            f"cannot append {value.phase.value} transition"
        ) from exc


def _stop(
    operations: PilotHarnessStepCoordinatorOperations[Handle],
    session: PilotHarnessCollectorSession[Handle],
) -> None:
    try:
        stop_pilot_harness_all_collectors(session, operations.stop_collector)
    except Exception as exc:
        raise PilotHarnessStepCoordinatorError(
            "failed to stop collector after step coordination ended"
        ) from exc


def _terminal(
    plan: PilotHarnessDeploymentPlan,
    session: PilotHarnessCollectorSession[Handle],
    operations: PilotHarnessStepCoordinatorOperations[Handle],
    previous: PilotHarnessTransition,
    phase: PilotHarnessPhase,
    failure_code: str,
    *,
    step_id: str | None = None,
    step_verification_sha256: str | None = None,
    failure_evidence_sha256: str | None = None,
) -> PilotHarnessStepCoordinationResult[Handle]:
    record = _transition(
        previous,
        phase,
        operations.clock(),
        step_id=step_id,
        step_verification_sha256=step_verification_sha256,
        failure_code=failure_code,
        failure_evidence_sha256=failure_evidence_sha256,
    )
    append_error: Exception | None = None
    try:
        _append(plan, record)
    except Exception as exc:
        append_error = exc
    _stop(operations, session)
    if append_error is not None:
        raise append_error
    return PilotHarnessStepCoordinationResult(
        phase, None, None, None, failure_evidence_sha256
    )


def coordinate_pilot_harness_step_and_release_workload(
    plan: PilotHarnessDeploymentPlan,
    job_ready: PilotBarrierRecord,
    session: PilotHarnessCollectorSession[Handle],
    *,
    operations: PilotHarnessStepCoordinatorOperations[Handle],
) -> PilotHarnessStepCoordinationResult[Handle]:
    """Verify one explicit step while continuously owning its active collector."""

    if not isinstance(plan, PilotHarnessDeploymentPlan):
        raise TypeError("plan must be a PilotHarnessDeploymentPlan")
    if not isinstance(job_ready, PilotBarrierRecord):
        raise TypeError("job_ready must be a PilotBarrierRecord")
    if not isinstance(session, PilotHarnessCollectorSession):
        raise TypeError("session must be a PilotHarnessCollectorSession")
    _require_session(plan, job_ready, session)
    current = session.transition
    ensure_pilot_harness_all_collectors_alive(
        session, operations.ensure_collector_alive
    )
    try:
        workload = operations.load_workload(plan)
        if not isinstance(workload, BarrierWorkloadBinding):
            raise PilotHarnessStepCoordinatorError(
                "trusted workload loader returned an invalid binding"
            )
    except Exception:
        return _terminal(
            plan,
            session,
            operations,
            current,
            PilotHarnessPhase.FAILED,
            "workload-plan-invalid",
        )
    try:
        step_ready = operations.wait_step_ready(plan)
    except PilotBarrierTimeoutError:
        return _terminal(
            plan,
            session,
            operations,
            current,
            PilotHarnessPhase.TIMED_OUT,
            "step-ready-timeout",
        )
    if (
        step_ready.record_type is not BarrierRecordType.STEP_READY
        or step_ready.run_id != plan.run_id
        or step_ready.nonce != plan.nonce
        or step_ready.subject.job_id != job_ready.subject.job_id
    ):
        return _terminal(
            plan,
            session,
            operations,
            current,
            PilotHarnessPhase.FAILED,
            "step-ready-invalid",
            step_id=step_ready.subject.step_id,
        )
    try:
        capture = operations.collect(
            plan,
            job_ready,
            step_ready,
            plan.expected_submitter_uid,
        )
    except PilotHarnessStepLinuxObservationError as exc:
        failure_digest = None
        if exc.attempt is not None:
            try:
                failure_digest = _digest(
                    operations.seal_observation_failure(
                        plan, step_ready, exc.attempt
                    ),
                    "step observation failure digest",
                )
            except Exception:
                failure_digest = None
        return _terminal(
            plan,
            session,
            operations,
            current,
            PilotHarnessPhase.FAILED,
            "step-observation-failed",
            step_id=step_ready.subject.step_id,
            failure_evidence_sha256=failure_digest,
        )

    if capture.result.disposition is PilotHarnessStepDisposition.REJECTED:
        rejection_digest = None
        failure_code = "step-verification-rejected"
        try:
            rejection_digest = _digest(
                operations.seal_rejection(
                    plan, job_ready, step_ready, capture
                ),
                "step rejection digest",
            )
        except Exception:
            failure_code = "step-rejection-evidence-failed"
        return _terminal(
            plan,
            session,
            operations,
            current,
            PilotHarnessPhase.FAILED,
            failure_code,
            step_id=step_ready.subject.step_id,
            failure_evidence_sha256=rejection_digest,
        )

    try:
        step_digest = _digest(
            operations.seal_verified(plan, job_ready, step_ready, capture),
            "step verification digest",
        )
        verified = _transition(
            current,
            PilotHarnessPhase.STEP_VERIFIED,
            operations.clock(),
            step_id=step_ready.subject.step_id,
            step_verification_sha256=step_digest,
        )
        _append(plan, verified)
        current = verified
        gate_capture = operations.capture_invocation_gate(plan, step_ready)
        if not isinstance(gate_capture, StableLinuxProcessCapture):
            raise PilotHarnessStepCoordinatorError(
                "invocation gate capture is invalid"
            )
        ensure_pilot_harness_all_collectors_alive(
            session, operations.ensure_collector_alive
        )
        release = operations.publish_workload_release(
            plan,
            step_ready,
            workload,
            verified,
            plan.expected_submitter_uid,
        )
        writer = release.writer
        if (
            release.record_type is not BarrierRecordType.WORKLOAD_RELEASE
            or release.run_id != plan.run_id
            or release.nonce != plan.nonce
            or release.subject != step_ready.subject
            or release.workload_binding != workload
            or writer.host_name != verified.node_name
            or writer.boot_id != verified.boot_id
            or writer.pid != verified.harness_pid
            or writer.process_start_ticks != verified.process_start_ticks
        ):
            raise PilotHarnessStepCoordinatorError(
                "published workload release is not bound to the verified step"
            )
        released = _transition(
            current,
            PilotHarnessPhase.WORKLOAD_RELEASED,
            operations.clock(),
            step_id=step_ready.subject.step_id,
            publication_fs_uid=plan.expected_submitter_uid,
            step_verification_sha256=step_digest,
        )
        _append(plan, released)
        return PilotHarnessStepCoordinationResult(
            released.phase, session, step_ready, release, step_digest, gate_capture
        )
    except Exception:
        return _terminal(
            plan,
            session,
            operations,
            current,
            PilotHarnessPhase.FAILED,
            "step-verification-or-workload-release-failed",
            step_id=step_ready.subject.step_id,
            step_verification_sha256=current.step_verification_sha256,
        )
