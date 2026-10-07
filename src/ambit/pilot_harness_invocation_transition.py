"""Bind sealed invocation evidence into the v0.2 harness journal."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Generic, Protocol, TypeVar

from .pilot_harness_collector_activation import (
    PilotHarnessCollectorHandle,
    PilotHarnessCollectorSession,
)
from .pilot_harness_deployment_plan import (
    PilotHarnessDeploymentPlan,
    pilot_harness_deployment_plan_sha256,
)
from .pilot_harness_invocation_coordinator import (
    PilotHarnessInvocationCoordinationDisposition,
    PilotHarnessInvocationCoordinationResult,
)
from .pilot_harness_step_coordinator import PilotHarnessStepCoordinationResult
from .schemas.pilot_apptainer_invocation_barrier import (
    ApptainerInvocationBarrierRecord,
    ApptainerInvocationBarrierRecordType,
)
from .schemas.pilot_barrier import PilotBarrierRecord
from .schemas.pilot_harness import (
    PILOT_HARNESS_TRANSITION_SCHEMA_V02,
    PilotHarnessPhase,
    PilotHarnessTransition,
)
from .storage.json_pilot_harness import encode_pilot_harness_transition
from .storage.pilot_harness_journal_store import (
    PilotHarnessJournalStoreError,
    append_pilot_harness_transition,
    read_pilot_harness_journal,
)


_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
Handle = TypeVar("Handle", bound=PilotHarnessCollectorHandle)


class PilotHarnessInvocationTransitionError(RuntimeError):
    """Raised when qualified invocation evidence cannot extend the journal."""


class PilotHarnessInvocationTransitionOperations(Protocol):
    def clock(self) -> datetime: ...


class DefaultPilotHarnessInvocationTransitionOperations:
    def clock(self) -> datetime:
        return datetime.now(timezone.utc)


@dataclass(frozen=True)
class PilotHarnessQualifiedInvocationResult(Generic[Handle]):
    phase: PilotHarnessPhase
    collector_session: PilotHarnessCollectorSession[Handle]
    step_ready: PilotBarrierRecord
    workload_release: PilotBarrierRecord
    workload_released_transition: PilotHarnessTransition
    step_evidence_sha256: str
    invocation_ready: ApptainerInvocationBarrierRecord
    invocation_release: ApptainerInvocationBarrierRecord
    invocation_evidence_sha256: str
    transition: PilotHarnessTransition


def record_pilot_harness_qualified_invocation(
    plan: PilotHarnessDeploymentPlan,
    step: PilotHarnessStepCoordinationResult[Handle],
    invocation: PilotHarnessInvocationCoordinationResult[Handle],
    *,
    operations: PilotHarnessInvocationTransitionOperations | None = None,
) -> PilotHarnessQualifiedInvocationResult[Handle]:
    """Append v0.2 qualification only after evidence sealing and release."""

    if not isinstance(plan, PilotHarnessDeploymentPlan):
        raise TypeError("plan must be a PilotHarnessDeploymentPlan")
    if not isinstance(step, PilotHarnessStepCoordinationResult):
        raise TypeError("step must be a PilotHarnessStepCoordinationResult")
    if not isinstance(invocation, PilotHarnessInvocationCoordinationResult):
        raise TypeError("invocation must be invocation coordination evidence")
    digest = invocation.evidence_sha256
    if (
        step.phase is not PilotHarnessPhase.WORKLOAD_RELEASED
        or step.collector_session is None
        or step.step_ready is None
        or step.workload_release is None
        or invocation.disposition
        is not PilotHarnessInvocationCoordinationDisposition.RELEASED
        or invocation.collector_session is not step.collector_session
        or invocation.ready is None
        or invocation.release is None
        or invocation.qualification is None
        or invocation.failure_code is not None
        or not isinstance(digest, str)
        or not _SHA256_RE.fullmatch(digest)
        or invocation.release.record_type
        is not ApptainerInvocationBarrierRecordType.RELEASE
        or invocation.ready.record_type
        is not ApptainerInvocationBarrierRecordType.READY
        or invocation.release.invocation_identity
        != invocation.qualification.invocation_identity
    ):
        raise PilotHarnessInvocationTransitionError(
            "invocation qualification is incomplete or not bound to the released step"
        )
    try:
        journal = read_pilot_harness_journal(plan.evidence_root / "journal")
    except PilotHarnessJournalStoreError as exc:
        raise PilotHarnessInvocationTransitionError(
            "cannot verify the workload-released journal"
        ) from exc
    if not journal:
        raise PilotHarnessInvocationTransitionError(
            "invocation qualification journal is empty"
        )
    previous = journal[-1]
    if (
        previous.schema_version != PILOT_HARNESS_TRANSITION_SCHEMA_V02
        or previous.phase is not PilotHarnessPhase.WORKLOAD_RELEASED
        or previous.plan_sha256 != pilot_harness_deployment_plan_sha256(plan)
        or previous.run_id != plan.run_id
        or previous.nonce != plan.nonce
        or previous.step_verification_sha256 != step.evidence_sha256
    ):
        raise PilotHarnessInvocationTransitionError(
            "invocation qualification does not follow the journal head"
        )
    system = operations or DefaultPilotHarnessInvocationTransitionOperations()
    qualified = PilotHarnessTransition(
        run_id=previous.run_id,
        nonce=previous.nonce,
        plan_sha256=previous.plan_sha256,
        sequence_number=previous.sequence_number + 1,
        phase=PilotHarnessPhase.INVOCATION_QUALIFIED,
        created_at_utc=system.clock(),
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
        invocation_evidence_sha256=digest,
        schema_version=PILOT_HARNESS_TRANSITION_SCHEMA_V02,
    )
    try:
        append_pilot_harness_transition(plan.evidence_root / "journal", qualified)
    except PilotHarnessJournalStoreError as exc:
        raise PilotHarnessInvocationTransitionError(
            "cannot append invocation-qualified transition"
        ) from exc
    return PilotHarnessQualifiedInvocationResult(
        qualified.phase,
        step.collector_session,
        step.step_ready,
        step.workload_release,
        previous,
        previous.step_verification_sha256,
        invocation.ready,
        invocation.release,
        digest,
        qualified,
    )


def record_pilot_harness_invocation_failure(
    plan: PilotHarnessDeploymentPlan,
    step: PilotHarnessStepCoordinationResult[Handle],
    invocation: PilotHarnessInvocationCoordinationResult[Handle],
    *,
    operations: PilotHarnessInvocationTransitionOperations | None = None,
) -> PilotHarnessTransition:
    """Seal a terminal v0.2 journal record without releasing the worker."""

    if not isinstance(plan, PilotHarnessDeploymentPlan):
        raise TypeError("plan must be a PilotHarnessDeploymentPlan")
    if not isinstance(step, PilotHarnessStepCoordinationResult):
        raise TypeError("step must be a PilotHarnessStepCoordinationResult")
    if not isinstance(invocation, PilotHarnessInvocationCoordinationResult):
        raise TypeError("invocation must be invocation coordination evidence")
    if (
        step.phase is not PilotHarnessPhase.WORKLOAD_RELEASED
        or invocation.disposition
        is PilotHarnessInvocationCoordinationDisposition.RELEASED
        or invocation.collector_session is not None
        or invocation.release is not None
        or not isinstance(invocation.failure_code, str)
        or not invocation.failure_code
    ):
        raise PilotHarnessInvocationTransitionError(
            "invocation failure is not terminal or may have released the worker"
        )
    evidence = invocation.evidence_sha256
    if evidence is not None and (
        not isinstance(evidence, str) or not _SHA256_RE.fullmatch(evidence)
    ):
        raise PilotHarnessInvocationTransitionError(
            "invocation failure evidence digest is invalid"
        )
    try:
        journal = read_pilot_harness_journal(plan.evidence_root / "journal")
    except PilotHarnessJournalStoreError as exc:
        raise PilotHarnessInvocationTransitionError(
            "cannot verify invocation failure journal"
        ) from exc
    if not journal:
        raise PilotHarnessInvocationTransitionError(
            "invocation failure journal is empty"
        )
    previous = journal[-1]
    if (
        previous.schema_version != PILOT_HARNESS_TRANSITION_SCHEMA_V02
        or previous.phase is not PilotHarnessPhase.WORKLOAD_RELEASED
        or previous.plan_sha256 != pilot_harness_deployment_plan_sha256(plan)
    ):
        raise PilotHarnessInvocationTransitionError(
            "invocation failure does not follow the released workload"
        )
    system = operations or DefaultPilotHarnessInvocationTransitionOperations()
    phase = (
        PilotHarnessPhase.TIMED_OUT
        if invocation.disposition
        is PilotHarnessInvocationCoordinationDisposition.TIMED_OUT
        else PilotHarnessPhase.FAILED
    )
    failed = PilotHarnessTransition(
        run_id=previous.run_id,
        nonce=previous.nonce,
        plan_sha256=previous.plan_sha256,
        sequence_number=previous.sequence_number + 1,
        phase=phase,
        created_at_utc=system.clock(),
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
        failure_evidence_sha256=evidence,
        failure_code=invocation.failure_code,
        schema_version=PILOT_HARNESS_TRANSITION_SCHEMA_V02,
    )
    try:
        append_pilot_harness_transition(plan.evidence_root / "journal", failed)
    except PilotHarnessJournalStoreError as exc:
        raise PilotHarnessInvocationTransitionError(
            "cannot append terminal invocation failure"
        ) from exc
    return failed
