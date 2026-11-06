"""CLI for source-bound production process and Apptainer operations."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .production_operation_normalization_package import (
    ProductionOperationNormalizationPackage,
    ProductionOperationNormalizationPackageError,
    materialize_production_operation_normalization_package,
    verify_production_operation_normalization_package,
)


def _summary(result: ProductionOperationNormalizationPackage) -> str:
    return json.dumps(
        {
            "output": str(result.directory),
            "run_id": result.operations[0].envelope.run_id,
            "operation_count": len(result.operations),
            "manifest_sha256": result.manifest_sha256,
            "verification": "pass",
        },
        sort_keys=True,
        separators=(",", ":"),
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-normalize-production-operations-v01"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create")
    create.add_argument("destination", type=Path)
    create.add_argument("--run-id", required=True)
    create.add_argument("--process-stream", required=True, type=Path)
    create.add_argument("--process-stream-sha256", required=True)
    create.add_argument("--process-projection", required=True, type=Path)
    create.add_argument("--process-projection-sha256", required=True)
    create.add_argument("--apptainer-observation", type=Path)
    create.add_argument("--apptainer-observation-sha256")
    create.add_argument("--trusted-executable-bindings", type=Path)
    create.add_argument("--trusted-executable-bindings-sha256")
    create.add_argument("--normalizer", required=True, type=Path)
    verify = commands.add_parser("verify")
    verify.add_argument("destination", type=Path)
    verify.add_argument("--normalizer", required=True, type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.command == "create":
            result = materialize_production_operation_normalization_package(
                run_id=arguments.run_id,
                process_stream_path=arguments.process_stream,
                process_projection_path=arguments.process_projection,
                apptainer_observation_path=arguments.apptainer_observation,
                expected_process_stream_sha256=arguments.process_stream_sha256,
                expected_process_projection_sha256=(
                    arguments.process_projection_sha256
                ),
                expected_apptainer_observation_sha256=(
                    arguments.apptainer_observation_sha256
                ),
                normalizer_path=arguments.normalizer,
                destination=arguments.destination,
                trusted_executable_bindings_path=(
                    arguments.trusted_executable_bindings
                ),
                expected_trusted_executable_bindings_sha256=(
                    arguments.trusted_executable_bindings_sha256
                ),
            )
        else:
            result = verify_production_operation_normalization_package(
                arguments.destination,
                normalizer_path=arguments.normalizer,
            )
    except (OSError, ValueError, ProductionOperationNormalizationPackageError) as exc:
        print(f"ambit-normalize-production-operations-v01: {exc}", file=sys.stderr)
        return 65
    print(_summary(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
