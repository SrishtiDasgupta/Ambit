"""CLI for topology-generic native LAMMPS resource authority observations."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .lammps_native_resource_authority import (
    LammpsNativeResourceAuthorityError,
    create_lammps_native_resource_authority,
    verify_lammps_native_resource_authority,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-lammps-native-resource-authority-v01"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create")
    create.add_argument("canonicalization", type=Path)
    create.add_argument("rank_process_binding", type=Path)
    create.add_argument("destination", type=Path)
    create.add_argument("--canonicalization-manifest-sha256", required=True)
    create.add_argument("--rank-process-binding-manifest-sha256", required=True)
    create.add_argument("--runtime-zipapp-sha256", required=True)
    verify = commands.add_parser("verify")
    verify.add_argument("destination", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.command == "create":
            result = create_lammps_native_resource_authority(
                canonicalization=arguments.canonicalization,
                rank_process_binding=arguments.rank_process_binding,
                destination=arguments.destination,
                canonicalization_manifest_sha256=(
                    arguments.canonicalization_manifest_sha256
                ),
                rank_process_binding_manifest_sha256=(
                    arguments.rank_process_binding_manifest_sha256
                ),
                runtime_zipapp_sha256=arguments.runtime_zipapp_sha256,
            )
        else:
            result = verify_lammps_native_resource_authority(arguments.destination)
    except (LammpsNativeResourceAuthorityError, OSError) as exc:
        print(f"ambit-lammps-native-resource-authority-v01: {exc}", file=sys.stderr)
        return 65
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
