"""CLI for one same-job LAMMPS native authority source package."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .lammps_native_authority_source import (
    LammpsNativeAuthoritySourceError,
    create_lammps_native_authority_source,
    verify_lammps_native_authority_source,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ambit-lammps-native-authority-source-v01")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create")
    create.add_argument("destination", type=Path)
    create.add_argument("--native-import", required=True, type=Path)
    create.add_argument("--controller-package", required=True, type=Path)
    create.add_argument("--scheduler-operation-root", required=True, type=Path)
    create.add_argument(
        "--scheduler-operation", required=True, action="append", type=Path
    )
    create.add_argument("--oracle-result", required=True, type=Path)
    create.add_argument("--execution-returncode", required=True, type=Path)
    create.add_argument("--restart-validation-returncode", required=True, type=Path)
    create.add_argument("--normalizer", required=True, type=Path)
    verify = commands.add_parser("verify")
    verify.add_argument("destination", type=Path)
    verify.add_argument("--normalizer", required=True, type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.command == "create":
            result = create_lammps_native_authority_source(
                destination=arguments.destination,
                native_import=arguments.native_import,
                controller_package=arguments.controller_package,
                scheduler_operation_root=arguments.scheduler_operation_root,
                scheduler_operations=tuple(arguments.scheduler_operation),
                oracle_result=arguments.oracle_result,
                execution_returncode=arguments.execution_returncode,
                restart_validation_returncode=arguments.restart_validation_returncode,
                normalizer_path=arguments.normalizer,
            )
        else:
            result = verify_lammps_native_authority_source(
                arguments.destination, normalizer_path=arguments.normalizer
            )
    except (LammpsNativeAuthoritySourceError, OSError) as exc:
        print(f"ambit-lammps-native-authority-source-v01: {exc}", file=sys.stderr)
        return 65
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
