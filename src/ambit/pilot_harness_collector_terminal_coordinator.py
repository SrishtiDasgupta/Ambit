"""Stop, qualify, and seal the owned pilot process collector."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, TypeVar

from .pilot_harness_collector_activation import PilotHarnessCollectorHandle
from .pilot_harness_dual_collector_activation import (
    PilotHarnessDualCollectorSession,
    stop_pilot_harness_all_collectors,
)
from .pilot_harness_collector_terminal import (
    PilotHarnessCollectorTerminalDisposition,
    PilotHarnessCollectorTerminalResult,
)
from .pilot_harness_deployment_plan import (
    PilotHarnessDeploymentPlan,
    pilot_harness_deployment_plan_sha256,
)
from .pilot_harness_workload_completion_coordinator import (
    PilotHarnessWorkloadCompletionCoordinationResult,
)
from .schemas.pilot_harness import PilotHarnessPhase, PilotHarnessTransition
from .storage.json_pilot_harness import encode_pilot_harness_transition
from .storage.pilot_harness_journal_store import (
    PilotHarnessJournalStoreError,
    append_pilot_harness_transition,
    read_pilot_harness_journal,
)


_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class PilotHarnessCollectorTerminalCoordinatorError(RuntimeError):
    """Raised when terminal collection cannot safely follow completion."""


Handle = TypeVar("Handle", bound=PilotHarnessCollectorHandle)
Capture = TypeVar("Capture", bound="PilotHarnessCollectorTerminalCapture")


class PilotHarnessCollectorTerminalCapture(Protocol):
    result: PilotHarnessCollectorTerminalResult


class PilotHarnessCollectorTerminalCoordinatorOperations(Protocol[Handle, Capture]):
    def stop_collector(self, handle: Handle) -> None: ...

    def capture(self, plan, active, workload_finished, handle) -> Capture: ...

    def seal(self, plan, active, workload_finished, capture: Capture) -> str: ...

    def clock(self) -> datetime: ...


@dataclass(frozen=True)
class PilotHarnessCollectorTerminalCoordinationResult:
    phase: PilotHarnessPhase
    transition: PilotHarnessTransition
    evidence_sha256: str | None


def _digest(value: object) -> str:
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
        raise PilotHarnessCollectorTerminalCoordinatorError(
            "collector terminal evidence digest is invalid"
        )
    return value


def _require_finished(
    plan: PilotHarnessDeploymentPlan,
    coordinated: PilotHarnessWorkloadCompletionCoordinationResult[Handle],
):
    session = coordinated.collector_session
    if (
        coordinated.phase is not PilotHarnessPhase.WORKLOAD_FINISHED
        or session is None
        or coordinated.evidence_sha256 is None
    ):
        raise PilotHarnessCollectorTerminalCoordinatorError(
            "collector terminal coordination requires an owned finished workload"
        )
    try:
        journal = read_pilot_harness_journal(plan.evidence_root / "journal")
    except PilotHarnessJournalStoreError as exc:
        raise PilotHarnessCollectorTerminalCoordinatorError(
            "cannot verify workload-finished journal"
        ) from exc
    finished = coordinated.transition
    if (
        not journal
        or journal[-1] != finished
        or finished.phase is not PilotHarnessPhase.WORKLOAD_FINISHED
        or finished.plan_sha256 != pilot_harness_deployment_plan_sha256(plan)
        or finished.run_id != plan.run_id
        or finished.nonce != plan.nonce
        or finished.workload_completion_sha256 != coordinated.evidence_sha256
        or finished.collector_context_sha256 != session.durable_context_sha256
        or session.active_capture.run_id != plan.run_id
        or session.active_capture.nonce != plan.nonce
        or session.active_capture.job_id != finished.job_id
        or session.active_capture.node_name != finished.node_name
    ):
        raise PilotHarnessCollectorTerminalCoordinatorError(
            "collector terminal coordination does not follow exact completion"
        )
    if isinstance(session, PilotHarnessDualCollectorSession) and (
        session.filesystem_active_capture.run_id != plan.run_id
        or session.filesystem_active_capture.nonce != plan.nonce
        or session.filesystem_active_capture.job_id != finished.job_id
        or session.filesystem_active_capture.node_name != finished.node_name
    ):
        raise PilotHarnessCollectorTerminalCoordinatorError(
            "filesystem terminal coordination does not follow exact completion"
        )
    return session, finished


def _transition(
    previous: PilotHarnessTransition,
    phase: PilotHarnessPhase,
    created_at: datetime,
    *,
    collector_terminal_sha256: str | None = None,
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
        step_id=previous.step_id,
        verified_job_uid=previous.verified_job_uid,
        collector_context_sha256=previous.collector_context_sha256,
        job_verification_sha256=previous.job_verification_sha256,
        step_verification_sha256=previous.step_verification_sha256,
        workload_completion_sha256=previous.workload_completion_sha256,
        collector_terminal_sha256=collector_terminal_sha256,
        invocation_evidence_sha256=previous.invocation_evidence_sha256,
        failure_code=failure_code,
        failure_evidence_sha256=failure_evidence_sha256,
        schema_version=previous.schema_version,
    )


def _append(plan, record) -> None:
    try:
        append_pilot_harness_transition(plan.evidence_root / "journal", record)
    except PilotHarnessJournalStoreError as exc:
        raise PilotHarnessCollectorTerminalCoordinatorError(
            f"cannot append {record.phase.value} transition"
        ) from exc


def _failed(
    plan,
    operations,
    previous,
    code: str,
    evidence: str | None = None,
) -> PilotHarnessCollectorTerminalCoordinationResult:
    record = _transition(
        previous,
        PilotHarnessPhase.FAILED,
        operations.clock(),
        failure_code=code,
        failure_evidence_sha256=evidence,
    )
    _append(plan, record)
    return PilotHarnessCollectorTerminalCoordinationResult(
        record.phase, record, evidence
    )


def coordinate_pilot_harness_collector_terminal(
    plan: PilotHarnessDeploymentPlan,
    coordinated: PilotHarnessWorkloadCompletionCoordinationResult[Handle],
    *,
    operations: PilotHarnessCollectorTerminalCoordinatorOperations[Handle, Capture],
) -> PilotHarnessCollectorTerminalCoordinationResult:
    """Stop the collector and advance only after independently sealed clean evidence."""

    if not isinstance(plan, PilotHarnessDeploymentPlan):
        raise TypeError("plan must be a PilotHarnessDeploymentPlan")
    if not isinstance(coordinated, PilotHarnessWorkloadCompletionCoordinationResult):
        raise TypeError(
            "coordinated must be a PilotHarnessWorkloadCompletionCoordinationResult"
        )
    session, finished = _require_finished(plan, coordinated)
    try:
        stop_pilot_harness_all_collectors(session, operations.stop_collector)
    except Exception:
        return _failed(plan, operations, finished, "collector-stop-failed")
    try:
        capture = operations.capture(
            plan,
            session.active_capture,
            finished,
            session.handle,
        )
    except Exception:
        return _failed(
            plan,
            operations,
            finished,
            "collector-terminal-observation-failed",
        )
    filesystem_capture = None
    if isinstance(session, PilotHarnessDualCollectorSession):
        try:
            filesystem_capture = session.filesystem_operations.capture_terminal(
                plan,
                session.filesystem_plan,
                session.filesystem_active_capture,
                finished,
                session.filesystem_handle,
            )
        except Exception:
            return _failed(
                plan,
                operations,
                finished,
                "filesystem-terminal-observation-failed",
            )
    result = getattr(capture, "result", None)
    if not isinstance(result, PilotHarnessCollectorTerminalResult):
        return _failed(
            plan,
            operations,
            finished,
            "collector-terminal-observation-invalid",
        )
    try:
        process_evidence = _digest(
            operations.seal(plan, session.active_capture, finished, capture)
        )
    except Exception:
        return _failed(
            plan,
            operations,
            finished,
            "collector-terminal-evidence-failed",
        )
    if result.disposition is not PilotHarnessCollectorTerminalDisposition.SEALED:
        return _failed(
            plan,
            operations,
            finished,
            "collector-terminal-rejected",
            process_evidence,
        )
    evidence = process_evidence
    if isinstance(session, PilotHarnessDualCollectorSession):
        try:
            filesystem_evidence = _digest(
                session.filesystem_operations.seal_terminal(
                    plan,
                    session.filesystem_plan,
                    session.filesystem_active_capture,
                    finished,
                    filesystem_capture,
                )
            )
            from .pilot_harness_dual_collector_terminal import (
                materialize_pilot_harness_dual_collector_terminal,
            )

            evidence = _digest(
                materialize_pilot_harness_dual_collector_terminal(
                    plan,
                    process_evidence,
                    filesystem_evidence,
                )
            )
        except Exception:
            return _failed(
                plan,
                operations,
                finished,
                "filesystem-terminal-evidence-failed",
                process_evidence,
            )
    sealed = _transition(
        finished,
        PilotHarnessPhase.COLLECTOR_SEALED,
        operations.clock(),
        collector_terminal_sha256=evidence,
    )
    _append(plan, sealed)
    return PilotHarnessCollectorTerminalCoordinationResult(
        sealed.phase, sealed, evidence
    )
