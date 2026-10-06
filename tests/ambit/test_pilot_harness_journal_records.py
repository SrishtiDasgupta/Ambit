from __future__ import annotations

import hashlib
from dataclasses import replace
from datetime import datetime, timezone

import pytest

from src.ambit.pilot_harness_journal import (
    PilotHarnessJournalError,
    validate_pilot_harness_journal,
)
from src.ambit.schemas.pilot_harness import (
    PilotHarnessPhase,
    PilotHarnessTransition,
    PilotHarnessTransitionValidationError,
)
from src.ambit.storage.json_pilot_harness import encode_pilot_harness_transition


RUN_ID = "pilot-harness-001"
NONCE = "a" * 64
PLAN = "b" * 64
BOOT = "11111111-2222-3333-4444-555555555555"
CONTEXT = "c" * 64
JOB_EVIDENCE = "d" * 64
STEP_EVIDENCE = "e" * 64
WORKLOAD_EVIDENCE = "1" * 64
COLLECTOR_TERMINAL_EVIDENCE = "2" * 64
RUN_OUTCOME = "3" * 64


def transition(
    phase: PilotHarnessPhase,
    sequence: int,
    previous: PilotHarnessTransition | None,
) -> PilotHarnessTransition:
    job_phase = phase not in (
        PilotHarnessPhase.STARTED,
        PilotHarnessPhase.TIMED_OUT,
    )
    verified_phase = phase not in (
        PilotHarnessPhase.STARTED,
        PilotHarnessPhase.NOT_ALLOCATED,
        PilotHarnessPhase.TIMED_OUT,
    )
    step_phase = phase in (
        PilotHarnessPhase.STEP_VERIFIED,
        PilotHarnessPhase.WORKLOAD_RELEASED,
        PilotHarnessPhase.WORKLOAD_FINISHED,
        PilotHarnessPhase.COLLECTOR_SEALED,
        PilotHarnessPhase.COMPLETED,
    )
    return PilotHarnessTransition(
        run_id=RUN_ID,
        nonce=NONCE,
        plan_sha256=PLAN,
        sequence_number=sequence,
        phase=phase,
        created_at_utc=datetime(2026, 10, 5, 12, sequence, tzinfo=timezone.utc),
        node_name="white-lion-node3",
        boot_id=BOOT,
        harness_pid=9001,
        process_start_ticks=123456,
        previous_record_sha256=None
        if previous is None
        else hashlib.sha256(encode_pilot_harness_transition(previous)).hexdigest(),
        job_id=14130 if job_phase else None,
        step_id="14130.0" if step_phase else None,
        verified_job_uid=39200065 if verified_phase else None,
        publication_fs_uid=39200065
        if phase in (
            PilotHarnessPhase.JOB_RELEASED,
            PilotHarnessPhase.WORKLOAD_RELEASED,
        )
        else None,
        collector_context_sha256=(
            previous.collector_context_sha256
            if phase in (PilotHarnessPhase.FAILED, PilotHarnessPhase.TIMED_OUT)
            and previous is not None
            else CONTEXT
            if phase in (
            PilotHarnessPhase.COLLECTOR_ACTIVE,
            PilotHarnessPhase.JOB_RELEASED,
            PilotHarnessPhase.STEP_VERIFIED,
            PilotHarnessPhase.WORKLOAD_RELEASED,
            PilotHarnessPhase.WORKLOAD_FINISHED,
            PilotHarnessPhase.COLLECTOR_SEALED,
            PilotHarnessPhase.COMPLETED,
            )
            else None
        ),
        job_verification_sha256=(
            previous.job_verification_sha256
            if phase in (PilotHarnessPhase.FAILED, PilotHarnessPhase.TIMED_OUT)
            and previous is not None
            else JOB_EVIDENCE
            if phase is not PilotHarnessPhase.STARTED
            else None
        ),
        step_verification_sha256=(
            previous.step_verification_sha256
            if phase in (PilotHarnessPhase.FAILED, PilotHarnessPhase.TIMED_OUT)
            and previous is not None
            else STEP_EVIDENCE
            if step_phase
            else None
        ),
        workload_completion_sha256=(
            previous.workload_completion_sha256
            if phase in (PilotHarnessPhase.FAILED, PilotHarnessPhase.TIMED_OUT)
            and previous is not None
            else WORKLOAD_EVIDENCE
            if phase in (
                PilotHarnessPhase.WORKLOAD_FINISHED,
                PilotHarnessPhase.COLLECTOR_SEALED,
                PilotHarnessPhase.COMPLETED,
            )
            else None
        ),
        collector_terminal_sha256=(
            previous.collector_terminal_sha256
            if phase in (PilotHarnessPhase.FAILED, PilotHarnessPhase.TIMED_OUT)
            and previous is not None
            else COLLECTOR_TERMINAL_EVIDENCE
            if phase in (
                PilotHarnessPhase.COLLECTOR_SEALED,
                PilotHarnessPhase.COMPLETED,
            )
            else None
        ),
        run_outcome_sha256=(
            previous.run_outcome_sha256
            if phase in (PilotHarnessPhase.FAILED, PilotHarnessPhase.TIMED_OUT)
            and previous is not None
            else RUN_OUTCOME
            if phase is PilotHarnessPhase.COMPLETED
            else None
        ),
        failure_code=(
            "pilot-timeout"
            if phase is PilotHarnessPhase.TIMED_OUT
            else "pilot-failure"
            if phase is PilotHarnessPhase.FAILED
            else None
        ),
        failure_evidence_sha256=(
            "f" * 64
            if phase in (PilotHarnessPhase.FAILED, PilotHarnessPhase.TIMED_OUT)
            else None
        ),
    )


def full_journal() -> tuple[PilotHarnessTransition, ...]:
    records: list[PilotHarnessTransition] = []
    for phase in (
        PilotHarnessPhase.STARTED,
        PilotHarnessPhase.JOB_VERIFIED,
        PilotHarnessPhase.COLLECTOR_ACTIVE,
        PilotHarnessPhase.JOB_RELEASED,
        PilotHarnessPhase.STEP_VERIFIED,
        PilotHarnessPhase.WORKLOAD_RELEASED,
        PilotHarnessPhase.WORKLOAD_FINISHED,
        PilotHarnessPhase.COLLECTOR_SEALED,
        PilotHarnessPhase.COMPLETED,
    ):
        records.append(transition(phase, len(records) + 1, records[-1] if records else None))
    return tuple(records)


def test_complete_and_nonallocated_paths_are_valid() -> None:
    complete = full_journal()
    assert validate_pilot_harness_journal(complete) is PilotHarnessPhase.COMPLETED

    started = transition(PilotHarnessPhase.STARTED, 1, None)
    not_allocated = transition(PilotHarnessPhase.NOT_ALLOCATED, 2, started)
    assert validate_pilot_harness_journal(
        (started, not_allocated)
    ) is PilotHarnessPhase.NOT_ALLOCATED


def test_transition_shape_requires_phase_specific_identity_and_evidence() -> None:
    records = full_journal()
    job_released = records[3]

    invalid = (
        (records[0], {"previous_record_sha256": "d" * 64}),
        (records[1], {"job_verification_sha256": None}),
        (job_released, {"publication_fs_uid": None}),
        (job_released, {"publication_fs_uid": 39200066}),
        (job_released, {"collector_context_sha256": None}),
        (records[4], {"step_id": None}),
        (records[4], {"step_verification_sha256": None}),
        (records[4], {"collector_context_sha256": None}),
        (records[6], {"workload_completion_sha256": None}),
        (records[5], {"workload_completion_sha256": WORKLOAD_EVIDENCE}),
        (records[7], {"collector_terminal_sha256": None}),
        (records[6], {"collector_terminal_sha256": COLLECTOR_TERMINAL_EVIDENCE}),
        (records[-1], {"run_outcome_sha256": None}),
        (records[-2], {"run_outcome_sha256": RUN_OUTCOME}),
        (records[-1], {"failure_code": "unexpected"}),
        (records[-1], {"failure_evidence_sha256": "f" * 64}),
    )
    for item, changes in invalid:
        with pytest.raises(PilotHarnessTransitionValidationError):
            replace(item, **changes)


def test_journal_rejects_skips_reordering_identity_changes_and_broken_hashes() -> None:
    records = full_journal()
    invalid = (
        records[1:],
        (*records[:3], *records[4:]),
        (*records[:2], replace(records[2], node_name="white-lion-node4"), *records[3:]),
        (*records[:2], replace(records[2], previous_record_sha256="d" * 64), *records[3:]),
        (*records[:2], replace(records[2], job_verification_sha256="e" * 64), *records[3:]),
        (*records[:5], replace(records[5], step_verification_sha256="f" * 64), *records[6:]),
        (*records[:7], replace(records[7], workload_completion_sha256="f" * 64), *records[8:]),
        (*records[:8], replace(records[8], collector_terminal_sha256="f" * 64)),
        (*records[:4], replace(records[4], collector_context_sha256="f" * 64), *records[5:]),
        (*records, transition(PilotHarnessPhase.FAILED, 10, records[-1])),
    )
    for journal in invalid:
        with pytest.raises(PilotHarnessJournalError):
            validate_pilot_harness_journal(tuple(journal))


def test_failure_is_terminal_but_allowed_from_each_nonterminal_phase() -> None:
    records = full_journal()
    for prefix_length in range(1, len(records)):
        prefix = records[:prefix_length]
        previous = prefix[-1]
        failed = replace(
            transition(PilotHarnessPhase.FAILED, prefix_length + 1, previous),
            job_id=previous.job_id,
            step_id=previous.step_id,
            verified_job_uid=previous.verified_job_uid,
            failure_code="injected-failure",
        )
        assert validate_pilot_harness_journal(
            (*prefix, failed)
        ) is PilotHarnessPhase.FAILED


def test_canonical_codec_is_exact_and_round_trips() -> None:
    from src.ambit.storage.json_pilot_harness import (
        PilotHarnessTransitionDecodeError,
        decode_pilot_harness_transition,
    )

    record = full_journal()[3]
    payload = encode_pilot_harness_transition(record)
    assert payload.endswith(b"\n")
    assert decode_pilot_harness_transition(payload) == record

    for changed in (
        payload[:-1],
        payload.replace(b'"job-released"', b'"job-released" '),
        payload.replace(b'"sequence_number":4', b'"sequence_number":4.0'),
    ):
        with pytest.raises(PilotHarnessTransitionDecodeError):
            decode_pilot_harness_transition(changed)


def test_harness_journal_contract_is_public() -> None:
    import src.ambit as ambit
    from src.ambit import schemas, storage

    assert schemas.PilotHarnessTransition is PilotHarnessTransition
    assert ambit.PilotHarnessPhase is PilotHarnessPhase
    assert ambit.PilotHarnessTransition is PilotHarnessTransition
    assert ambit.validate_pilot_harness_journal is validate_pilot_harness_journal
    assert storage.encode_pilot_harness_transition is encode_pilot_harness_transition
    for name in (
        "PilotHarnessPhase",
        "PilotHarnessTransition",
        "PilotHarnessJournalError",
        "validate_pilot_harness_journal",
    ):
        assert name in ambit.__all__
