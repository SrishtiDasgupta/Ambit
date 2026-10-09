from __future__ import annotations

import hashlib
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.pilot_harness_outcome import (
    PILOT_HARNESS_OUTCOME_SCHEMA_V01,
    PilotHarnessOutcome,
    encode_pilot_harness_outcome,
)
from src.ambit.pilot_portable_journal import (
    PilotPortableJournalError,
    verify_pilot_portable_journal,
)
from src.ambit.storage.json_pilot_harness import encode_pilot_harness_transition
from tests.ambit.test_pilot_harness_journal_records import full_journal


def _fixture(tmp_path: Path):
    root = tmp_path / "pilot"
    journal = root / "journal"
    journal.mkdir(parents=True)
    source = full_journal()
    sealed = source[-2]
    provisional = PilotHarnessOutcome(
        run_id=sealed.run_id,
        nonce=sealed.nonce,
        deployment_plan_sha256=sealed.plan_sha256,
        collector_sealed_transition_sha256=hashlib.sha256(
            encode_pilot_harness_transition(sealed)
        ).hexdigest(),
        job_id=sealed.job_id,
        step_id=sealed.step_id,
        node_name=sealed.node_name,
        job_verification_sha256=sealed.job_verification_sha256,
        collector_context_sha256=sealed.collector_context_sha256,
        step_verification_sha256=sealed.step_verification_sha256,
        workload_completion_sha256=sealed.workload_completion_sha256,
        collector_terminal_sha256=sealed.collector_terminal_sha256,
        completed_at_utc=source[-1].created_at_utc,
        schema_version=PILOT_HARNESS_OUTCOME_SCHEMA_V01,
    )
    outcome_payload = encode_pilot_harness_outcome(provisional)
    outcome_sha256 = hashlib.sha256(outcome_payload).hexdigest()
    completed = replace(source[-1], run_outcome_sha256=outcome_sha256)
    records = (*source[:-1], completed)
    for record in records:
        (journal / f"{record.sequence_number:06d}-{record.phase.value}.json").write_bytes(
            encode_pilot_harness_transition(record)
        )
    return root, provisional, outcome_sha256, records


def test_portable_journal_verifies_complete_chain_and_outcome_binding(
    tmp_path: Path,
) -> None:
    root, outcome, outcome_sha256, records = _fixture(tmp_path)

    verified = verify_pilot_portable_journal(
        root, outcome, run_outcome_sha256=outcome_sha256
    )

    assert verified.records == records
    assert verified.collector_sealed_transition_sha256 == (
        outcome.collector_sealed_transition_sha256
    )


@pytest.mark.parametrize("mutation", ("gap", "unknown", "symlink", "record"))
def test_portable_journal_rejects_unsafe_or_changed_topology(
    tmp_path: Path, mutation: str
) -> None:
    root, outcome, outcome_sha256, _ = _fixture(tmp_path)
    journal = root / "journal"
    if mutation == "gap":
        (journal / "000003-collector-active.json").unlink()
    elif mutation == "unknown":
        (journal / "README").write_text("not evidence")
    elif mutation == "symlink":
        path = journal / "000001-started.json"
        payload = path.read_bytes()
        path.unlink()
        target = root / "outside.json"
        target.write_bytes(payload)
        path.symlink_to(target)
    else:
        path = journal / "000004-job-released.json"
        path.write_bytes(path.read_bytes().replace(b'"job_id":14130', b'"job_id":14131'))

    with pytest.raises(PilotPortableJournalError):
        verify_pilot_portable_journal(
            root, outcome, run_outcome_sha256=outcome_sha256
        )


def test_portable_journal_rejects_an_outcome_digest_substitution(
    tmp_path: Path,
) -> None:
    root, outcome, _, _ = _fixture(tmp_path)

    with pytest.raises(PilotPortableJournalError, match="bound"):
        verify_pilot_portable_journal(root, outcome, run_outcome_sha256="9" * 64)


def test_portable_journal_verifier_is_public() -> None:
    import src.ambit as ambit

    assert "verify_pilot_portable_journal" in ambit.__all__
