"""CLI for the source-bound LAMMPS portable-verification receipt."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .lammps_portable_verification import (
    LammpsPortableVerificationError,
    create_lammps_portable_verification,
    verify_lammps_portable_verification,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ambit-lammps-portable-verification-v01")
    subparsers = parser.add_subparsers(dest="action", required=True)
    create = subparsers.add_parser("create")
    create.add_argument("qualification_id")
    create.add_argument("repository_root", type=Path)
    create.add_argument("junit", type=Path)
    create.add_argument("pytest_exit_code", type=int)
    create.add_argument("destination", type=Path)
    verify = subparsers.add_parser("verify")
    verify.add_argument("destination", type=Path)
    verify.add_argument("--repository-root", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.action == "create":
            result = create_lammps_portable_verification(
                qualification_id=arguments.qualification_id,
                repository_root=arguments.repository_root,
                junit_path=arguments.junit,
                pytest_exit_code=arguments.pytest_exit_code,
                destination=arguments.destination,
            )
        else:
            result = verify_lammps_portable_verification(
                arguments.destination, repository_root=arguments.repository_root
            )
    except (LammpsPortableVerificationError, OSError) as exc:
        print(f"ambit-lammps-portable-verification-v01: {exc}", file=sys.stderr)
        return 65
    print(json.dumps(result, allow_nan=False, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
