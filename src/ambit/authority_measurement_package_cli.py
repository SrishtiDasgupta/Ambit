"""CLI for atomic source-bound R/G/A/E/U packaging and replay."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from .authority_measurement import measurement_counts
from .authority_measurement_package import (
    AuthorityMeasurementPackageError,
    materialize_authority_measurement_package,
    verify_authority_measurement_package,
)
from .storage.json_authority_measurement import encode_task_authority_measurement


def _implementations(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--projector", required=True, type=Path)
    parser.add_argument("--assembler", required=True, type=Path)
    parser.add_argument("--evaluator", required=True, type=Path)
    parser.add_argument("--reconstructor", required=True, type=Path)
    parser.add_argument("--measurer", required=True, type=Path)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-package-authority-measurement-v01"
    )
    actions = parser.add_subparsers(dest="action", required=True)
    create = actions.add_parser("create")
    create.add_argument("task_authority_package", type=Path)
    create.add_argument("reachability", type=Path)
    create.add_argument("utility", type=Path)
    create.add_argument("destination", type=Path)
    create.add_argument("--task-authority-manifest-sha256", required=True)
    create.add_argument("--reachability-sha256", required=True)
    create.add_argument("--utility-sha256", required=True)
    _implementations(create)
    verify = actions.add_parser("verify")
    verify.add_argument("directory", type=Path)
    _implementations(verify)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.action == "create":
            created = materialize_authority_measurement_package(
                task_authority_package=arguments.task_authority_package,
                expected_task_authority_manifest_sha256=(
                    arguments.task_authority_manifest_sha256
                ),
                reachability_path=arguments.reachability,
                expected_reachability_sha256=arguments.reachability_sha256,
                utility_path=arguments.utility,
                expected_utility_sha256=arguments.utility_sha256,
                destination=arguments.destination,
                projector_path=arguments.projector,
                assembler_path=arguments.assembler,
                evaluator_path=arguments.evaluator,
                reconstructor_path=arguments.reconstructor,
                measurer_path=arguments.measurer,
            )
            result = verify_authority_measurement_package(
                directory=arguments.destination,
                projector_path=arguments.projector,
                assembler_path=arguments.assembler,
                evaluator_path=arguments.evaluator,
                reconstructor_path=arguments.reconstructor,
                measurer_path=arguments.measurer,
            )
            if created.measurement != result.measurement:
                raise AuthorityMeasurementPackageError(
                    "created and replayed authority measurements disagree"
                )
        else:
            result = verify_authority_measurement_package(
                directory=arguments.directory,
                projector_path=arguments.projector,
                assembler_path=arguments.assembler,
                evaluator_path=arguments.evaluator,
                reconstructor_path=arguments.reconstructor,
                measurer_path=arguments.measurer,
            )
    except (FileExistsError, OSError, TypeError, ValueError) as exc:
        print(f"ambit-package-authority-measurement-v01: {exc}", file=sys.stderr)
        return 65
    measurement = result.measurement
    print(
        json.dumps(
            {
                "destination": str(result.directory),
                "run_id": measurement.run_id,
                "task_id": measurement.task_id,
                "qualified": measurement.qualified,
                "measurement_schema_version": measurement.schema_version,
                **measurement_counts(measurement),
                "reachability_coverage": measurement.reachability_coverage.value,
                "permitted_authority": len(measurement.permitted_authority),
                "reachable_authority": len(measurement.reachable_authority),
                "attempted_authority": len(measurement.attempted_authority),
                "exercised_authority": len(measurement.exercised_authority),
                "measurement_sha256": hashlib.sha256(
                    encode_task_authority_measurement(measurement)
                ).hexdigest(),
                "verification": "pass",
            },
            sort_keys=True,
            separators=(",", ":"),
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
