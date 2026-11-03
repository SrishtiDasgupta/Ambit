"""CLI for replayable native LAMMPS stream canonicalization."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .lammps_native_stream_canonicalization import (
    LammpsNativeStreamCanonicalizationError,
    create_lammps_native_stream_canonicalization,
    verify_lammps_native_stream_canonicalization,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="ambit-lammps-native-stream-canonicalization-v01"
    )
    actions = parser.add_subparsers(dest="action", required=True)
    create = actions.add_parser("create")
    create.add_argument("native_import", type=Path)
    create.add_argument("destination", type=Path)
    create.add_argument("--native-import-manifest-sha256", required=True)
    create.add_argument("--runtime-zipapp-sha256", required=True)
    verify = actions.add_parser("verify")
    verify.add_argument("directory", type=Path)
    arguments = parser.parse_args(argv)
    try:
        if arguments.action == "create":
            result = create_lammps_native_stream_canonicalization(
                native_import=arguments.native_import,
                expected_native_import_manifest_sha256=(
                    arguments.native_import_manifest_sha256
                ),
                runtime_zipapp_sha256=arguments.runtime_zipapp_sha256,
                destination=arguments.destination,
            )
        else:
            result = verify_lammps_native_stream_canonicalization(arguments.directory)
    except (OSError, ValueError, LammpsNativeStreamCanonicalizationError) as exc:
        print(
            f"ambit-lammps-native-stream-canonicalization-v01: {exc}",
            file=sys.stderr,
        )
        return 65
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
