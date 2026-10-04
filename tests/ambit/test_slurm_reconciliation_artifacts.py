from __future__ import annotations

import hashlib
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.ambit.schemas.slurm_normalization_report import (
    SlurmNormalizationDisposition,
    SlurmNormalizationReport,
)
from src.ambit.schemas.slurm_normalized_snapshot import (
    SlurmExitObservation,
    SlurmJobIdentity,
    SlurmJobLocator,
    SlurmJobObservation,
    SlurmNormalizedSnapshot,
    SlurmStepKind,
    SlurmStepObservation,
)
from src.ambit.schemas.slurm_reconciliation import (
    SlurmFinalJobEvidenceKind,
    SlurmReconciliationDisposition,
    SlurmReconciliationIssueCode,
)
from src.ambit.schemas.slurm_reconciliation_run_report import (
    SlurmReconciliationRunReport,
)
from src.ambit.schemas.slurm_snapshot import (
    SlurmCommandStatus,
    SlurmPayloadDisposition,
    SlurmSnapshotKind,
    SlurmSnapshotResult,
)
from src.ambit.slurm_reconciliation_artifacts import (
    SlurmReconciliationArtifactError,
    SlurmReconciliationArtifactFailure,
    load_slurm_reconciliation_artifacts,
    reconcile_slurm_artifacts,
)
from src.ambit.slurm_reconciliation_run import run_slurm_reconciliation
from src.ambit.storage.json_run_artifacts import sha256_file
from src.ambit.storage.json_slurm_normalization import (
    write_slurm_normalization_report,
    write_slurm_normalized_snapshot,
)
from src.ambit.storage.json_slurm_snapshot import write_slurm_snapshot_result
from src.ambit.storage.json_slurm_reconciliation import (
    SlurmReconciliationDecodeError,
    read_slurm_reconciliation_result,
    read_slurm_reconciliation_run_report,
    write_slurm_reconciliation_run_report,
)


NOW = datetime(2026, 10, 4, 14, tzinfo=timezone.utc)
RUN_ID = "identity-pilot-001"
SUCCESS = SlurmExitObservation(("SUCCESS",), 0, None, None)


def digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def job(
    states: tuple[str, ...],
    *,
    exit_observation: SlurmExitObservation | None = None,
) -> SlurmJobObservation:
    return SlurmJobObservation(
        identity=SlurmJobIdentity(
            SlurmJobLocator("white-lion", 14121), 1791108470
        ),
        name="ambit-identity-pilot",
        native_states=states,
        partition="batch",
        node_expression="white-lion-node3",
        batch_host="white-lion-node3",
        declared_node_count=1,
        task_count=1,
        cpu_count=1,
        start_time_epoch_seconds=1791108471,
        exit_observation=exit_observation,
    )


def step(
    component: str,
    states: tuple[str, ...],
    *,
    exit_observation: SlurmExitObservation | None = None,
) -> SlurmStepObservation:
    final = states == ("COMPLETED",)
    return SlurmStepObservation(
        parent_job_locator=SlurmJobLocator("white-lion", 14121),
        step_id=f"14121.{component}",
        step_component=component,
        step_kind=(
            SlurmStepKind.BATCH if component == "batch" else SlurmStepKind.NUMERIC
        ),
        name="batch" if component == "batch" else "sh",
        native_states=states,
        partition=None if component == "batch" else "batch",
        node_expression="white-lion-node3",
        node_names=("white-lion-node3",) if final else (),
        task_count=1,
        cpu_count=None if component == "batch" else 1,
        start_time_epoch_seconds=1791108471,
        exit_observation=exit_observation,
        reported_srun_locator=None,
    )


def observation(kind: SlurmSnapshotKind, snapshot_id: str) -> SlurmNormalizedSnapshot:
    if kind is SlurmSnapshotKind.LIVE_STEP:
        observed_job = None
        steps = (step("0", ("RUNNING",)),)
    elif kind is SlurmSnapshotKind.FINAL_ACCOUNTING:
        observed_job = job(("COMPLETED",), exit_observation=SUCCESS)
        steps = (
            step("batch", ("COMPLETED",), exit_observation=SUCCESS),
            step("0", ("COMPLETED",), exit_observation=SUCCESS),
        )
    else:
        observed_job = job(
            ("COMPLETED",)
            if kind is SlurmSnapshotKind.FINAL_JOB
            else ("RUNNING",)
        )
        steps = ()
    return SlurmNormalizedSnapshot(
        snapshot_id=snapshot_id,
        run_id=RUN_ID,
        source_kind=kind,
        source_stdout_sha256=digest(f"{kind.value}\n".encode()),
        normalized_at_utc=NOW,
        slurm_release="25.05.3",
        data_parser="data_parser/v0.0.43",
        job=observed_job,
        steps=steps,
        warnings=(),
    )


def make_pair(
    root: Path,
    kind: SlurmSnapshotKind,
    *,
    disposition: SlurmPayloadDisposition = SlurmPayloadDisposition.MATCHED,
) -> tuple[Path, Path]:
    snapshot_id = f"{kind.value}-snapshot"
    normalization_id = f"{kind.value}-normalization"
    raw = root / "raw" / snapshot_id
    normalized = root / "derived" / normalization_id
    raw.mkdir(parents=True)
    normalized.mkdir(parents=True)
    stdout = f"{kind.value}\n".encode()
    stderr = b""
    (raw / "stdout.json").write_bytes(stdout)
    (raw / "stderr.txt").write_bytes(stderr)
    if disposition is SlurmPayloadDisposition.MATCHED:
        record_count = match_count = 1
    elif disposition is SlurmPayloadDisposition.EMPTY:
        record_count = match_count = 0
    else:
        record_count = match_count = 2
    sidecar = SlurmSnapshotResult(
        snapshot_id=snapshot_id,
        run_id=RUN_ID,
        kind=kind,
        cluster_name="white-lion",
        job_id=14121,
        step_id="0" if kind is SlurmSnapshotKind.LIVE_STEP else None,
        command_argv=("/usr/bin/scontrol", "--json"),
        timeout_seconds=10,
        slurm_version="slurm 25.05.3",
        collector_host="white-lion-login",
        started_at_utc=NOW,
        finished_at_utc=NOW + timedelta(microseconds=1),
        command_status=SlurmCommandStatus.SUCCEEDED,
        exit_code=0,
        payload_disposition=disposition,
        record_count=record_count,
        match_count=match_count,
        warning_count=0,
        error_count=0,
        stdout_relative_path="stdout.json",
        stdout_sha256=digest(stdout),
        stdout_size_bytes=len(stdout),
        stderr_relative_path="stderr.txt",
        stderr_sha256=digest(stderr),
        stderr_size_bytes=0,
    )
    write_slurm_snapshot_result(raw / "snapshot.json", sidecar)

    if disposition is SlurmPayloadDisposition.MATCHED:
        observed = observation(kind, snapshot_id)
        write_slurm_normalized_snapshot(normalized / "observation.json", observed)
        observed_hash = sha256_file(normalized / "observation.json")
        observed_size = (normalized / "observation.json").stat().st_size
        report_disposition = SlurmNormalizationDisposition.NORMALIZED
        failure_code = failure_description = None
        observation_relative_path = "observation.json"
        job_count = 1 if observed.job is not None else 0
        step_count = len(observed.steps)
        warning_count = 0
    else:
        observed_hash = None
        observed_size = None
        report_disposition = SlurmNormalizationDisposition.REJECTED
        failure_code = "snapshot-not-matched"
        failure_description = "raw snapshot is not a successful exact match"
        observation_relative_path = None
        job_count = step_count = warning_count = None
    report = SlurmNormalizationReport(
        normalization_id=normalization_id,
        run_id=RUN_ID,
        source_snapshot_id=snapshot_id,
        source_kind=kind,
        source_snapshot_sidecar_sha256=sha256_file(raw / "snapshot.json"),
        declared_stdout_sha256=digest(stdout),
        observed_stdout_sha256=digest(stdout),
        normalizer_identifier="ambit-slurm-normalizer",
        normalizer_version="0.1",
        started_at_utc=NOW + timedelta(microseconds=2),
        finished_at_utc=NOW + timedelta(microseconds=3),
        disposition=report_disposition,
        failure_code=failure_code,
        failure_description=failure_description,
        observation_relative_path=observation_relative_path,
        observation_sha256=observed_hash,
        observation_size_bytes=observed_size,
        job_count=job_count,
        step_count=step_count,
        warning_count=warning_count,
    )
    write_slurm_normalization_report(
        normalized / "normalization-report.json", report
    )
    return raw, normalized


def artifact_set(
    root: Path,
    *,
    final_disposition: SlurmPayloadDisposition = SlurmPayloadDisposition.MATCHED,
):
    pairs = {
        kind: make_pair(
            root,
            kind,
            disposition=(
                final_disposition
                if kind is SlurmSnapshotKind.FINAL_JOB
                else SlurmPayloadDisposition.MATCHED
            ),
        )
        for kind in SlurmSnapshotKind
    }
    return pairs, load_slurm_reconciliation_artifacts(
        run_id=RUN_ID,
        live_job_directories=pairs[SlurmSnapshotKind.LIVE_JOB],
        live_step_directories=pairs[SlurmSnapshotKind.LIVE_STEP],
        final_accounting_directories=pairs[SlurmSnapshotKind.FINAL_ACCOUNTING],
        final_job_directories=pairs[SlurmSnapshotKind.FINAL_JOB],
    )


def test_loader_verifies_four_normalized_sources_before_reconciliation(
    tmp_path: Path,
) -> None:
    _, artifacts = artifact_set(tmp_path)

    assert tuple(reference.source_kind for reference in artifacts.references) == (
        SlurmSnapshotKind.LIVE_JOB,
        SlurmSnapshotKind.LIVE_STEP,
        SlurmSnapshotKind.FINAL_ACCOUNTING,
        SlurmSnapshotKind.FINAL_JOB,
    )
    assert all(reference.observation_sha256 for reference in artifacts.references)
    result = reconcile_slurm_artifacts(
        artifacts, explicit_step_component="0"
    )
    assert result.disposition is SlurmReconciliationDisposition.CONSISTENT
    assert result.final_job_evidence is SlurmFinalJobEvidenceKind.OBSERVED


def test_only_verified_successful_empty_final_job_becomes_empty_evidence(
    tmp_path: Path,
) -> None:
    _, artifacts = artifact_set(
        tmp_path, final_disposition=SlurmPayloadDisposition.EMPTY
    )

    assert artifacts.final_job_observation is None
    assert artifacts.final_job_empty_evidence is not None
    assert artifacts.final_job_unusable_evidence is None
    result = reconcile_slurm_artifacts(
        artifacts, explicit_step_component="0"
    )
    assert result.disposition is SlurmReconciliationDisposition.CONSISTENT
    assert result.final_job_evidence is SlurmFinalJobEvidenceKind.EXPLICIT_EMPTY


def test_ambiguous_final_job_attempt_is_retained_as_unusable(
    tmp_path: Path,
) -> None:
    _, artifacts = artifact_set(
        tmp_path, final_disposition=SlurmPayloadDisposition.AMBIGUOUS
    )

    assert artifacts.final_job_empty_evidence is None
    assert artifacts.final_job_unusable_evidence is not None
    result = reconcile_slurm_artifacts(
        artifacts, explicit_step_component="0"
    )
    assert result.disposition is SlurmReconciliationDisposition.INCOMPLETE
    assert result.issue_codes == (
        SlurmReconciliationIssueCode.FINAL_JOB_ATTEMPT_UNUSABLE,
    )


@pytest.mark.parametrize("target", ("raw", "observation"))
def test_tampering_is_rejected_before_reconciliation(
    tmp_path: Path, target: str
) -> None:
    pairs, _ = artifact_set(tmp_path)
    raw, normalized = pairs[SlurmSnapshotKind.LIVE_JOB]
    path = raw / "stdout.json" if target == "raw" else normalized / "observation.json"
    path.write_bytes(path.read_bytes() + b"tampered")

    with pytest.raises(SlurmReconciliationArtifactError) as raised:
        load_slurm_reconciliation_artifacts(
            run_id=RUN_ID,
            live_job_directories=(raw, normalized),
            live_step_directories=pairs[SlurmSnapshotKind.LIVE_STEP],
            final_accounting_directories=pairs[
                SlurmSnapshotKind.FINAL_ACCOUNTING
            ],
            final_job_directories=pairs[SlurmSnapshotKind.FINAL_JOB],
        )
    assert raised.value.failure is SlurmReconciliationArtifactFailure.INTEGRITY


def test_cross_run_source_is_rejected_before_reconciliation(tmp_path: Path) -> None:
    pairs, _ = artifact_set(tmp_path)
    raw, _ = pairs[SlurmSnapshotKind.LIVE_STEP]
    sidecar_path = raw / "snapshot.json"
    from src.ambit.storage.json_slurm_snapshot import read_slurm_snapshot_result

    sidecar = read_slurm_snapshot_result(sidecar_path)
    sidecar_path.unlink()
    write_slurm_snapshot_result(sidecar_path, replace(sidecar, run_id="other-run"))

    with pytest.raises(SlurmReconciliationArtifactError) as raised:
        load_slurm_reconciliation_artifacts(
            run_id=RUN_ID,
            live_job_directories=pairs[SlurmSnapshotKind.LIVE_JOB],
            live_step_directories=pairs[SlurmSnapshotKind.LIVE_STEP],
            final_accounting_directories=pairs[
                SlurmSnapshotKind.FINAL_ACCOUNTING
            ],
            final_job_directories=pairs[SlurmSnapshotKind.FINAL_JOB],
        )
    assert raised.value.failure is SlurmReconciliationArtifactFailure.IDENTITY


def test_partial_input_directory_is_never_treated_as_sealed_evidence(
    tmp_path: Path,
) -> None:
    pairs, _ = artifact_set(tmp_path)
    raw, normalized = pairs[SlurmSnapshotKind.LIVE_JOB]
    partial = normalized.with_name(f"{normalized.name}.partial")
    normalized.rename(partial)

    with pytest.raises(SlurmReconciliationArtifactError) as raised:
        load_slurm_reconciliation_artifacts(
            run_id=RUN_ID,
            live_job_directories=(raw, partial),
            live_step_directories=pairs[SlurmSnapshotKind.LIVE_STEP],
            final_accounting_directories=pairs[
                SlurmSnapshotKind.FINAL_ACCOUNTING
            ],
            final_job_directories=pairs[SlurmSnapshotKind.FINAL_JOB],
        )
    assert raised.value.failure is SlurmReconciliationArtifactFailure.UNSEALED


def test_run_seals_result_and_digest_bound_input_report(tmp_path: Path) -> None:
    source_root = tmp_path / "sources"
    _, artifacts = artifact_set(source_root)
    output_root = tmp_path / "reconciliations"
    output_root.mkdir()

    final = run_slurm_reconciliation(
        root=output_root,
        reconciliation_id="reconcile-001",
        artifacts=artifacts,
        explicit_step_component="0",
        clock=iter(
            (NOW + timedelta(seconds=1), NOW + timedelta(seconds=2))
        ).__next__,
    )

    result = read_slurm_reconciliation_result(final / "reconciliation.json")
    report = read_slurm_reconciliation_run_report(
        final / "reconciliation-report.json"
    )
    assert result.disposition is SlurmReconciliationDisposition.CONSISTENT
    assert report.reconciliation_id == "reconcile-001"
    assert report.run_id == RUN_ID
    assert report.explicit_step_component == "0"
    assert report.result_disposition is result.disposition
    assert report.reconciliation_result_sha256 == sha256_file(
        final / "reconciliation.json"
    )
    assert report.input_references == artifacts.references
    assert final.stat().st_mode & 0o777 == 0o700
    assert (final / "reconciliation.json").stat().st_mode & 0o777 == 0o600
    assert (final / "reconciliation-report.json").stat().st_mode & 0o777 == 0o600
    assert not output_root.joinpath("reconcile-001.partial").exists()


def test_incomplete_reconciliation_is_a_sealed_scientific_outcome(
    tmp_path: Path,
) -> None:
    source_root = tmp_path / "sources"
    _, artifacts = artifact_set(
        source_root, final_disposition=SlurmPayloadDisposition.AMBIGUOUS
    )
    output_root = tmp_path / "reconciliations"
    output_root.mkdir()

    final = run_slurm_reconciliation(
        root=output_root,
        reconciliation_id="reconcile-incomplete",
        artifacts=artifacts,
        explicit_step_component="0",
        clock=iter(
            (NOW + timedelta(seconds=1), NOW + timedelta(seconds=2))
        ).__next__,
    )

    result = read_slurm_reconciliation_result(final / "reconciliation.json")
    assert result.disposition is SlurmReconciliationDisposition.INCOMPLETE
    assert result.issue_codes == (
        SlurmReconciliationIssueCode.FINAL_JOB_ATTEMPT_UNUSABLE,
    )


@pytest.mark.parametrize("suffix", ("", ".partial"))
def test_reconciliation_run_never_reuses_existing_directory(
    tmp_path: Path, suffix: str
) -> None:
    _, artifacts = artifact_set(tmp_path / "sources")
    output_root = tmp_path / "reconciliations"
    output_root.mkdir()
    (output_root / f"reconcile-001{suffix}").mkdir()

    with pytest.raises(FileExistsError):
        run_slurm_reconciliation(
            root=output_root,
            reconciliation_id="reconcile-001",
            artifacts=artifacts,
            explicit_step_component="0",
            clock=lambda: NOW,
        )


def test_reconciliation_infrastructure_failure_retains_partial_directory(
    tmp_path: Path,
) -> None:
    _, artifacts = artifact_set(tmp_path / "sources")
    output_root = tmp_path / "reconciliations"
    output_root.mkdir()

    def fail(*args: object, **kwargs: object) -> object:
        raise OSError("injected reconciliation failure")

    with pytest.raises(OSError, match="injected"):
        run_slurm_reconciliation(
            root=output_root,
            reconciliation_id="reconcile-failure",
            artifacts=artifacts,
            explicit_step_component="0",
            clock=lambda: NOW,
            reconciler=fail,
        )
    assert output_root.joinpath("reconcile-failure.partial").is_dir()
    assert not output_root.joinpath("reconcile-failure").exists()


def test_reconciliation_report_storage_is_strict_and_no_overwrite(
    tmp_path: Path,
) -> None:
    _, artifacts = artifact_set(tmp_path / "sources")
    output_root = tmp_path / "reconciliations"
    output_root.mkdir()
    final = run_slurm_reconciliation(
        root=output_root,
        reconciliation_id="reconcile-storage",
        artifacts=artifacts,
        explicit_step_component="0",
        clock=iter(
            (NOW + timedelta(seconds=1), NOW + timedelta(seconds=2))
        ).__next__,
    )
    path = final / "reconciliation-report.json"
    report = read_slurm_reconciliation_run_report(path)
    assert isinstance(report, SlurmReconciliationRunReport)

    with pytest.raises(FileExistsError):
        write_slurm_reconciliation_run_report(path, report)

    import json

    data = json.loads(path.read_text(encoding="utf-8"))
    data["unknown"] = True
    invalid = tmp_path / "invalid-reconciliation-report.json"
    invalid.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(SlurmReconciliationDecodeError):
        read_slurm_reconciliation_run_report(invalid)
