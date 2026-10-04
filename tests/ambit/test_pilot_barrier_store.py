from __future__ import annotations

import os
import stat
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.schemas.pilot_barrier import (
    BarrierRecordType,
    BarrierSubjectIdentity,
    BarrierWriterIdentity,
    BarrierWriterRole,
    PilotBarrierRecord,
)
from src.ambit.storage.json_pilot_barrier import encode_pilot_barrier_record
from src.ambit.storage.pilot_barrier_store import (
    PILOT_BARRIER_FILENAMES_V01,
    PilotBarrierAlreadyExistsError,
    PilotBarrierRecordMismatchError,
    PilotBarrierStoreError,
    publish_pilot_barrier_record,
    read_pilot_barrier_record,
)


RUN_ID = "pilot-csv-summary-direct-001"
NONCE = "0123456789abcdef" * 4


def coordination_directory(tmp_path: Path) -> Path:
    path = tmp_path / "coordination"
    path.mkdir(mode=0o700)
    return path


def job_ready() -> PilotBarrierRecord:
    return PilotBarrierRecord(
        run_id=RUN_ID,
        nonce=NONCE,
        record_type=BarrierRecordType.JOB_READY,
        created_at_utc=datetime(2026, 10, 4, 20, 30, tzinfo=timezone.utc),
        writer=BarrierWriterIdentity(
            role=BarrierWriterRole.BATCH_GATE,
            host_name="white-lion-node3",
            boot_id="292742ba-1227-4ef5-972e-12856c2032cd",
            pid=4242,
            process_start_ticks=112233,
        ),
        subject=BarrierSubjectIdentity(
            cluster_name="white-lion",
            job_id=14125,
            step_id=None,
            node_name="white-lion-node3",
            boot_id="292742ba-1227-4ef5-972e-12856c2032cd",
            pid=4242,
            process_start_ticks=112233,
            cgroup_path="/system.slice/slurmstepd.scope/job_14125",
            cgroup_id=98700,
        ),
    )


def test_publication_uses_fixed_name_exact_bytes_and_private_mode(
    tmp_path: Path,
) -> None:
    root = coordination_directory(tmp_path)
    value = job_ready()

    published = publish_pilot_barrier_record(root, value)

    assert published == root / "job-ready.json"
    assert published.read_bytes() == encode_pilot_barrier_record(value)
    assert stat.S_IMODE(published.stat().st_mode) == 0o600
    assert list(root.glob("*.partial")) == []


def test_all_record_types_have_distinct_frozen_filenames() -> None:
    assert PILOT_BARRIER_FILENAMES_V01 == {
        BarrierRecordType.JOB_READY: "job-ready.json",
        BarrierRecordType.JOB_RELEASE: "job-release.json",
        BarrierRecordType.STEP_READY: "step-ready.json",
        BarrierRecordType.WORKLOAD_RELEASE: "workload-release.json",
    }
    assert len(set(PILOT_BARRIER_FILENAMES_V01.values())) == 4


def test_existing_final_record_is_never_replaced(tmp_path: Path) -> None:
    root = coordination_directory(tmp_path)
    original = job_ready()
    final = publish_pilot_barrier_record(root, original)
    original_bytes = final.read_bytes()

    with pytest.raises(PilotBarrierAlreadyExistsError):
        publish_pilot_barrier_record(
            root,
            replace(original, created_at_utc=datetime.now(timezone.utc)),
        )

    assert final.read_bytes() == original_bytes
    assert list(root.glob("*.partial")) == []


def test_link_failure_retains_complete_partial_evidence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = coordination_directory(tmp_path)
    value = job_ready()

    def fail_link(source: object, destination: object) -> None:
        raise OSError("injected publication failure")

    monkeypatch.setattr(os, "link", fail_link)

    with pytest.raises(PilotBarrierStoreError):
        publish_pilot_barrier_record(root, value)

    assert not (root / "job-ready.json").exists()
    partials = list(root.glob(".job-ready.*.partial"))
    assert len(partials) == 1
    assert partials[0].read_bytes() == encode_pilot_barrier_record(value)
    assert stat.S_IMODE(partials[0].stat().st_mode) == 0o600


def test_reader_requires_exact_type_run_and_nonce(tmp_path: Path) -> None:
    root = coordination_directory(tmp_path)
    value = job_ready()
    publish_pilot_barrier_record(root, value)

    loaded = read_pilot_barrier_record(
        root,
        expected_type=BarrierRecordType.JOB_READY,
        expected_run_id=RUN_ID,
        expected_nonce=NONCE,
    )
    assert loaded == value

    (root / "step-ready.json").write_bytes(encode_pilot_barrier_record(value))
    os.chmod(root / "step-ready.json", 0o600)
    mismatches = (
        (BarrierRecordType.STEP_READY, RUN_ID, NONCE),
        (BarrierRecordType.JOB_READY, "other-run", NONCE),
        (BarrierRecordType.JOB_READY, RUN_ID, "f" * 64),
    )
    for record_type, run_id, nonce in mismatches:
        with pytest.raises(PilotBarrierRecordMismatchError):
            read_pilot_barrier_record(
                root,
                expected_type=record_type,
                expected_run_id=run_id,
                expected_nonce=nonce,
            )


def test_reader_rejects_symlink_noncanonical_and_non_private_record(
    tmp_path: Path,
) -> None:
    root = coordination_directory(tmp_path)
    payload = encode_pilot_barrier_record(job_ready())
    outside = tmp_path / "outside.json"
    outside.write_bytes(payload)
    (root / "job-ready.json").symlink_to(outside)

    with pytest.raises(PilotBarrierStoreError):
        read_pilot_barrier_record(
            root,
            expected_type=BarrierRecordType.JOB_READY,
            expected_run_id=RUN_ID,
            expected_nonce=NONCE,
        )

    (root / "job-ready.json").unlink()
    (root / "job-ready.json").write_bytes(payload.replace(b'":', b'": ', 1))
    os.chmod(root / "job-ready.json", 0o600)
    with pytest.raises(PilotBarrierStoreError):
        read_pilot_barrier_record(
            root,
            expected_type=BarrierRecordType.JOB_READY,
            expected_run_id=RUN_ID,
            expected_nonce=NONCE,
        )

    (root / "job-ready.json").write_bytes(payload)
    os.chmod(root / "job-ready.json", 0o644)
    with pytest.raises(PilotBarrierStoreError):
        read_pilot_barrier_record(
            root,
            expected_type=BarrierRecordType.JOB_READY,
            expected_run_id=RUN_ID,
            expected_nonce=NONCE,
        )


def test_store_refuses_missing_or_symlinked_coordination_directory(
    tmp_path: Path,
) -> None:
    missing = tmp_path / "missing"
    real = coordination_directory(tmp_path)
    linked = tmp_path / "linked"
    linked.symlink_to(real, target_is_directory=True)

    for root in (missing, linked):
        with pytest.raises(PilotBarrierStoreError):
            publish_pilot_barrier_record(root, job_ready())


def test_public_storage_package_exports_barrier_store() -> None:
    from src.ambit import storage

    assert storage.publish_pilot_barrier_record is publish_pilot_barrier_record
    assert storage.read_pilot_barrier_record is read_pilot_barrier_record
    assert storage.PILOT_BARRIER_FILENAMES_V01 is PILOT_BARRIER_FILENAMES_V01
