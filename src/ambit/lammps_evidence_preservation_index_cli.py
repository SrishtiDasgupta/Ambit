"""CLI for the final-task LAMMPS preservation index."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .lammps_evidence_preservation_index import (
    LammpsEvidencePreservationIndexError,
    create_lammps_evidence_preservation_index,
    verify_lammps_evidence_preservation_index,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ambit-lammps-evidence-preservation-index-v01")
    commands = parser.add_subparsers(dest="action", required=True)
    create = commands.add_parser("create")
    create.add_argument("qualification_id")
    create.add_argument("configuration", type=Path)
    create.add_argument("destination", type=Path)
    verify = commands.add_parser("verify")
    verify.add_argument("destination", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.action == "verify":
            result = verify_lammps_evidence_preservation_index(arguments.destination)
        else:
            configuration = json.loads(arguments.configuration.read_bytes())
            if not isinstance(configuration, dict):
                raise LammpsEvidencePreservationIndexError("index configuration is invalid")
            direct = configuration.get("direct_preservations")
            bindings = configuration.get("controller_bindings")
            if (
                not isinstance(direct, dict)
                or not isinstance(bindings, dict)
                or any(
                    not isinstance(key, str) or not isinstance(value, str)
                    for key, value in (*direct.items(), *bindings.items())
                )
            ):
                raise LammpsEvidencePreservationIndexError("index configuration is invalid")
            result = create_lammps_evidence_preservation_index(
                qualification_id=arguments.qualification_id,
                direct_preservations={key: Path(value) for key, value in direct.items()},
                controller_bindings={key: Path(value) for key, value in bindings.items()},
                destination=arguments.destination,
            )
    except (LammpsEvidencePreservationIndexError, OSError, ValueError) as exc:
        print(f"ambit-lammps-evidence-preservation-index-v01: {exc}", file=sys.stderr)
        return 65
    print(json.dumps(result, allow_nan=False, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
