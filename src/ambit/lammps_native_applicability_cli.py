"""CLI for native LAMMPS applicability derivation."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .lammps_native_applicability import (
    create_lammps_native_applicability,
    verify_lammps_native_applicability,
)


def main() -> int:
    parser = argparse.ArgumentParser(prog="ambit-lammps-native-applicability-v01")
    commands = parser.add_subparsers(dest="action", required=True)
    create = commands.add_parser("create")
    create.add_argument("native_import", type=Path)
    create.add_argument("rank_process_binding", type=Path)
    create.add_argument("destination", type=Path)
    create.add_argument("--native-import-manifest-sha256", required=True)
    create.add_argument("--rank-process-binding-manifest-sha256", required=True)
    create.add_argument("--runtime-zipapp-sha256", required=True)
    verify = commands.add_parser("verify")
    verify.add_argument("directory", type=Path)
    arguments = parser.parse_args()
    if arguments.action == "create":
        result = create_lammps_native_applicability(
            native_import=arguments.native_import,
            rank_process_binding=arguments.rank_process_binding,
            destination=arguments.destination,
            native_import_manifest_sha256=arguments.native_import_manifest_sha256,
            rank_process_binding_manifest_sha256=(
                arguments.rank_process_binding_manifest_sha256
            ),
            runtime_zipapp_sha256=arguments.runtime_zipapp_sha256,
        )
    else:
        result = verify_lammps_native_applicability(arguments.directory)
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
