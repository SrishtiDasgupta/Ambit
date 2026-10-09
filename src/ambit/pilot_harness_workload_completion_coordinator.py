"""Advance a released pilot workload only after verified completion evidence."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Generic, Protocol, TypeVar

from .pilot_barrier_wait import PilotBarrierTimeoutError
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
from .pilot_harness_step_coordinator import PilotHarnessStepCoordinationResult
from .pilot_harness_invocation_transition import PilotHarnessQualifiedInvocationResult
from .pilot_harness_workload_completion import (
    PilotHarnessWorkloadCompletionDisposition,
    PilotHarnessWorkloadCompletionResult,
)
from .schemas.pilot_barrier import BarrierRecordType, PilotBarrierRecord
from .schemas.pilot_harness import PilotHarnessPhase, PilotHarnessTransition
from .storage.json_pilot_harness import encode_pilot_harness_transition
from .storage.pilot_harness_journal_store import (
    PilotHarnessJournalStoreError,
    append_pilot_harness_transition,
    read_pilot_harness_journal,
)


_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class PilotHarnessWorkloadCompletionCoordinatorError(RuntimeError):
    """Raised when completion cannot safely follow the released workload."""


Handle = TypeVar("Handle", bound=PilotHarnessCollectorHandle)
Capture = TypeVar("Capture", bound="PilotHarnessWorkloadCompletionCapture")


class PilotHarnessWorkloadCompletionCapture(Protocol):
    result: PilotHarnessWorkloadCompletionResult


class PilotHarnessWorkloadCompletionCoordinatorOperations(
    Protocol[Handle, Capture]
):
    def ensure_collector_alive(self, handle: Handle) -> None: ...

    def capture(
        self,
        plan: PilotHarnessDeploymentPlan,
        step_ready: PilotBarrierRecord,
        workload_release: PilotBarrierRecord,
        released: PilotHarnessTransition,
    ) -> Capture: ...

    def seal(
        self,
        plan: PilotHarnessDeploymentPlan,
        step_ready: PilotBarrierRecord,
        workload_release: PilotBarrierRecord,
        released: PilotHarnessTransition,
        capture: Capture,
    ) -> str: ...

    def stop_collector(self, handle: Handle) -> None: ...

    def clock(self) -> datetime: ...


@dataclass(frozen=True)
class PilotHarnessWorkloadCompletionCoordinationResult(Generic[Handle]):
    phase: PilotHarnessPhase
    collector_session: PilotHarnessCollectorSession[Handle] | None
    transition: PilotHarnessTransition
    evidence_sha256: str | None


def _digest(value: object, field: str) -> str:
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
        raise PilotHarnessWorkloadCompletionCoordinatorError(
            f"{field} is not a SHA-256 digest"
        )
    return value


def _require_released_chain(
    plan: PilotHarnessDeploymentPlan,
    coordinated: PilotHarnessStepCoordinationResult[Handle] | PilotHarnessQualifiedInvocationResult[Handle],
) -> tuple[
    PilotHarnessCollectorSession[Handle],
    PilotBarrierRecord,
    PilotBarrierRecord,
    PilotHarnessTransition,
    PilotHarnessTransition,
]:
    session = coordinated.collector_session
    step_ready = coordinated.step_ready
    workload_release = coordinated.workload_release
    expected_phase = (
        PilotHarnessPhase.INVOCATION_QUALIFIED
        if isinstance(coordinated, PilotHarnessQualifiedInvocationResult)
        else PilotHarnessPhase.WORKLOAD_RELEASED
    )
    if (
        coordinated.phase is not expected_phase
        or session is None
        or step_ready is None
        or workload_release is None
    ):
        raise PilotHarnessWorkloadCompletionCoordinatorError(
            "completion requires an owned released workload"
        )
    try:
        journal = read_pilot_harness_journal(plan.evidence_root / "journal")
    except PilotHarnessJournalStoreError as exc:
        raise PilotHarnessWorkloadCompletionCoordinatorError(
            "cannot verify the released workload journal"
        ) from exc
    if not journal:
        raise PilotHarnessWorkloadCompletionCoordinatorError(
            "released workload journal is empty"
        )
    current = journal[-1]
    released = (
        coordinated.workload_released_transition
        if isinstance(coordinated, PilotHarnessQualifiedInvocationResult)
        else current
    )
    if (
        released.phase is not PilotHarnessPhase.WORKLOAD_RELEASED
        or released.plan_sha256 != pilot_harness_deployment_plan_sha256(plan)
        or not (released.run_id == plan.run_id == step_ready.run_id == workload_release.run_id)
        or not (released.nonce == plan.nonce == step_ready.nonce == workload_release.nonce)
        or released.job_id != step_ready.subject.job_id
        or released.step_id != step_ready.subject.step_id
        or released.node_name != step_ready.subject.node_name
        or released.verified_job_uid != plan.expected_submitter_uid
        or released.collector_context_sha256 != session.durable_context_sha256
        or released.step_verification_sha256
        != (
            coordinated.step_evidence_sha256
            if isinstance(coordinated, PilotHarnessQualifiedInvocationResult)
            else coordinated.evidence_sha256
        )
        or workload_release.record_type is not BarrierRecordType.WORKLOAD_RELEASE
        or workload_release.subject != step_ready.subject
        or workload_release.workload_binding is None
        or step_ready.record_type is not BarrierRecordType.STEP_READY
    ):
        raise PilotHarnessWorkloadCompletionCoordinatorError(
            "completion does not follow the exact released workload"
        )
    if isinstance(coordinated, PilotHarnessQualifiedInvocationResult) and (
        current != coordinated.transition
        or current.phase is not PilotHarnessPhase.INVOCATION_QUALIFIED
        or current.invocation_evidence_sha256
        != coordinated.invocation_evidence_sha256
    ):
        raise PilotHarnessWorkloadCompletionCoordinatorError(
            "completion does not follow exact invocation qualification"
        )
    return session, step_ready, workload_release, released, current


def _transition(
    previous: PilotHarnessTransition,
    phase: PilotHarnessPhase,
    created_at: datetime,
    *,
    workload_completion_sha256: str | None = None,
    failure_code: str | None = None,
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
        step_id=previous.step_id,
        verified_job_uid=previous.verified_job_uid,
        collector_context_sha256=previous.collector_context_sha256,
        job_verification_sha256=previous.job_verification_sha256,
        step_verification_sha256=previous.step_verification_sha256,
        workload_completion_sha256=workload_completion_sha256,
        invocation_evidence_sha256=previous.invocation_evidence_sha256,
        failure_code=failure_code,
        schema_version=previous.schema_version,
    )


def _append(plan: PilotHarnessDeploymentPlan, record: PilotHarnessTransition) -> None:
    try:
        append_pilot_harness_transition(plan.evidence_root / "journal", record)
    except PilotHarnessJournalStoreError as exc:
        raise PilotHarnessWorkloadCompletionCoordinatorError(
            f"cannot append {record.phase.value} transition"
        ) from exc


def _stop(
    operations: PilotHarnessWorkloadCompletionCoordinatorOperations[Handle, Capture],
    session: PilotHarnessCollectorSession[Handle],
) -> None:
    try:
        stop_pilot_harness_all_collectors(session, operations.stop_collector)
    except Exception as exc:
        raise PilotHarnessWorkloadCompletionCoordinatorError(
            "failed to stop collector after workload completion ended"
        ) from exc


def _terminal(
    plan: PilotHarnessDeploymentPlan,
    session: PilotHarnessCollectorSession[Handle],
    operations: PilotHarnessWorkloadCompletionCoordinatorOperations[Handle, Capture],
    previous: PilotHarnessTransition,
    phase: PilotHarnessPhase,
    failure_code: str,
) -> PilotHarnessWorkloadCompletionCoordinationResult[Handle]:
    record = _transition(
        previous,
        phase,
        operations.clock(),
        failure_code=failure_code,
    )
    append_error: Exception | None = None
    try:
        _append(plan, record)
    except Exception as exc:
        append_error = exc
    _stop(operations, session)
    if append_error is not None:
        raise append_error
    return PilotHarnessWorkloadCompletionCoordinationResult(
        phase,
        None,
        record,
        None,
    )


def coordinate_pilot_harness_workload_completion(
    plan: PilotHarnessDeploymentPlan,
    coordinated: PilotHarnessStepCoordinationResult[Handle] | PilotHarnessQualifiedInvocationResult[Handle],
    *,
    operations: PilotHarnessWorkloadCompletionCoordinatorOperations[Handle, Capture],
) -> PilotHarnessWorkloadCompletionCoordinationResult[Handle]:
    """Verify and seal completion while retaining ownership of the collector."""

    if not isinstance(plan, PilotHarnessDeploymentPlan):
        raise TypeError("plan must be a PilotHarnessDeploymentPlan")
    if not isinstance(
        coordinated,
        (PilotHarnessStepCoordinationResult, PilotHarnessQualifiedInvocationResult),
    ):
        raise TypeError("coordinated must be released or invocation-qualified")
    session, step_ready, workload_release, released, current = _require_released_chain(
        plan, coordinated
    )
    try:
        ensure_pilot_harness_all_collectors_alive(
            session, operations.ensure_collector_alive
        )
    except Exception:
        return _terminal(
            plan,
            session,
            operations,
            current,
            PilotHarnessPhase.FAILED,
            "workload-completion-collector-not-live",
        )
    try:
        capture = operations.capture(
            plan,
            step_ready,
            workload_release,
            released,
        )
    except PilotBarrierTimeoutError:
        return _terminal(
            plan,
            session,
            operations,
            current,
            PilotHarnessPhase.TIMED_OUT,
            "workload-completion-timeout",
        )
    except Exception:
        return _terminal(
            plan,
            session,
            operations,
            current,
            PilotHarnessPhase.FAILED,
            "workload-completion-observation-failed",
        )
    completion_result = getattr(capture, "result", None)
    if (
        not isinstance(completion_result, PilotHarnessWorkloadCompletionResult)
        or completion_result.disposition
        is not PilotHarnessWorkloadCompletionDisposition.VERIFIED
    ):
        return _terminal(
            plan,
            session,
            operations,
            current,
            PilotHarnessPhase.FAILED,
            "workload-completion-rejected",
        )
    try:
        evidence_sha256 = _digest(
            operations.seal(
                plan,
                step_ready,
                workload_release,
                released,
                capture,
            ),
            "workload completion evidence digest",
        )
        ensure_pilot_harness_all_collectors_alive(
            session, operations.ensure_collector_alive
        )
        finished = _transition(
            current,
            PilotHarnessPhase.WORKLOAD_FINISHED,
            operations.clock(),
            workload_completion_sha256=evidence_sha256,
        )
        _append(plan, finished)
    except Exception:
        return _terminal(
            plan,
            session,
            operations,
            current,
            PilotHarnessPhase.FAILED,
            "workload-completion-evidence-failed",
        )
    return PilotHarnessWorkloadCompletionCoordinationResult(
        finished.phase,
        session,
        finished,
        evidence_sha256,
    )
