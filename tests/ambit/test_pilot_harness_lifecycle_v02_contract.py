from __future__ import annotations

import hashlib
import json
from dataclasses import replace

import pytest

from src.ambit.pilot_harness_outcome import (
    PILOT_HARNESS_OUTCOME_SCHEMA_V01,
    PILOT_HARNESS_OUTCOME_SCHEMA_V02,
    PilotHarnessOutcomeError,
    build_pilot_harness_outcome,
    decode_pilot_harness_outcome,
    encode_pilot_harness_outcome,
)
from src.ambit.pilot_harness_journal import (
    PilotHarnessJournalError,
    validate_pilot_harness_journal,
)
from src.ambit.schemas.pilot_harness import (
    PILOT_HARNESS_TRANSITION_SCHEMA_V01,
    PILOT_HARNESS_TRANSITION_SCHEMA_V02,
    PilotHarnessPhase,
    PilotHarnessTransition,
    PilotHarnessTransitionValidationError,
)
from src.ambit.storage.json_pilot_harness import (
    decode_pilot_harness_transition,
    encode_pilot_harness_transition,
)
from tests.ambit.test_pilot_harness_journal_records import full_journal
from tests.ambit.test_pilot_harness_finalization import NOW, plan, sealed


INVOCATION_EVIDENCE = "4" * 64


def _chain(
    previous: PilotHarnessTransition,
    phase: PilotHarnessPhase,
    **changes: object,
) -> PilotHarnessTransition:
    defaults: dict[str, object] = {
        "schema_version": PILOT_HARNESS_TRANSITION_SCHEMA_V02,
        "sequence_number": previous.sequence_number + 1,
        "phase": phase,
        "previous_record_sha256": hashlib.sha256(
            encode_pilot_harness_transition(previous)
        ).hexdigest(),
        "publication_fs_uid": None,
        "invocation_evidence_sha256": previous.invocation_evidence_sha256,
    }
    defaults.update(changes)
    return replace(previous, **defaults)


def v02_journal() -> tuple[PilotHarnessTransition, ...]:
    v01 = full_journal()
    records = [
        replace(v01[0], schema_version=PILOT_HARNESS_TRANSITION_SCHEMA_V02)
    ]
    for source in v01[1:6]:
        records.append(
            replace(
                source,
                schema_version=PILOT_HARNESS_TRANSITION_SCHEMA_V02,
                previous_record_sha256=hashlib.sha256(
                    encode_pilot_harness_transition(records[-1])
                ).hexdigest(),
            )
        )
    records.append(
        _chain(
            records[-1],
            PilotHarnessPhase.INVOCATION_QUALIFIED,
            invocation_evidence_sha256=INVOCATION_EVIDENCE,
        )
    )
    records.append(
        _chain(
            records[-1],
            PilotHarnessPhase.WORKLOAD_FINISHED,
            workload_completion_sha256="1" * 64,
        )
    )
    records.append(
        _chain(
            records[-1],
            PilotHarnessPhase.COLLECTOR_SEALED,
            collector_terminal_sha256="2" * 64,
        )
    )
    records.append(
        _chain(
            records[-1],
            PilotHarnessPhase.COMPLETED,
            run_outcome_sha256="3" * 64,
        )
    )
    return tuple(records)


def test_v01_wire_bytes_do_not_gain_v02_field() -> None:
    record = full_journal()[5]
    payload = encode_pilot_harness_transition(record)
    decoded = json.loads(payload)

    assert record.schema_version == PILOT_HARNESS_TRANSITION_SCHEMA_V01
    assert "invocation_evidence_sha256" not in decoded
    assert decode_pilot_harness_transition(payload) == record


def test_v01_rejects_v02_phase_and_digest() -> None:
    released = full_journal()[5]
    with pytest.raises(PilotHarnessTransitionValidationError):
        replace(released, invocation_evidence_sha256=INVOCATION_EVIDENCE)
    with pytest.raises(PilotHarnessTransitionValidationError):
        replace(released, phase=PilotHarnessPhase.INVOCATION_QUALIFIED)


def test_v02_requires_invocation_digest_from_qualification_onward() -> None:
    records = v02_journal()

    assert validate_pilot_harness_journal(records) is PilotHarnessPhase.COMPLETED
    qualified = records[6]
    assert qualified.phase is PilotHarnessPhase.INVOCATION_QUALIFIED
    assert qualified.invocation_evidence_sha256 == INVOCATION_EVIDENCE
    assert (
        decode_pilot_harness_transition(
            encode_pilot_harness_transition(qualified)
        )
        == qualified
    )
    with pytest.raises(PilotHarnessTransitionValidationError):
        replace(qualified, invocation_evidence_sha256=None)


def test_v02_journal_rejects_skipped_or_changed_invocation_evidence() -> None:
    records = v02_journal()

    skipped = (*records[:6], *records[7:])
    with pytest.raises(PilotHarnessJournalError):
        validate_pilot_harness_journal(skipped)

    changed = replace(records[7], invocation_evidence_sha256="5" * 64)
    changed = replace(
        changed,
        previous_record_sha256=hashlib.sha256(
            encode_pilot_harness_transition(records[6])
        ).hexdigest(),
    )
    with pytest.raises(PilotHarnessJournalError, match="invocation"):
        validate_pilot_harness_journal((*records[:7], changed))


def test_journal_rejects_schema_change_mid_chain() -> None:
    records = v02_journal()
    with pytest.raises(PilotHarnessJournalError, match="schema"):
        validate_pilot_harness_journal(
            (records[0], replace(full_journal()[1], previous_record_sha256=hashlib.sha256(
                encode_pilot_harness_transition(records[0])
            ).hexdigest()))
        )


def test_v01_outcome_wire_bytes_do_not_gain_v02_field(tmp_path) -> None:
    p = plan(tmp_path)
    outcome = build_pilot_harness_outcome(p, sealed(p), NOW)
    payload = encode_pilot_harness_outcome(outcome)

    assert outcome.schema_version == PILOT_HARNESS_OUTCOME_SCHEMA_V01
    assert "invocation_evidence_sha256" not in json.loads(payload)
    assert decode_pilot_harness_outcome(payload) == outcome


def test_v02_outcome_repeats_exact_invocation_evidence(tmp_path) -> None:
    p = plan(tmp_path)
    transition = replace(
        sealed(p),
        schema_version=PILOT_HARNESS_TRANSITION_SCHEMA_V02,
        invocation_evidence_sha256=INVOCATION_EVIDENCE,
    )
    outcome = build_pilot_harness_outcome(p, transition, NOW)
    payload = encode_pilot_harness_outcome(outcome)

    assert outcome.schema_version == PILOT_HARNESS_OUTCOME_SCHEMA_V02
    assert outcome.invocation_evidence_sha256 == INVOCATION_EVIDENCE
    assert json.loads(payload)["invocation_evidence_sha256"] == INVOCATION_EVIDENCE
    assert decode_pilot_harness_outcome(payload) == outcome
    with pytest.raises(PilotHarnessOutcomeError):
        replace(outcome, invocation_evidence_sha256=None)
