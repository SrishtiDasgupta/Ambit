"""Pure state and hash-chain validation for the pilot harness journal."""

from __future__ import annotations

import hashlib
from collections.abc import Sequence

from .schemas.pilot_harness import (
    PILOT_HARNESS_TRANSITION_SCHEMA_V01,
    PILOT_HARNESS_TRANSITION_SCHEMA_V02,
    PilotHarnessPhase,
    PilotHarnessTransition,
)
from .storage.json_pilot_harness import encode_pilot_harness_transition


class PilotHarnessJournalError(ValueError):
    """Raised when a harness journal is incomplete or internally inconsistent."""


_COMMON_NEXT = {
    PilotHarnessPhase.STARTED: {PilotHarnessPhase.NOT_ALLOCATED, PilotHarnessPhase.JOB_VERIFIED},
    PilotHarnessPhase.JOB_VERIFIED: {PilotHarnessPhase.COLLECTOR_ACTIVE},
    PilotHarnessPhase.COLLECTOR_ACTIVE: {PilotHarnessPhase.JOB_RELEASED},
    PilotHarnessPhase.JOB_RELEASED: {PilotHarnessPhase.STEP_VERIFIED},
    PilotHarnessPhase.STEP_VERIFIED: {PilotHarnessPhase.WORKLOAD_RELEASED},
    PilotHarnessPhase.WORKLOAD_FINISHED: {PilotHarnessPhase.COLLECTOR_SEALED},
    PilotHarnessPhase.COLLECTOR_SEALED: {PilotHarnessPhase.COMPLETED},
}
_NORMAL_NEXT = {
    PILOT_HARNESS_TRANSITION_SCHEMA_V01: {
        **_COMMON_NEXT,
        PilotHarnessPhase.WORKLOAD_RELEASED: {PilotHarnessPhase.WORKLOAD_FINISHED},
    },
    PILOT_HARNESS_TRANSITION_SCHEMA_V02: {
        **_COMMON_NEXT,
        PilotHarnessPhase.WORKLOAD_RELEASED: {
            PilotHarnessPhase.INVOCATION_QUALIFIED
        },
        PilotHarnessPhase.INVOCATION_QUALIFIED: {
            PilotHarnessPhase.WORKLOAD_FINISHED
        },
    },
}
_TERMINAL = {
    PilotHarnessPhase.NOT_ALLOCATED,
    PilotHarnessPhase.COMPLETED,
    PilotHarnessPhase.FAILED,
    PilotHarnessPhase.TIMED_OUT,
}


def validate_pilot_harness_journal(
    records: Sequence[PilotHarnessTransition],
) -> PilotHarnessPhase:
    if not isinstance(records, Sequence) or not records:
        raise PilotHarnessJournalError("journal must contain at least one transition")
    first = records[0]
    if not isinstance(first, PilotHarnessTransition) or first.phase is not PilotHarnessPhase.STARTED:
        raise PilotHarnessJournalError("journal must begin with started")
    identity = (
        first.run_id,
        first.nonce,
        first.plan_sha256,
        first.node_name,
        first.boot_id,
        first.harness_pid,
        first.process_start_ticks,
    )
    previous = first
    for index, record in enumerate(records, start=1):
        if not isinstance(record, PilotHarnessTransition):
            raise PilotHarnessJournalError("journal contains a non-transition")
        if record.sequence_number != index:
            raise PilotHarnessJournalError("journal sequence is not contiguous")
        if (
            record.run_id,
            record.nonce,
            record.plan_sha256,
            record.node_name,
            record.boot_id,
            record.harness_pid,
            record.process_start_ticks,
        ) != identity:
            raise PilotHarnessJournalError("harness identity changed within journal")
        if record.schema_version != first.schema_version:
            raise PilotHarnessJournalError("schema changed within journal")
        if index == 1:
            continue
        expected_hash = hashlib.sha256(
            encode_pilot_harness_transition(previous)
        ).hexdigest()
        if record.previous_record_sha256 != expected_hash:
            raise PilotHarnessJournalError("previous-record digest does not match")
        allowed = set(
            _NORMAL_NEXT.get(first.schema_version, {}).get(previous.phase, set())
        )
        if previous.phase not in _TERMINAL:
            allowed.update((PilotHarnessPhase.FAILED, PilotHarnessPhase.TIMED_OUT))
        if record.phase not in allowed:
            raise PilotHarnessJournalError(
                f"invalid harness transition: {previous.phase.value} -> {record.phase.value}"
            )
        if record.job_id is not None and previous.job_id is not None and record.job_id != previous.job_id:
            raise PilotHarnessJournalError("job identity changed within journal")
        if record.verified_job_uid is not None and previous.verified_job_uid is not None and record.verified_job_uid != previous.verified_job_uid:
            raise PilotHarnessJournalError("verified job UID changed within journal")
        if record.step_id is not None and previous.step_id is not None and record.step_id != previous.step_id:
            raise PilotHarnessJournalError("step identity changed within journal")
        if (
            previous.job_verification_sha256 is not None
            and record.job_verification_sha256
            != previous.job_verification_sha256
        ):
            raise PilotHarnessJournalError(
                "job-verification evidence changed within journal"
            )
        if (
            previous.collector_context_sha256 is not None
            and record.collector_context_sha256
            != previous.collector_context_sha256
        ):
            raise PilotHarnessJournalError(
                "collector context changed within journal"
            )
        if (
            previous.step_verification_sha256 is not None
            and record.step_verification_sha256
            != previous.step_verification_sha256
        ):
            raise PilotHarnessJournalError(
                "step-verification evidence changed within journal"
            )
        if (
            previous.invocation_evidence_sha256 is not None
            and record.invocation_evidence_sha256
            != previous.invocation_evidence_sha256
        ):
            raise PilotHarnessJournalError(
                "invocation evidence changed within journal"
            )
        if (
            previous.workload_completion_sha256 is not None
            and record.workload_completion_sha256
            != previous.workload_completion_sha256
        ):
            raise PilotHarnessJournalError(
                "workload-completion evidence changed within journal"
            )
        if (
            previous.collector_terminal_sha256 is not None
            and record.collector_terminal_sha256
            != previous.collector_terminal_sha256
        ):
            raise PilotHarnessJournalError(
                "collector-terminal evidence changed within journal"
            )
        if (
            previous.run_outcome_sha256 is not None
            and record.run_outcome_sha256 != previous.run_outcome_sha256
        ):
            raise PilotHarnessJournalError(
                "run-outcome evidence changed within journal"
            )
        previous = record
    return records[-1].phase
