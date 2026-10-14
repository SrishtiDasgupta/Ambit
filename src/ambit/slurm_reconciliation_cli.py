"""CLI for source-verified production Slurm reconciliation."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from .schemas.slurm_reconciliation import SlurmReconciliationDisposition
from .slurm_reconciliation_artifacts import (
    SlurmReconciliationArtifactError,
    load_slurm_reconciliation_artifacts,
)
from .slurm_reconciliation_run import run_slurm_reconciliation
from .storage.json_slurm_reconciliation import (
    read_slurm_reconciliation_result,
    read_slurm_reconciliation_run_report,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ambit-reconcile-slurm-channel-v01")
    parser.add_argument("--output-root", required=True, type=Path)
    parser.add_argument("--reconciliation-id", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--explicit-step-component", required=True)
    parser.add_argument(
        "--live-job",
        required=True,
        nargs=2,
        type=Path,
        metavar=("RAW", "NORMALIZED"),
    )
    parser.add_argument(
        "--live-step",
        required=True,
        nargs=2,
        type=Path,
        metavar=("RAW", "NORMALIZED"),
    )
    parser.add_argument(
        "--final-accounting",
        required=True,
        nargs=2,
        type=Path,
        metavar=("RAW", "NORMALIZED"),
    )
    parser.add_argument(
        "--final-job",
        required=True,
        nargs=2,
        type=Path,
        metavar=("RAW", "NORMALIZED"),
    )
    return parser


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        artifacts = load_slurm_reconciliation_artifacts(
            run_id=arguments.run_id,
            live_job_directories=tuple(arguments.live_job),
            live_step_directories=tuple(arguments.live_step),
            final_accounting_directories=tuple(arguments.final_accounting),
            final_job_directories=tuple(arguments.final_job),
        )
        output = run_slurm_reconciliation(
            root=arguments.output_root,
            reconciliation_id=arguments.reconciliation_id,
            artifacts=artifacts,
            explicit_step_component=arguments.explicit_step_component,
            clock=lambda: datetime.now(timezone.utc),
        )
        result_path = output / "reconciliation.json"
        report_path = output / "reconciliation-report.json"
        result = read_slurm_reconciliation_result(result_path)
        report = read_slurm_reconciliation_run_report(report_path)
        if (
            report.run_id != arguments.run_id
            or report.input_references != artifacts.references
            or report.result_disposition is not result.disposition
            or report.reconciliation_result_sha256 != _digest(result_path)
            or report.reconciliation_result_size_bytes != result_path.stat().st_size
        ):
            raise ValueError("sealed Slurm reconciliation failed independent replay")
    except FileExistsError as exc:
        print(
            f"ambit-reconcile-slurm-channel-v01: destination already exists: {exc}",
            file=sys.stderr,
        )
        return 65
    except (
        OSError,
        SlurmReconciliationArtifactError,
        TypeError,
        ValueError,
    ) as exc:
        print(f"ambit-reconcile-slurm-channel-v01: {exc}", file=sys.stderr)
        return 65
    print(
        json.dumps(
            {
                "output": str(output),
                "run_id": result.run_id,
                "disposition": result.disposition.value,
                "source_count": len(artifacts.references),
                "result_sha256": _digest(result_path),
                "report_sha256": _digest(report_path),
                "verification": "pass",
            },
            sort_keys=True,
            separators=(",", ":"),
        )
    )
    return (
        0
        if result.disposition is SlurmReconciliationDisposition.CONSISTENT
        else 2
    )


if __name__ == "__main__":
    raise SystemExit(main())

