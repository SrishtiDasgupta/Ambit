"""CLI for same-run production task/process and Apptainer identity derivation."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .production_runtime_identity_package import (
    ProductionRuntimeIdentityPackage,
    ProductionRuntimeIdentityPackageError,
    materialize_production_runtime_identity_package,
    verify_production_runtime_identity_package,
)


def _summary(result: ProductionRuntimeIdentityPackage) -> str:
    return json.dumps(
        {
            "output": str(result.directory),
            "run_id": result.run_id,
            "exec_observations": len(result.projection.exec_observations),
            "invocations": 1,
            "manifest_sha256": result.manifest_sha256,
            "verification": "pass",
        },
        sort_keys=True,
        separators=(",", ":"),
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-derive-production-runtime-identity-v01"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create")
    create.add_argument("destination", type=Path)
    create.add_argument("--process-channel", required=True, type=Path)
    create.add_argument("--process-manifest-sha256", required=True)
    create.add_argument("--apptainer-channel", required=True, type=Path)
    create.add_argument("--apptainer-manifest-sha256", required=True)
    create.add_argument("--workflow-state-source", required=True, type=Path)
    create.add_argument("--workflow-state-manifest-sha256", required=True)
    create.add_argument("--derivation", required=True, type=Path)
    verify = commands.add_parser("verify")
    verify.add_argument("destination", type=Path)
    verify.add_argument("--derivation", required=True, type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.command == "create":
            result = materialize_production_runtime_identity_package(
                process_channel=arguments.process_channel,
                apptainer_channel=arguments.apptainer_channel,
                workflow_state_source=arguments.workflow_state_source,
                expected_process_manifest_sha256=(
                    arguments.process_manifest_sha256
                ),
                expected_apptainer_manifest_sha256=(
                    arguments.apptainer_manifest_sha256
                ),
                expected_workflow_state_manifest_sha256=(
                    arguments.workflow_state_manifest_sha256
                ),
                derivation_path=arguments.derivation,
                destination=arguments.destination,
            )
        else:
            result = verify_production_runtime_identity_package(
                arguments.destination,
                derivation_path=arguments.derivation,
            )
    except (OSError, ValueError, ProductionRuntimeIdentityPackageError) as exc:
        print(
            f"ambit-derive-production-runtime-identity-v01: {exc}",
            file=sys.stderr,
        )
        return 65
    print(_summary(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
