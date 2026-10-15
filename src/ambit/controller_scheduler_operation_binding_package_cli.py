"""CLI for controller scheduler-operation cross-source binding packages."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .controller_scheduler_operation_binding_package import (
    ControllerSchedulerOperationBindingPackage,
    materialize_controller_scheduler_operation_binding_package,
    verify_controller_scheduler_operation_binding_package,
)


def _summary(value: ControllerSchedulerOperationBindingPackage) -> str:
    return json.dumps(
        {
            "output": str(value.directory),
            "run_id": value.binding.run_id,
            "status": value.binding.status.value,
            "source_operation_record_id": (
                value.binding.source_operation_record_id
            ),
            "bound_operation_record_id": value.binding.bound_operation_record_id,
            "manifest_sha256": value.manifest_sha256,
            "verification": "pass",
        },
        sort_keys=True,
        separators=(",", ":"),
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-bind-controller-scheduler-operation-v01"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create")
    create.add_argument("observation", type=Path)
    create.add_argument("operation", type=Path)
    create.add_argument("gateway_manifest", type=Path)
    create.add_argument("controller_projection", type=Path)
    create.add_argument("slurm_reconciliation", type=Path)
    create.add_argument("slurm_reconciliation_report", type=Path)
    create.add_argument("destination", type=Path)
    create.add_argument("--observation-sha256", required=True)
    create.add_argument("--operation-sha256", required=True)
    create.add_argument("--gateway-manifest-sha256", required=True)
    create.add_argument("--controller-projection-sha256", required=True)
    create.add_argument("--slurm-reconciliation-sha256", required=True)
    create.add_argument("--slurm-reconciliation-report-sha256", required=True)
    create.add_argument("--binder", required=True, type=Path)
    verify = commands.add_parser("verify")
    verify.add_argument("directory", type=Path)
    verify.add_argument("--binder", required=True, type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.command == "create":
            created = materialize_controller_scheduler_operation_binding_package(
                observation=arguments.observation,
                operation=arguments.operation,
                gateway_manifest=arguments.gateway_manifest,
                controller_projection=arguments.controller_projection,
                slurm_reconciliation=arguments.slurm_reconciliation,
                slurm_reconciliation_report=(
                    arguments.slurm_reconciliation_report
                ),
                expected_observation_sha256=arguments.observation_sha256,
                expected_operation_sha256=arguments.operation_sha256,
                expected_gateway_manifest_sha256=(
                    arguments.gateway_manifest_sha256
                ),
                expected_controller_projection_sha256=(
                    arguments.controller_projection_sha256
                ),
                expected_slurm_reconciliation_sha256=(
                    arguments.slurm_reconciliation_sha256
                ),
                expected_slurm_reconciliation_report_sha256=(
                    arguments.slurm_reconciliation_report_sha256
                ),
                binder_path=arguments.binder,
                destination=arguments.destination,
            )
            result = verify_controller_scheduler_operation_binding_package(
                directory=arguments.destination,
                binder_path=arguments.binder,
            )
            if created.binding != result.binding or created.operation != result.operation:
                raise ValueError("created and replayed binding packages disagree")
        else:
            result = verify_controller_scheduler_operation_binding_package(
                directory=arguments.directory,
                binder_path=arguments.binder,
            )
    except (FileExistsError, OSError, TypeError, ValueError) as exc:
        print(
            f"ambit-bind-controller-scheduler-operation-v01: {exc}",
            file=sys.stderr,
        )
        return 65
    print(_summary(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
