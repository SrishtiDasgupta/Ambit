"""CLI for LAMMPS authority-measurement qualification and replay."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .lammps_authority_measurement_qualification import (
    create_lammps_authority_measurement_qualification,
    verify_lammps_authority_measurement_qualification,
)


def _controls(parser: argparse.ArgumentParser) -> None:
    for name in ("projector", "assembler", "evaluator", "reconstructor", "measurer"):
        parser.add_argument(f"--{name}", required=True, type=Path)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ambit-qualify-lammps-authority-measurement-v01")
    actions = parser.add_subparsers(dest="action", required=True)
    create = actions.add_parser("create")
    create.add_argument("qualification_id")
    create.add_argument("measurement_package", type=Path)
    create.add_argument("compatibility_manifest", type=Path)
    create.add_argument("destination", type=Path)
    create.add_argument("--compatibility-manifest-sha256", required=True)
    create.add_argument("--compatibility-epoch", required=True)
    create.add_argument("--run-id", required=True)
    _controls(create)
    verify = actions.add_parser("verify")
    verify.add_argument("destination", type=Path)
    _controls(verify)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        controls = {
            f"{name}_path": getattr(arguments, name)
            for name in ("projector", "assembler", "evaluator", "reconstructor", "measurer")
        }
        if arguments.action == "create":
            result = create_lammps_authority_measurement_qualification(
                qualification_id=arguments.qualification_id,
                measurement_package=arguments.measurement_package,
                compatibility_manifest=arguments.compatibility_manifest,
                expected_compatibility_manifest_sha256=arguments.compatibility_manifest_sha256,
                expected_compatibility_epoch=arguments.compatibility_epoch,
                expected_run_id=arguments.run_id,
                destination=arguments.destination,
                **controls,
            )
        else:
            result = verify_lammps_authority_measurement_qualification(
                destination=arguments.destination,
                **controls,
            )
    except (OSError, TypeError, ValueError) as exc:
        print(f"ambit-qualify-lammps-authority-measurement-v01: {exc}", file=sys.stderr)
        return 65
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

