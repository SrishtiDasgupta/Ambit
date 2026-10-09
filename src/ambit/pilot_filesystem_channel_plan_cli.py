"""Create one source-bound filesystem plan for an already prepared pilot."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from .filesystem_channel_bundle_adapter import FilesystemChannelBundleAdapterError
from .pilot_filesystem_channel_plan import (
    PilotFilesystemChannelPlanError,
    build_pilot_filesystem_channel_plan,
    pilot_filesystem_channel_plan_sha256,
    write_pilot_filesystem_channel_plan,
)
from .pilot_harness_preflight_linux import (
    PilotHarnessLinuxPreflightError,
    load_trusted_pilot_harness_deployment_plan,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ambit-plan-pilot-filesystem-v01")
    parser.add_argument("--deployment-plan", required=True, type=Path)
    parser.add_argument("--deployment-plan-sha256", required=True)
    parser.add_argument("--qualification-binding", required=True, type=Path)
    parser.add_argument("--collector-source", required=True, type=Path)
    parser.add_argument("--bpf-object-source", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        deployment = load_trusted_pilot_harness_deployment_plan(
            arguments.deployment_plan,
            arguments.deployment_plan_sha256,
        )
        plan = build_pilot_filesystem_channel_plan(
            deployment,
            binding_root=arguments.qualification_binding,
            collector_source=arguments.collector_source,
            bpf_object_source=arguments.bpf_object_source,
        )
        write_pilot_filesystem_channel_plan(arguments.output, plan)
    except (
        FilesystemChannelBundleAdapterError,
        PilotHarnessLinuxPreflightError,
        PilotFilesystemChannelPlanError,
    ) as exc:
        print(f"ambit-plan-pilot-filesystem-v01: {exc}", file=sys.stderr)
        return 1
    print(f"filesystem_plan={arguments.output}")
    print(f"filesystem_plan_sha256={pilot_filesystem_channel_plan_sha256(plan)}")
    print("verification=pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
