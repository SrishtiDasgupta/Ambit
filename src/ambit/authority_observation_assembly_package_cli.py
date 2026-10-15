"""CLI for source-bound authority-observation assembly and replay."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .authority_observation_assembly_package import (
    AuthorityObservationAssemblyPackage,
    materialize_authority_observation_assembly,
    verify_authority_observation_assembly,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-assemble-authority-observations-v01"
    )
    actions = parser.add_subparsers(dest="action", required=True)
    create = actions.add_parser("create")
    create.add_argument("canonical_projection", type=Path)
    create.add_argument("filesystem_projection", type=Path)
    create.add_argument("network_projection", type=Path)
    create.add_argument("destination", type=Path)
    verify = actions.add_parser("verify")
    verify.add_argument("directory", type=Path)
    for action in (create, verify):
        action.add_argument("--projector", required=True, type=Path)
        action.add_argument("--assembler", required=True, type=Path)
    return parser


def _summary(result: AuthorityObservationAssemblyPackage) -> dict[str, object]:
    provenance = json.loads((result.directory / "provenance.json").read_bytes())
    return {
        "destination": str(result.directory),
        "run_id": provenance["run_id"],
        "contract_task_id": provenance["contract_task_id"],
        "task_vertex_id": provenance["task_vertex_id"],
        "observations": len(result.observations),
        "manifest_sha256": result.manifest_sha256,
        "verification": "pass",
    }


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.action == "create":
            created = materialize_authority_observation_assembly(
                canonical_projection=arguments.canonical_projection,
                filesystem_projection=arguments.filesystem_projection,
                network_projection=arguments.network_projection,
                destination=arguments.destination,
                projector_path=arguments.projector,
                assembler_path=arguments.assembler,
            )
            result = verify_authority_observation_assembly(
                directory=arguments.destination,
                projector_path=arguments.projector,
                assembler_path=arguments.assembler,
            )
            if created != result:
                raise ValueError("created and replayed assembly disagrees")
        else:
            result = verify_authority_observation_assembly(
                directory=arguments.directory,
                projector_path=arguments.projector,
                assembler_path=arguments.assembler,
            )
    except (FileExistsError, OSError, TypeError, ValueError) as exc:
        print(
            f"ambit-assemble-authority-observations-v01: {exc}",
            file=sys.stderr,
        )
        return 65
    print(json.dumps(_summary(result), sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
