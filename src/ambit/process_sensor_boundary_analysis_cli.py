"""Command-line entry point for read-only process-sensor boundary analysis."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Sequence

from .process_sensor_boundary_analysis import (
    analyze_process_boundary_campaign,
    write_process_boundary_analysis,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Analyze and qualify one sealed AMBIT Phase B campaign."
    )
    parser.add_argument("campaign_directory", type=Path)
    parser.add_argument("output_file", type=Path)
    arguments = parser.parse_args(argv)
    report = analyze_process_boundary_campaign(arguments.campaign_directory)
    write_process_boundary_analysis(arguments.output_file, report)
    selected = report.selected_setting
    label = (
        "none"
        if selected is None
        else f"{selected.ring_capacity_bytes}/{selected.drain_interval_microseconds}us"
    )
    print(
        f"campaign={report.campaign_id} runs={len(report.runs)} "
        f"workload-groups={len(report.workload_groups)} "
        "qualified-settings="
        f"{sum(item.qualified for item in report.setting_qualifications)} "
        f"selected={label}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
