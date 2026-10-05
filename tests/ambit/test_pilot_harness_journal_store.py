from __future__ import annotations

import hashlib
import os
import stat
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest

import src.ambit.storage.pilot_harness_journal_store as store_module
from src.ambit.schemas.pilot_harness import PilotHarnessPhase, PilotHarnessTransition
from src.ambit.storage.json_pilot_harness import encode_pilot_harness_transition
from src.ambit.storage.pilot_harness_journal_store import (
    PilotHarnessJournalAlreadyExistsError,
    PilotHarnessJournalStoreError,
    append_pilot_harness_transition,
    read_pilot_harness_journal,
)


RUN_ID = "pilot-harness-store-001"
NONCE = "a" * 64
PLAN = "b" * 64
JOB_EVIDENCE = "d" * 64
BOOT = "11111111-2222-3333-4444-555555555555"


def started() -> PilotHarnessTransition:
    return PilotHarnessTransition(
        run_id=RUN_ID,
        nonce=NONCE,
        plan_sha256=PLAN,
        sequence_number=1,
        phase=PilotHarnessPhase.STARTED,
        created_at_utc=datetime(2026, 10, 5, 13, 0, tzinfo=timezone.utc),
        node_name="white-lion-node3",
        boot_id=BOOT,
        harness_pid=9001,
        process_start_ticks=123456,
        previous_record_sha256=None,
    )


def job_verified(previous: PilotHarnessTransition) -> PilotHarnessTransition:
    return PilotHarnessTransition(
        run_id=RUN_ID,
        nonce=NONCE,
        plan_sha256=PLAN,
        sequence_number=2,
        phase=PilotHarnessPhase.JOB_VERIFIED,
        created_at_utc=datetime(2026, 10, 5, 13, 1, tzinfo=timezone.utc),
        node_name="white-lion-node3",
        boot_id=BOOT,
        harness_pid=9001,
        process_start_ticks=123456,
        previous_record_sha256=hashlib.sha256(
            encode_pilot_harness_transition(previous)
        ).hexdigest(),
        job_id=14130,
        verified_job_uid=39200065,
        job_verification_sha256=JOB_EVIDENCE,
    )


def private_root(tmp_path: Path) -> Path:
    root = tmp_path / "journal"
    root.mkdir(mode=0o700)
    return root


def test_append_uses_frozen_names_private_modes_and_round_trips(tmp_path: Path) -> None:
    root = private_root(tmp_path)
    first = started()
    second = job_verified(first)

    first_path = append_pilot_harness_transition(root, first)
    second_path = append_pilot_harness_transition(root, second)

    assert first_path.name == "000001-started.json"
    assert second_path.name == "000002-job-verified.json"
    assert stat.S_IMODE(first_path.stat().st_mode) == 0o600
    assert stat.S_IMODE(second_path.stat().st_mode) == 0o600
    assert read_pilot_harness_journal(root) == (first, second)
    assert not list(root.glob("*.partial"))


def test_append_validates_sequence_chain_and_identity_before_writing(
    tmp_path: Path,
) -> None:
    root = private_root(tmp_path)
    first = started()
    append_pilot_harness_transition(root, first)

    invalid = (
        replace(job_verified(first), sequence_number=3),
        replace(job_verified(first), previous_record_sha256="d" * 64),
        replace(job_verified(first), node_name="white-lion-node4"),
    )
    for record in invalid:
        with pytest.raises(PilotHarnessJournalStoreError):
            append_pilot_harness_transition(root, record)
    assert [path.name for path in root.iterdir()] == ["000001-started.json"]


def test_existing_transition_is_never_replaced(tmp_path: Path) -> None:
    root = private_root(tmp_path)
    record = started()
    path = append_pilot_harness_transition(root, record)
    original = path.read_bytes()

    with pytest.raises(PilotHarnessJournalAlreadyExistsError):
        append_pilot_harness_transition(root, record)
    assert path.read_bytes() == original


def test_link_failure_retains_complete_private_partial(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = private_root(tmp_path)
    record = started()

    def fail_link(source: Path, destination: Path) -> None:
        raise OSError("injected link failure")

    monkeypatch.setattr(store_module.os, "link", fail_link)
    with pytest.raises(PilotHarnessJournalStoreError, match="partial retained"):
        append_pilot_harness_transition(root, record)

    partials = list(root.glob(".*.partial"))
    assert len(partials) == 1
    assert partials[0].read_bytes() == encode_pilot_harness_transition(record)
    assert stat.S_IMODE(partials[0].stat().st_mode) == 0o600


def test_reader_ignores_partials_but_rejects_unknown_gap_or_unsafe_final(
    tmp_path: Path,
) -> None:
    root = private_root(tmp_path)
    first = started()
    path = append_pilot_harness_transition(root, first)
    (root / ".diagnostic.partial").write_bytes(b"retained")
    os.chmod(root / ".diagnostic.partial", 0o600)
    assert read_pilot_harness_journal(root) == (first,)

    (root / "unexpected.json").write_text("{}\n", encoding="utf-8")
    with pytest.raises(PilotHarnessJournalStoreError):
        read_pilot_harness_journal(root)
    (root / "unexpected.json").unlink()

    path.chmod(0o644)
    with pytest.raises(PilotHarnessJournalStoreError):
        read_pilot_harness_journal(root)


def test_store_rejects_symlink_or_permissive_roots_and_symlinked_records(
    tmp_path: Path,
) -> None:
    real = private_root(tmp_path)
    linked = tmp_path / "linked"
    linked.symlink_to(real, target_is_directory=True)
    with pytest.raises(PilotHarnessJournalStoreError):
        append_pilot_harness_transition(linked, started())

    real.chmod(0o755)
    with pytest.raises(PilotHarnessJournalStoreError):
        append_pilot_harness_transition(real, started())
    real.chmod(0o700)

    outside = tmp_path / "outside.json"
    outside.write_text("{}\n", encoding="utf-8")
    (real / "000001-started.json").symlink_to(outside)
    with pytest.raises(PilotHarnessJournalStoreError):
        read_pilot_harness_journal(real)


def test_storage_contract_is_public() -> None:
    from src.ambit import storage

    assert storage.append_pilot_harness_transition is append_pilot_harness_transition
    assert storage.read_pilot_harness_journal is read_pilot_harness_journal
    assert "append_pilot_harness_transition" in storage.__all__
    assert "read_pilot_harness_journal" in storage.__all__
