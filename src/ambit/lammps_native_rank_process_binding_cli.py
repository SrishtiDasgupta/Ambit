"""CLI for replayable native LAMMPS rank/process binding."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .lammps_native_rank_process_binding import (
    LammpsNativeRankProcessBindingError,
    create_lammps_native_rank_process_binding,
    verify_lammps_native_rank_process_binding,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ambit-lammps-native-rank-process-binding-v01")
    actions = parser.add_subparsers(dest="action", required=True)
    create = actions.add_parser("create")
    create.add_argument("native_import", type=Path)
    create.add_argument("canonicalization", type=Path)
    create.add_argument("destination", type=Path)
    create.add_argument("--native-import-manifest-sha256", required=True)
    create.add_argument("--canonicalization-manifest-sha256", required=True)
    create.add_argument("--runtime-zipapp-sha256", required=True)
    verify = actions.add_parser("verify")
    verify.add_argument("directory", type=Path)
    arguments = parser.parse_args(argv)
    try:
        if arguments.action == "create":
            result = create_lammps_native_rank_process_binding(
                native_import=arguments.native_import,
                expected_native_import_manifest_sha256=(
                    arguments.native_import_manifest_sha256
                ),
                canonicalization=arguments.canonicalization,
                expected_canonicalization_manifest_sha256=(
                    arguments.canonicalization_manifest_sha256
                ),
                runtime_zipapp_sha256=arguments.runtime_zipapp_sha256,
                destination=arguments.destination,
            )
        else:
            result = verify_lammps_native_rank_process_binding(arguments.directory)
    except (OSError, ValueError, LammpsNativeRankProcessBindingError) as exc:
        print(f"ambit-lammps-native-rank-process-binding-v01: {exc}", file=sys.stderr)
        return 65
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
