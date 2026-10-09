"""Command-line boundary for the temporary pilot administrator harness."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from .pilot_harness_preflight import PilotHarnessPreflightDisposition
from .pilot_harness_preflight_linux import (
    PilotHarnessLinuxPreflightError,
    collect_pilot_harness_linux_preflight,
    load_trusted_pilot_harness_deployment_plan,
)
from .pilot_harness_job_coordinator import PilotHarnessJobCoordinatorError
from .pilot_harness_collector_activation import PilotHarnessCollectorConfiguration
from .pilot_filesystem_channel_plan import (
    PilotFilesystemChannelPlanError,
    load_trusted_pilot_filesystem_channel_plan,
)
from .pilot_harness_lifecycle import (
    run_pilot_harness_lifecycle,
    run_pilot_harness_lifecycle_v02,
)
from .pilot_harness_workload_plan import (
    read_pilot_harness_apptainer_invocation_plan,
)
from .schemas.pilot_harness import PilotHarnessPhase
from .storage.pilot_harness_preflight_evidence_store import (
    PilotHarnessPreflightEvidenceStoreError,
    materialize_pilot_harness_preflight_evidence,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ambit-pilot-harness-v01")
    commands = parser.add_subparsers(dest="command", required=True)
    preflight = commands.add_parser(
        "preflight",
        help="verify one node and seal its immutable preflight evidence",
    )
    preflight.add_argument("--deployment-plan", required=True, type=Path)
    preflight.add_argument("--deployment-plan-sha256", required=True)
    coordinate_description = (
        "wait for and coordinate one pilot job through durable completion"
    )
    coordinate = commands.add_parser(
        "coordinate-job",
        help=coordinate_description,
        description=coordinate_description,
    )
    coordinate.add_argument("--deployment-plan", required=True, type=Path)
    coordinate.add_argument("--deployment-plan-sha256", required=True)
    coordinate_v02 = commands.add_parser(
        "coordinate-job-v02",
        help="coordinate one witness-qualified v0.2 pilot job",
        description=(
            "wait for and coordinate one witness-qualified v0.2 pilot job "
            "through durable completion"
        ),
    )
    coordinate_v02.add_argument("--deployment-plan", required=True, type=Path)
    coordinate_v02.add_argument("--deployment-plan-sha256", required=True)
    coordinate_v02.add_argument(
        "--filesystem-channel-plan", required=True, type=Path
    )
    coordinate_v02.add_argument(
        "--filesystem-channel-plan-sha256", required=True
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    if arguments.command in ("coordinate-job", "coordinate-job-v02"):
        try:
            plan = load_trusted_pilot_harness_deployment_plan(
                arguments.deployment_plan,
                arguments.deployment_plan_sha256,
            )
            configuration = PilotHarnessCollectorConfiguration(
                collector_cpu=1,
                ring_capacity_bytes=262_144,
                drain_interval_microseconds=100_000,
                readiness_timeout_seconds=30,
                stop_timeout_seconds=30,
                process_stream_path=(
                    plan.evidence_root / "collector-runtime" / "process.jsonl"
                ),
                collector_stderr_path=(
                    plan.evidence_root / "collector-runtime" / "collector.stderr"
                ),
            )
            if arguments.command == "coordinate-job-v02":
                invocation = read_pilot_harness_apptainer_invocation_plan(plan)
                filesystem = load_trusted_pilot_filesystem_channel_plan(
                    arguments.filesystem_channel_plan,
                    arguments.filesystem_channel_plan_sha256,
                    plan,
                )
                result = run_pilot_harness_lifecycle_v02(
                    plan, configuration, invocation, filesystem
                )
            else:
                result = run_pilot_harness_lifecycle(plan, configuration)
            phase = result.phase
        except (
            PilotFilesystemChannelPlanError,
            PilotHarnessLinuxPreflightError,
            PilotHarnessJobCoordinatorError,
            RuntimeError,
        ) as exc:
            print(f"ambit-pilot-harness-v01: {exc}", file=sys.stderr)
            return 2
        print(f"phase={phase.value}")
        return (
            0
            if phase in (
                PilotHarnessPhase.COMPLETED,
                PilotHarnessPhase.NOT_ALLOCATED,
            )
            else 1
        )
    if arguments.command != "preflight":
        return 2
    try:
        capture = collect_pilot_harness_linux_preflight(
            arguments.deployment_plan,
            arguments.deployment_plan_sha256,
        )
        files = materialize_pilot_harness_preflight_evidence(capture)
    except (PilotHarnessLinuxPreflightError, PilotHarnessPreflightEvidenceStoreError) as exc:
        print(f"ambit-pilot-harness-v01: {exc}", file=sys.stderr)
        return 2
    print(f"node={capture.result.node_name}")
    print(f"disposition={capture.result.disposition.value}")
    print(f"evidence={files.preflight}")
    return (
        0
        if capture.result.disposition is PilotHarnessPreflightDisposition.PASS
        else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())
