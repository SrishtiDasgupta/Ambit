"""Seal the final pilot outcome before marking the journal completed."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol

from .pilot_harness_collector_terminal_coordinator import (
    PilotHarnessCollectorTerminalCoordinationResult,
)
from .pilot_harness_deployment_plan import PilotHarnessDeploymentPlan, pilot_harness_deployment_plan_sha256
from .pilot_harness_outcome import PilotHarnessOutcome, build_pilot_harness_outcome
from .schemas.pilot_harness import PilotHarnessPhase, PilotHarnessTransition
from .storage.json_pilot_harness import encode_pilot_harness_transition
from .storage.pilot_harness_journal_store import append_pilot_harness_transition, read_pilot_harness_journal
from .storage.pilot_harness_outcome_store import materialize_pilot_harness_outcome, verify_pilot_harness_outcome


_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class PilotHarnessFinalizationError(RuntimeError):
    """Raised when a sealed collector run cannot be safely completed."""


class PilotHarnessFinalizationOperations(Protocol):
    def clock(self) -> datetime: ...
    def seal(self, plan, transition, outcome) -> str: ...


class DefaultPilotHarnessFinalizationOperations:
    def clock(self) -> datetime:
        return datetime.now(timezone.utc)

    def seal(self, plan, transition, outcome) -> str:
        outcome_path = plan.evidence_root / "run-outcome.json"
        if outcome_path.exists() or outcome_path.is_symlink():
            verified = verify_pilot_harness_outcome(plan, transition)
            if verified.outcome != outcome:
                raise PilotHarnessFinalizationError(
                    "existing outcome differs from requested outcome"
                )
            return verified.sha256
        digest = materialize_pilot_harness_outcome(plan, transition, outcome)
        verified = verify_pilot_harness_outcome(plan, transition)
        if verified.outcome != outcome or verified.sha256 != digest:
            raise PilotHarnessFinalizationError("sealed outcome did not reload exactly")
        return digest


@dataclass(frozen=True)
class PilotHarnessFinalizationResult:
    phase: PilotHarnessPhase
    transition: PilotHarnessTransition
    outcome_sha256: str


def complete_pilot_harness_run(plan, coordinated, *, operations=None):
    if not isinstance(plan, PilotHarnessDeploymentPlan):
        raise TypeError("plan must be a PilotHarnessDeploymentPlan")
    if not isinstance(coordinated, PilotHarnessCollectorTerminalCoordinationResult):
        raise TypeError("coordinated must be terminal coordination evidence")
    if coordinated.phase is not PilotHarnessPhase.COLLECTOR_SEALED:
        raise PilotHarnessFinalizationError("finalization requires collector-sealed")
    journal = read_pilot_harness_journal(plan.evidence_root / "journal")
    sealed = coordinated.transition
    if (not journal or journal[-1] != sealed or sealed.phase is not PilotHarnessPhase.COLLECTOR_SEALED
            or sealed.plan_sha256 != pilot_harness_deployment_plan_sha256(plan)
            or coordinated.evidence_sha256 != sealed.collector_terminal_sha256):
        raise PilotHarnessFinalizationError("collector-sealed journal does not match result")
    system = operations or DefaultPilotHarnessFinalizationOperations()
    outcome = build_pilot_harness_outcome(plan, sealed, system.clock())
    try:
        digest = system.seal(plan, sealed, outcome)
    except Exception as exc:
        raise PilotHarnessFinalizationError("run outcome could not be sealed") from exc
    if not isinstance(digest, str) or not _SHA256_RE.fullmatch(digest):
        raise PilotHarnessFinalizationError("run outcome digest is invalid")
    completed_at = system.clock()
    if completed_at < outcome.completed_at_utc:
        raise PilotHarnessFinalizationError(
            "completed transition cannot predate the sealed outcome"
        )
    completed = PilotHarnessTransition(
        run_id=sealed.run_id, nonce=sealed.nonce, plan_sha256=sealed.plan_sha256,
        sequence_number=sealed.sequence_number + 1, phase=PilotHarnessPhase.COMPLETED,
        created_at_utc=completed_at, node_name=sealed.node_name, boot_id=sealed.boot_id,
        harness_pid=sealed.harness_pid, process_start_ticks=sealed.process_start_ticks,
        previous_record_sha256=hashlib.sha256(encode_pilot_harness_transition(sealed)).hexdigest(),
        job_id=sealed.job_id, step_id=sealed.step_id,
        verified_job_uid=sealed.verified_job_uid,
        collector_context_sha256=sealed.collector_context_sha256,
        job_verification_sha256=sealed.job_verification_sha256,
        step_verification_sha256=sealed.step_verification_sha256,
        workload_completion_sha256=sealed.workload_completion_sha256,
        collector_terminal_sha256=sealed.collector_terminal_sha256,
        invocation_evidence_sha256=sealed.invocation_evidence_sha256,
        run_outcome_sha256=digest,
        schema_version=sealed.schema_version,
    )
    try:
        append_pilot_harness_transition(plan.evidence_root / "journal", completed)
    except Exception as exc:
        raise PilotHarnessFinalizationError("completed transition could not be appended") from exc
    return PilotHarnessFinalizationResult(PilotHarnessPhase.COMPLETED, completed, digest)
