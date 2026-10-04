"""Immutable lifecycle for one verified Slurm reconciliation."""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from typing import Callable, Protocol

from .schemas.slurm_reconciliation import SlurmReconciliationResult
from .schemas.slurm_reconciliation_artifacts import SlurmReconciliationArtifacts
from .schemas.slurm_reconciliation_run_report import (
    SlurmReconciliationRunReport,
)
from .slurm_reconciliation_artifacts import reconcile_slurm_artifacts
from .storage.json_run_artifacts import sha256_file
from .storage.json_slurm_reconciliation import (
    write_slurm_reconciliation_result,
    write_slurm_reconciliation_run_report,
)


SLURM_RECONCILER_IDENTIFIER = "ambit-slurm-reconciler"
SLURM_RECONCILER_VERSION = "0.1"


class SlurmArtifactReconciler(Protocol):
    def __call__(
        self,
        artifacts: SlurmReconciliationArtifacts,
        *,
        explicit_step_component: str,
    ) -> SlurmReconciliationResult: ...


def _simple_name(value: str) -> str:
    if not value or "/" in value or "\x00" in value or value in {".", ".."}:
        raise ValueError("reconciliation_id must be a simple non-empty name")
    return value


def run_slurm_reconciliation(
    *,
    root: Path,
    reconciliation_id: str,
    artifacts: SlurmReconciliationArtifacts,
    explicit_step_component: str,
    clock: Callable[[], datetime],
    reconciler: SlurmArtifactReconciler = reconcile_slurm_artifacts,
) -> Path:
    """Reconcile verified inputs and publish one immutable outcome directory."""

    identifier = _simple_name(reconciliation_id)
    root_path = Path(root)
    if not root_path.is_dir():
        raise FileNotFoundError(root_path)
    final = root_path / identifier
    partial = root_path / f"{identifier}.partial"
    if final.exists() or partial.exists():
        raise FileExistsError(final if final.exists() else partial)
    partial.mkdir(mode=0o700)
    os.chmod(partial, 0o700)

    started = clock()
    result = reconciler(
        artifacts, explicit_step_component=explicit_step_component
    )
    result_path = partial / "reconciliation.json"
    write_slurm_reconciliation_result(result_path, result)
    report = SlurmReconciliationRunReport(
        reconciliation_id=identifier,
        run_id=artifacts.run_id,
        explicit_step_component=explicit_step_component,
        reconciler_identifier=SLURM_RECONCILER_IDENTIFIER,
        reconciler_version=SLURM_RECONCILER_VERSION,
        started_at_utc=started,
        finished_at_utc=clock(),
        input_references=artifacts.references,
        reconciliation_result_relative_path="reconciliation.json",
        reconciliation_result_sha256=sha256_file(result_path),
        reconciliation_result_size_bytes=result_path.stat().st_size,
        result_disposition=result.disposition,
    )
    write_slurm_reconciliation_run_report(
        partial / "reconciliation-report.json", report
    )
    os.rename(partial, final)
    return final
