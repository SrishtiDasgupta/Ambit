"""Command-line entry point for read-only process screening analysis."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Sequence

from .process_sensor_screening_analysis import (
    analyze_process_screening_campaign,
    write_process_screening_analysis,
)
from .schemas.process_sensor_calibration import CalibrationTraceDisposition


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Analyze one sealed AMBIT process-sensor screening campaign."
    )
    parser.add_argument("campaign_directory", type=Path)
    parser.add_argument(
        "output_json",
        type=Path,
        help="new output file outside the immutable campaign directory",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Write the canonical report and print disposition accounting."""

    arguments = _parser().parse_args(argv)
    campaign = arguments.campaign_directory.resolve()
    output = arguments.output_json.resolve()
    try:
        output.relative_to(campaign)
    except ValueError:
        pass
    else:
        _parser().error("output_json must be outside the immutable campaign")

    report = analyze_process_screening_campaign(campaign)
    write_process_screening_analysis(output, report)
    counts = {
        disposition: sum(
            row.trace_disposition is disposition for row in report.runs
        )
        for disposition in CalibrationTraceDisposition
    }
    print(
        f"campaign={report.campaign_id} runs={len(report.runs)} "
        f"groups={len(report.groups)} "
        f"clean={counts[CalibrationTraceDisposition.CLEAN]} "
        "detected-incomplete="
        f"{counts[CalibrationTraceDisposition.DETECTED_INCOMPLETE]} "
        f"unqualified={counts[CalibrationTraceDisposition.UNQUALIFIED]}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
