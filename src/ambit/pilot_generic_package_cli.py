"""Operator command for write-once pilot-to-generic package assembly."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

from .pilot_generic_package import (
    PilotGenericPackageError,
    assemble_pilot_generic_package,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-assemble-pilot-package-v01",
        description=(
            "Validate immutable pilot evidence and publish a separate generic "
            "AMBIT evidence package."
        ),
    )
    parser.add_argument("pilot_evidence_root")
    parser.add_argument("compatibility_manifest")
    parser.add_argument("package_root")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    paths = tuple(
        Path(value)
        for value in (
            arguments.pilot_evidence_root,
            arguments.compatibility_manifest,
            arguments.package_root,
        )
    )
    if not all(path.is_absolute() for path in paths):
        print("ambit-assemble-pilot-package-v01: all paths must be absolute", file=sys.stderr)
        return 64
    try:
        result = assemble_pilot_generic_package(
            paths[0],
            paths[1],
            paths[2],
            assembled_at_utc=datetime.now(timezone.utc),
        )
    except PilotGenericPackageError as exc:
        print(f"ambit-assemble-pilot-package-v01: {exc}", file=sys.stderr)
        return 2
    print(f"package={result.package_root}")
    print(f"run_id={result.run_id}")
    print(f"source_files={result.source_file_count}")
    print(f"invocation_validation={result.invocation_validation}")
    print(f"evidence_manifest_sha256={result.evidence_manifest_sha256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
