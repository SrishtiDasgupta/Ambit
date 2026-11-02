"""CLI for source-bound LAMMPS controller evidence receipts."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .lammps_controller_evidence_binding import (
    LammpsControllerEvidenceBindingError,
    LammpsControllerRecordBindingSource,
    materialize_lammps_controller_evidence_binding,
    verify_lammps_controller_evidence_binding,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-lammps-controller-evidence-binding-v01"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create")
    create.add_argument("--role", required=True)
    create.add_argument("--qualification-root", type=Path, required=True)
    create.add_argument(
        "--qualification-preservation-root", type=Path, required=True
    )
    create.add_argument(
        "--controller-record",
        nargs=2,
        action="append",
        metavar=("SOURCE", "PRESERVATION"),
        default=[],
    )
    create.add_argument("--destination", type=Path, required=True)
    verify = commands.add_parser("verify")
    verify.add_argument("--directory", type=Path, required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.command == "create":
            package = materialize_lammps_controller_evidence_binding(
                role=arguments.role,
                qualification_root=arguments.qualification_root,
                qualification_preservation_root=(
                    arguments.qualification_preservation_root
                ),
                controller_records=tuple(
                    LammpsControllerRecordBindingSource(
                        Path(source), Path(preservation)
                    )
                    for source, preservation in arguments.controller_record
                ),
                destination=arguments.destination,
            )
        else:
            package = verify_lammps_controller_evidence_binding(
                arguments.directory
            )
    except LammpsControllerEvidenceBindingError as exc:
        print(
            f"ambit-lammps-controller-evidence-binding-v01: {exc}",
            file=sys.stderr,
        )
        return 65
    print(
        json.dumps(
            {
                "destination": str(package.directory),
                "role": package.receipt["role"],
                "qualification_manifest_sha256": package.receipt[
                    "qualification_manifest_sha256"
                ],
                "verification": "pass",
            },
            sort_keys=True,
            separators=(",", ":"),
        )
    )
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
