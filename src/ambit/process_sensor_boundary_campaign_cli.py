"""Create a frozen Phase B design from one preserved Phase A analysis."""

from __future__ import annotations

import argparse
import os
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

from .process_sensor_boundary_campaign import (
    build_process_sensor_boundary_campaign,
)
from .process_sensor_screening_analysis import read_process_screening_analysis
from .storage.json_process_sensor_boundary import write_boundary_selection
from .storage.json_process_sensor_calibration_campaign import (
    write_calibration_campaign_plan,
)
from .storage.json_run_artifacts import sha256_file


def _utc(value: str) -> datetime:
    if not value.endswith("Z"):
        raise argparse.ArgumentTypeError("created time must end in Z")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise argparse.ArgumentTypeError("created time is invalid") from exc
    if (
        parsed.utcoffset() != timezone.utc.utcoffset(parsed)
        or parsed.isoformat().replace("+00:00", "Z") != value
    ):
        raise argparse.ArgumentTypeError("created time must be canonical UTC")
    return parsed


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Derive and freeze an AMBIT process-sensor Phase B design."
    )
    parser.add_argument("phase_a_analysis", type=Path)
    parser.add_argument("output_directory", type=Path)
    parser.add_argument("--campaign-id", required=True)
    parser.add_argument("--created-at-utc", required=True, type=_utc)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Validate Phase A and atomically publish the two-file Phase B design."""

    arguments = _parser().parse_args(argv)
    source = arguments.phase_a_analysis.resolve(strict=True)
    destination = arguments.output_directory.resolve()
    if destination.exists():
        raise FileExistsError(destination)
    if not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)
    analysis = read_process_screening_analysis(source)
    design = build_process_sensor_boundary_campaign(
        analysis=analysis,
        source_analysis_sha256=sha256_file(source),
        campaign_id=arguments.campaign_id,
        created_at_utc=arguments.created_at_utc,
    )
    temporary = Path(
        tempfile.mkdtemp(
            dir=destination.parent,
            prefix=f".{destination.name}.",
            suffix=".partial",
        )
    )
    try:
        write_calibration_campaign_plan(
            temporary / "campaign-plan.json", design.plan
        )
        write_boundary_selection(
            temporary / "boundary-selection.json", design.selection
        )
        os.rename(temporary, destination)
    except BaseException:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
    print(
        f"campaign={design.plan.campaign_id} runs={len(design.plan.entries)} "
        "burst="
        f"{design.selection.burst_operation_counts[0]},"
        f"{design.selection.burst_operation_counts[1]} "
        "exec-heavy="
        f"{design.selection.exec_heavy_worker_counts[0]},"
        f"{design.selection.exec_heavy_worker_counts[1]} "
        f"execs-per-worker={design.selection.execs_per_worker}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
