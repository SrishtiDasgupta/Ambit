from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

import pytest

import src.ambit.storage as storage

from src.ambit.schemas.slurm_normalization_report import (
    SlurmNormalizationDisposition,
)
from src.ambit.schemas.slurm_snapshot import (
    SlurmSnapshotKind,
    SlurmSnapshotRequest,
)
from src.ambit.slurm_snapshot_collector import (
    SlurmCommandResult,
    SlurmSnapshotCollectorConfiguration,
    collect_slurm_snapshot,
)
from src.ambit.slurm_snapshot_normalization_run import (
    run_slurm_snapshot_normalization,
)
from src.ambit.storage.json_run_artifacts import sha256_file
from src.ambit.storage.json_slurm_normalization import (
    SlurmNormalizationDecodeError,
    read_slurm_normalization_report,
    read_slurm_normalized_snapshot,
    write_slurm_normalization_report,
)


NOW = datetime(2026, 10, 4, 14, tzinfo=timezone.utc)


class Clock:
    def __init__(self) -> None:
        self.value = NOW

    def __call__(self) -> datetime:
        current = self.value
        self.value += timedelta(microseconds=1)
        return current


@dataclass
class Runner:
    payload: bytes

    def __call__(
        self, argv: tuple[str, ...], timeout_seconds: int
    ) -> SlurmCommandResult:
        return SlurmCommandResult(0, self.payload, b"")


def wrapped(number: int) -> dict[str, object]:
    return {"set": True, "infinite": False, "number": number}


def encode(value: object) -> bytes:
    return json.dumps(value, separators=(",", ":")).encode() + b"\n"


def live_job_payload() -> dict[str, object]:
    return {
        "meta": {
            "plugin": {"data_parser": "data_parser/v0.0.43"},
            "slurm": {"release": "25.05.3", "cluster": "white-lion"},
        },
        "jobs": [
            {
                "cluster": "white-lion",
                "job_id": 14121,
                "name": "ambit-identity-pilot",
                "job_state": ["RUNNING"],
                "partition": "batch",
                "nodes": "white-lion-node3",
                "batch_host": "white-lion-node3",
                "node_count": wrapped(1),
                "tasks": wrapped(1),
                "cpus": wrapped(1),
                "submit_time": wrapped(1791108470),
                "start_time": wrapped(1791108471),
            }
        ],
        "errors": [],
        "warnings": [],
    }


def raw_snapshot(
    root: Path,
    *,
    snapshot_id: str = "raw-live-job",
    kind: SlurmSnapshotKind = SlurmSnapshotKind.LIVE_JOB,
    payload: object | None = None,
    step_id: str | None = None,
) -> Path:
    native = live_job_payload() if payload is None else payload
    return collect_slurm_snapshot(
        root=root,
        request=SlurmSnapshotRequest(
            snapshot_id=snapshot_id,
            run_id="run-001",
            kind=kind,
            cluster_name="white-lion",
            job_id=14121,
            step_id=step_id,
        ),
        configuration=SlurmSnapshotCollectorConfiguration(
            scontrol_path=Path("/usr/bin/scontrol"),
            sacct_path=Path("/usr/bin/sacct"),
            slurm_version="slurm 25.05.3",
            collector_host="white-lion-login",
            timeout_seconds=10,
        ),
        runner=Runner(encode(native)),
        clock=Clock(),
    )


def test_success_seals_observation_and_digest_bound_report(tmp_path: Path) -> None:
    source_root = tmp_path / "raw"
    derived_root = tmp_path / "derived"
    source_root.mkdir()
    derived_root.mkdir()
    source = raw_snapshot(source_root)
    source_hash_before = sha256_file(source / "stdout.json")

    final = run_slurm_snapshot_normalization(
        root=derived_root,
        normalization_id="normalize-live-job-v01",
        source_snapshot_directory=source,
        clock=Clock(),
    )

    report = read_slurm_normalization_report(
        final / "normalization-report.json"
    )
    observation = read_slurm_normalized_snapshot(final / "observation.json")
    assert report.disposition is SlurmNormalizationDisposition.NORMALIZED
    assert report.failure_code is report.failure_description is None
    assert report.source_snapshot_id == "raw-live-job"
    assert report.declared_stdout_sha256 == source_hash_before
    assert report.observed_stdout_sha256 == source_hash_before
    assert report.observation_relative_path == "observation.json"
    assert report.observation_sha256 == sha256_file(final / "observation.json")
    assert report.job_count == 1
    assert report.step_count == report.warning_count == 0
    assert observation.snapshot_id == report.source_snapshot_id
    assert sha256_file(source / "stdout.json") == source_hash_before
    assert (final / "normalization-report.json").stat().st_mode & 0o777 == 0o600
    assert (final / "observation.json").stat().st_mode & 0o777 == 0o600
    assert final.stat().st_mode & 0o777 == 0o700
    assert not derived_root.joinpath("normalize-live-job-v01.partial").exists()


def test_recognized_source_rejection_is_sealed_without_observation(
    tmp_path: Path,
) -> None:
    source_root = tmp_path / "raw"
    derived_root = tmp_path / "derived"
    source_root.mkdir()
    derived_root.mkdir()
    source = raw_snapshot(
        source_root,
        snapshot_id="empty-step",
        kind=SlurmSnapshotKind.LIVE_STEP,
        step_id="0",
        payload={
            "meta": {
                "plugin": {"data_parser": "data_parser/v0.0.43"},
                "slurm": {"release": "25.05.3", "cluster": "white-lion"},
            },
            "steps": [],
            "errors": [],
            "warnings": [],
        },
    )

    final = run_slurm_snapshot_normalization(
        root=derived_root,
        normalization_id="normalize-empty-step-v01",
        source_snapshot_directory=source,
        clock=Clock(),
    )

    report = read_slurm_normalization_report(
        final / "normalization-report.json"
    )
    assert report.disposition is SlurmNormalizationDisposition.REJECTED
    assert report.failure_code == "snapshot-not-matched"
    assert report.failure_description
    assert report.observation_relative_path is None
    assert report.observation_sha256 is None
    assert report.job_count is report.step_count is report.warning_count is None
    assert not (final / "observation.json").exists()


def test_integrity_rejection_records_declared_and_observed_hashes(
    tmp_path: Path,
) -> None:
    source_root = tmp_path / "raw"
    derived_root = tmp_path / "derived"
    source_root.mkdir()
    derived_root.mkdir()
    source = raw_snapshot(source_root)
    declared = sha256_file(source / "stdout.json")
    (source / "stdout.json").write_bytes(b"{}\n")
    observed = sha256_file(source / "stdout.json")

    final = run_slurm_snapshot_normalization(
        root=derived_root,
        normalization_id="normalize-tampered-v01",
        source_snapshot_directory=source,
        clock=Clock(),
    )

    report = read_slurm_normalization_report(
        final / "normalization-report.json"
    )
    assert report.disposition is SlurmNormalizationDisposition.REJECTED
    assert report.failure_code == "raw-integrity-failed"
    assert report.declared_stdout_sha256 == declared
    assert report.observed_stdout_sha256 == observed
    assert declared != observed


@pytest.mark.parametrize("existing_suffix", ("", ".partial"))
def test_existing_final_or_partial_directory_is_never_reused(
    tmp_path: Path, existing_suffix: str
) -> None:
    source_root = tmp_path / "raw"
    derived_root = tmp_path / "derived"
    source_root.mkdir()
    derived_root.mkdir()
    source = raw_snapshot(source_root)
    (derived_root / f"normalization-001{existing_suffix}").mkdir()

    with pytest.raises(FileExistsError):
        run_slurm_snapshot_normalization(
            root=derived_root,
            normalization_id="normalization-001",
            source_snapshot_directory=source,
            clock=Clock(),
        )


def test_unexpected_infrastructure_failure_retains_partial_directory(
    tmp_path: Path,
) -> None:
    source_root = tmp_path / "raw"
    derived_root = tmp_path / "derived"
    source_root.mkdir()
    derived_root.mkdir()
    source = raw_snapshot(source_root)

    def fail(
        snapshot_directory: Path, *, normalized_at_utc: datetime
    ) -> object:
        raise OSError("injected storage-independent failure")

    with pytest.raises(OSError, match="injected"):
        run_slurm_snapshot_normalization(
            root=derived_root,
            normalization_id="normalization-infrastructure-failure",
            source_snapshot_directory=source,
            clock=Clock(),
            normalizer=fail,
        )

    assert derived_root.joinpath(
        "normalization-infrastructure-failure.partial"
    ).is_dir()
    assert not derived_root.joinpath(
        "normalization-infrastructure-failure"
    ).exists()


def test_report_storage_is_strict_and_never_overwrites(tmp_path: Path) -> None:
    source_root = tmp_path / "raw"
    derived_root = tmp_path / "derived"
    source_root.mkdir()
    derived_root.mkdir()
    source = raw_snapshot(source_root)
    final = run_slurm_snapshot_normalization(
        root=derived_root,
        normalization_id="normalization-storage",
        source_snapshot_directory=source,
        clock=Clock(),
    )
    report_path = final / "normalization-report.json"
    report = read_slurm_normalization_report(report_path)

    with pytest.raises(FileExistsError):
        write_slurm_normalization_report(report_path, report)

    data = json.loads(report_path.read_text(encoding="utf-8"))
    data["unknown"] = True
    invalid = tmp_path / "invalid-report.json"
    invalid.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(SlurmNormalizationDecodeError):
        read_slurm_normalization_report(invalid)


def test_normalization_storage_is_part_of_the_storage_public_api() -> None:
    expected = {
        "SlurmNormalizationDecodeError",
        "read_slurm_normalization_report",
        "read_slurm_normalized_snapshot",
        "write_slurm_normalization_report",
        "write_slurm_normalized_snapshot",
    }
    assert expected <= set(storage.__all__)
    for name in expected:
        assert getattr(storage, name) is not None
