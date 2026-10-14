from __future__ import annotations

import hashlib
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.ambit.schemas.slurm_normalized_snapshot import (
    SlurmExitObservation,
    SlurmJobIdentity,
    SlurmJobLocator,
)
from src.ambit.schemas.slurm_reconciliation import (
    SlurmFinalJobEvidenceKind,
    SlurmReconciliationDisposition,
    SlurmReconciliationIssueCode,
    SlurmReconciliationResult,
)
from src.ambit.schemas.slurm_reconciliation_artifacts import (
    SlurmReconciliationArtifactReference,
)
from src.ambit.schemas.slurm_reconciliation_run_report import (
    SlurmReconciliationRunReport,
)
from src.ambit.schemas.slurm_snapshot import SlurmSnapshotKind
from src.ambit.schemas.sensor_bundle import (
    SensorChannel,
    SensorTerminalDisposition,
)
from src.ambit.slurm_channel_capture_run import (
    SLURM_CHANNEL_EVIDENCE_ARTIFACT_IDS_V01,
    SlurmChannelCaptureRunError,
    adapt_slurm_reconciliation,
    build_slurm_channel_outcome,
    verify_slurm_reconciliation,
)
from src.ambit.storage.json_sensor_bundle import decode_sensor_channel_outcome
from src.ambit.storage.json_slurm_reconciliation import (
    write_slurm_reconciliation_result,
    write_slurm_reconciliation_run_report,
)


NOW = datetime(2026, 10, 14, 12, tzinfo=timezone.utc)
RUN_ID = "production-run-001"
SUCCESS = SlurmExitObservation(("SUCCESS",), 0, None, None)


def _references() -> tuple[SlurmReconciliationArtifactReference, ...]:
    kinds = (
        SlurmSnapshotKind.LIVE_JOB,
        SlurmSnapshotKind.LIVE_STEP,
        SlurmSnapshotKind.FINAL_ACCOUNTING,
        SlurmSnapshotKind.FINAL_JOB,
    )
    return tuple(
        SlurmReconciliationArtifactReference(
            source_kind=kind,
            source_snapshot_id=f"{kind.value}-snapshot",
            source_snapshot_sidecar_sha256=character * 64,
            normalization_id=f"{kind.value}-normalization",
            normalization_report_sha256=character * 64,
            observation_sha256=(
                None if kind is SlurmSnapshotKind.FINAL_JOB else "f" * 64
            ),
        )
        for kind, character in zip(kinds, "abcd")
    )


def _result(
    disposition: SlurmReconciliationDisposition = SlurmReconciliationDisposition.CONSISTENT,
) -> SlurmReconciliationResult:
    issues = ()
    if disposition is SlurmReconciliationDisposition.INCOMPLETE:
        issues = (SlurmReconciliationIssueCode.FINAL_ACCOUNTING_MISSING,)
    elif disposition is SlurmReconciliationDisposition.CONFLICT:
        issues = (SlurmReconciliationIssueCode.NODE_CONFLICT,)
    return SlurmReconciliationResult(
        run_id=RUN_ID,
        disposition=disposition,
        job_identity=SlurmJobIdentity(SlurmJobLocator("white-lion", 14149), 1791970000),
        explicit_step_id="14149.0",
        node_names=("white-lion-node3",),
        authoritative_job_exit=SUCCESS,
        authoritative_step_exit=SUCCESS,
        final_job_evidence=SlurmFinalJobEvidenceKind.EXPLICIT_EMPTY,
        source_snapshot_ids=tuple(item.source_snapshot_id for item in _references()),
        issue_codes=issues,
    )


def _write_source(
    root: Path, result: SlurmReconciliationResult
) -> SlurmReconciliationRunReport:
    root.mkdir(mode=0o700)
    result_path = root / "reconciliation.json"
    write_slurm_reconciliation_result(result_path, result)
    report = SlurmReconciliationRunReport(
        reconciliation_id="slurm-reconciliation-001",
        run_id=RUN_ID,
        explicit_step_component="0",
        reconciler_identifier="ambit-slurm-reconciler",
        reconciler_version="0.1",
        started_at_utc=NOW,
        finished_at_utc=NOW + timedelta(seconds=1),
        input_references=_references(),
        reconciliation_result_relative_path="reconciliation.json",
        reconciliation_result_sha256=hashlib.sha256(
            result_path.read_bytes()
        ).hexdigest(),
        reconciliation_result_size_bytes=result_path.stat().st_size,
        result_disposition=result.disposition,
    )
    write_slurm_reconciliation_run_report(root / "reconciliation-report.json", report)
    return report


def test_consistent_reconciliation_becomes_collected_common_channel() -> None:
    result = _result()
    report = SlurmReconciliationRunReport(
        reconciliation_id="slurm-reconciliation-001",
        run_id=RUN_ID,
        explicit_step_component="0",
        reconciler_identifier="ambit-slurm-reconciler",
        reconciler_version="0.1",
        started_at_utc=NOW,
        finished_at_utc=NOW,
        input_references=_references(),
        reconciliation_result_relative_path="reconciliation.json",
        reconciliation_result_sha256="e" * 64,
        reconciliation_result_size_bytes=1,
        result_disposition=result.disposition,
    )

    outcome = build_slurm_channel_outcome(result, report)

    assert outcome.channel is SensorChannel.SLURM
    assert outcome.disposition is SensorTerminalDisposition.COLLECTED
    assert outcome.evidence_artifact_ids == SLURM_CHANNEL_EVIDENCE_ARTIFACT_IDS_V01
    assert outcome.observed_records == 4
    assert outcome.lost_records == 0
    assert outcome.reason_code is None


@pytest.mark.parametrize(
    ("disposition", "terminal", "reason"),
    (
        (
            SlurmReconciliationDisposition.INCOMPLETE,
            SensorTerminalDisposition.UNAVAILABLE,
            "slurm-reconciliation-incomplete",
        ),
        (
            SlurmReconciliationDisposition.CONFLICT,
            SensorTerminalDisposition.FAILED,
            "slurm-reconciliation-conflict",
        ),
    ),
)
def test_nonconsistent_reconciliation_stays_explicit(
    disposition: SlurmReconciliationDisposition,
    terminal: SensorTerminalDisposition,
    reason: str,
) -> None:
    result = _result(disposition)
    source_report = SlurmReconciliationRunReport(
        reconciliation_id="slurm-reconciliation-001",
        run_id=RUN_ID,
        explicit_step_component="0",
        reconciler_identifier="ambit-slurm-reconciler",
        reconciler_version="0.1",
        started_at_utc=NOW,
        finished_at_utc=NOW,
        input_references=_references(),
        reconciliation_result_relative_path="reconciliation.json",
        reconciliation_result_sha256="e" * 64,
        reconciliation_result_size_bytes=1,
        result_disposition=disposition,
    )

    outcome = build_slurm_channel_outcome(result, source_report)

    assert outcome.disposition is terminal
    assert outcome.observed_records is None
    assert outcome.lost_records is None
    assert outcome.reason_code == reason


def test_adapter_verifies_source_bytes_and_writes_separate_outcome(tmp_path: Path) -> None:
    source = tmp_path / "source"
    _write_source(source, _result())
    destination = tmp_path / "channel-outcome.json"

    outcome = adapt_slurm_reconciliation(source, destination)

    assert decode_sensor_channel_outcome(destination.read_bytes()) == outcome
    assert set(path.name for path in source.iterdir()) == {
        "reconciliation-report.json",
        "reconciliation.json",
    }


def test_verifier_returns_digest_bound_source_without_writing(tmp_path: Path) -> None:
    source = tmp_path / "source"
    report = _write_source(source, _result())

    verified = verify_slurm_reconciliation(source)

    assert verified.result == _result()
    assert verified.report == report
    assert verified.outcome.disposition is SensorTerminalDisposition.COLLECTED
    assert verified.result_sha256 == hashlib.sha256(
        (source / "reconciliation.json").read_bytes()
    ).hexdigest()
    assert verified.report_sha256 == hashlib.sha256(
        (source / "reconciliation-report.json").read_bytes()
    ).hexdigest()
    assert set(path.name for path in source.iterdir()) == {
        "reconciliation-report.json",
        "reconciliation.json",
    }


def test_adapter_rejects_result_tampering_and_never_publishes(tmp_path: Path) -> None:
    source = tmp_path / "source"
    _write_source(source, _result())
    with (source / "reconciliation.json").open("ab") as stream:
        stream.write(b" ")
    destination = tmp_path / "channel-outcome.json"

    with pytest.raises(SlurmChannelCaptureRunError, match="digest or size"):
        adapt_slurm_reconciliation(source, destination)

    assert not destination.exists()


def test_adapter_rejects_report_identity_or_source_order(tmp_path: Path) -> None:
    source = tmp_path / "source"
    report = _write_source(source, _result())
    wrong = replace(
        report,
        reconciler_version="0.2",
    )
    (source / "reconciliation-report.json").unlink()
    write_slurm_reconciliation_run_report(source / "reconciliation-report.json", wrong)

    with pytest.raises(SlurmChannelCaptureRunError, match="reconciler identity"):
        adapt_slurm_reconciliation(source, tmp_path / "outcome.json")


def test_consistent_result_requires_observation_digests_for_observed_sources() -> None:
    result = _result()
    references = list(_references())
    references[0] = replace(references[0], observation_sha256=None)
    report = SlurmReconciliationRunReport(
        reconciliation_id="slurm-reconciliation-001",
        run_id=RUN_ID,
        explicit_step_component="0",
        reconciler_identifier="ambit-slurm-reconciler",
        reconciler_version="0.1",
        started_at_utc=NOW,
        finished_at_utc=NOW,
        input_references=tuple(references),
        reconciliation_result_relative_path="reconciliation.json",
        reconciliation_result_sha256="e" * 64,
        reconciliation_result_size_bytes=1,
        result_disposition=result.disposition,
    )

    with pytest.raises(SlurmChannelCaptureRunError, match="observation bindings"):
        build_slurm_channel_outcome(result, report)


def test_adapter_rejects_symlinked_source(tmp_path: Path) -> None:
    source = tmp_path / "source"
    _write_source(source, _result())
    real = source / "reconciliation.json"
    moved = source / "real.json"
    real.rename(moved)
    real.symlink_to(moved.name)

    with pytest.raises(SlurmChannelCaptureRunError, match="regular non-symlink"):
        adapt_slurm_reconciliation(source, tmp_path / "outcome.json")
