"""CLI for native LAMMPS process, container, and scheduler observations."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .lammps_native_execution_authority import (
    LammpsNativeExecutionAuthorityError,
    create_lammps_native_execution_authority,
    verify_lammps_native_execution_authority,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-lammps-native-execution-authority-v01"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create")
    create.add_argument("native_import", type=Path)
    create.add_argument("canonicalization", type=Path)
    create.add_argument("rank_process_binding", type=Path)
    create.add_argument("authority_source", type=Path)
    create.add_argument("destination", type=Path)
    create.add_argument("--scheduler-normalizer", required=True, type=Path)
    create.add_argument("--native-import-manifest-sha256", required=True)
    create.add_argument("--canonicalization-manifest-sha256", required=True)
    create.add_argument("--rank-process-binding-manifest-sha256", required=True)
    create.add_argument("--authority-source-manifest-sha256", required=True)
    create.add_argument("--scheduler-normalizer-sha256", required=True)
    create.add_argument("--runtime-zipapp-sha256", required=True)
    verify = commands.add_parser("verify")
    verify.add_argument("destination", type=Path)
    verify.add_argument("--scheduler-normalizer", required=True, type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.command == "create":
            result = create_lammps_native_execution_authority(
                native_import=arguments.native_import,
                canonicalization=arguments.canonicalization,
                rank_process_binding=arguments.rank_process_binding,
                authority_source=arguments.authority_source,
                scheduler_normalizer=arguments.scheduler_normalizer,
                destination=arguments.destination,
                native_import_manifest_sha256=(
                    arguments.native_import_manifest_sha256
                ),
                canonicalization_manifest_sha256=(
                    arguments.canonicalization_manifest_sha256
                ),
                rank_process_binding_manifest_sha256=(
                    arguments.rank_process_binding_manifest_sha256
                ),
                authority_source_manifest_sha256=(
                    arguments.authority_source_manifest_sha256
                ),
                scheduler_normalizer_sha256=(
                    arguments.scheduler_normalizer_sha256
                ),
                runtime_zipapp_sha256=arguments.runtime_zipapp_sha256,
            )
        else:
            result = verify_lammps_native_execution_authority(
                arguments.destination,
                scheduler_normalizer=arguments.scheduler_normalizer,
            )
    except (LammpsNativeExecutionAuthorityError, OSError) as exc:
        print(
            f"ambit-lammps-native-execution-authority-v01: {exc}",
            file=sys.stderr,
        )
        return 65
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
