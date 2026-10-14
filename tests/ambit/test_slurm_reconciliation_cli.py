from __future__ import annotations

import json
from pathlib import Path

from src.ambit.schemas.slurm_snapshot import SlurmSnapshotKind
from src.ambit.slurm_reconciliation_cli import main
from tests.ambit.test_slurm_reconciliation_artifacts import RUN_ID, artifact_set


def _arguments(source_root: Path, output_root: Path) -> list[str]:
    pairs, _ = artifact_set(source_root)
    return [
        "--output-root",
        str(output_root),
        "--reconciliation-id",
        "slurm-production-reconciliation-001",
        "--run-id",
        RUN_ID,
        "--explicit-step-component",
        "0",
        "--live-job",
        *(str(item) for item in pairs[SlurmSnapshotKind.LIVE_JOB]),
        "--live-step",
        *(str(item) for item in pairs[SlurmSnapshotKind.LIVE_STEP]),
        "--final-accounting",
        *(str(item) for item in pairs[SlurmSnapshotKind.FINAL_ACCOUNTING]),
        "--final-job",
        *(str(item) for item in pairs[SlurmSnapshotKind.FINAL_JOB]),
    ]


def test_cli_verifies_sources_and_seals_reconciliation(
    tmp_path: Path,
    capsys: object,
) -> None:
    output_root = tmp_path / "reconciliations"
    output_root.mkdir()

    assert main(_arguments(tmp_path / "sources", output_root)) == 0

    summary = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    assert summary["verification"] == "pass"
    assert summary["disposition"] == "consistent"
    assert summary["source_count"] == 4
    assert Path(summary["output"]).is_dir()


def test_cli_refuses_reuse_and_unsealed_source(
    tmp_path: Path,
    capsys: object,
) -> None:
    output_root = tmp_path / "reconciliations"
    output_root.mkdir()
    arguments = _arguments(tmp_path / "sources", output_root)
    assert main(arguments) == 0
    capsys.readouterr()  # type: ignore[attr-defined]
    assert main(arguments) == 65
    assert "already exists" in capsys.readouterr().err  # type: ignore[attr-defined]

    other_output = tmp_path / "other-reconciliations"
    other_output.mkdir()
    bad_arguments = _arguments(tmp_path / "other-sources", other_output)
    live_job_index = bad_arguments.index("--live-job")
    live_job_normalized = Path(bad_arguments[live_job_index + 2])
    partial = live_job_normalized.with_name(live_job_normalized.name + ".partial")
    live_job_normalized.rename(partial)
    bad_arguments[live_job_index + 2] = str(partial)
    assert main(bad_arguments) == 65
    assert "sealed directory" in capsys.readouterr().err  # type: ignore[attr-defined]

