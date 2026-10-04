"""Immutable lifecycle for one Slurm snapshot normalization attempt."""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from typing import Callable, Protocol

from .schemas.slurm_normalization_report import (
    SlurmNormalizationDisposition,
    SlurmNormalizationReport,
)
from .schemas.slurm_normalized_snapshot import SlurmNormalizedSnapshot
from .slurm_snapshot_normalizer import (
    SlurmNormalizationError,
    normalize_slurm_snapshot,
)
from .storage.json_run_artifacts import sha256_file
from .storage.json_slurm_normalization import (
    write_slurm_normalization_report,
    write_slurm_normalized_snapshot,
)
from .storage.json_slurm_snapshot import read_slurm_snapshot_result


SLURM_NORMALIZER_IDENTIFIER = "ambit-slurm-normalizer"
SLURM_NORMALIZER_VERSION = "0.1"


class SlurmSnapshotNormalizer(Protocol):
    def __call__(
        self, snapshot_directory: Path, *, normalized_at_utc: datetime
    ) -> SlurmNormalizedSnapshot: ...


def _simple_name(value: object) -> str:
    if (
        not isinstance(value, str)
        or not value
        or "/" in value
        or "\x00" in value
        or value in {".", ".."}
    ):
        raise ValueError("normalization_id must be a simple non-empty name")
    return value


def run_slurm_snapshot_normalization(
    *,
    root: Path,
    normalization_id: str,
    source_snapshot_directory: Path,
    clock: Callable[[], datetime],
    normalizer: SlurmSnapshotNormalizer = normalize_slurm_snapshot,
) -> Path:
    """Normalize one raw snapshot and seal either success or source rejection."""

    identifier = _simple_name(normalization_id)
    root_path = Path(root)
    if not root_path.is_dir():
        raise FileNotFoundError(root_path)
    source = Path(source_snapshot_directory)
    final = root_path / identifier
    partial = root_path / f"{identifier}.partial"
    if final.exists() or partial.exists():
        raise FileExistsError(final if final.exists() else partial)
    partial.mkdir(mode=0o700)
    os.chmod(partial, 0o700)

    started = clock()
    sidecar_path = source / "snapshot.json"
    sidecar_hash = sha256_file(sidecar_path)
    sidecar = read_slurm_snapshot_result(sidecar_path)
    declared_hash = sidecar.stdout_sha256
    observed_hash = None
    if sidecar.stdout_relative_path == "stdout.json":
        raw_path = source / "stdout.json"
        if raw_path.is_file():
            observed_hash = sha256_file(raw_path)

    try:
        observation = normalizer(source, normalized_at_utc=started)
    except SlurmNormalizationError as exc:
        disposition = SlurmNormalizationDisposition.REJECTED
        failure_code = exc.failure.value
        failure_description = str(exc)
        observation_path = None
        observation_hash = None
        observation_size = None
        job_count = None
        step_count = None
        warning_count = None
    else:
        disposition = SlurmNormalizationDisposition.NORMALIZED
        failure_code = None
        failure_description = None
        output = partial / "observation.json"
        write_slurm_normalized_snapshot(output, observation)
        observation_path = "observation.json"
        observation_hash = sha256_file(output)
        observation_size = output.stat().st_size
        job_count = 1 if observation.job is not None else 0
        step_count = len(observation.steps)
        warning_count = len(observation.warnings)

    report = SlurmNormalizationReport(
        normalization_id=identifier,
        run_id=sidecar.run_id,
        source_snapshot_id=sidecar.snapshot_id,
        source_kind=sidecar.kind,
        source_snapshot_sidecar_sha256=sidecar_hash,
        declared_stdout_sha256=declared_hash,
        observed_stdout_sha256=observed_hash,
        normalizer_identifier=SLURM_NORMALIZER_IDENTIFIER,
        normalizer_version=SLURM_NORMALIZER_VERSION,
        started_at_utc=started,
        finished_at_utc=clock(),
        disposition=disposition,
        failure_code=failure_code,
        failure_description=failure_description,
        observation_relative_path=observation_path,
        observation_sha256=observation_hash,
        observation_size_bytes=observation_size,
        job_count=job_count,
        step_count=step_count,
        warning_count=warning_count,
    )
    write_slurm_normalization_report(partial / "normalization-report.json", report)
    os.rename(partial, final)
    return final
