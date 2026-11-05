"""CLI for topology-generic authority-observation federation packages."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .authority_observation_federation_package import (
    AuthorityObservationFederationPackageError,
    materialize_authority_observation_federation,
    verify_authority_observation_federation,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-authority-observation-federation-v01"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    create = subparsers.add_parser("create")
    create.add_argument("destination", type=Path)
    create.add_argument("--projection", action="append", required=True, type=Path)
    create.add_argument("--projector", required=True, type=Path)
    create.add_argument("--assembler", required=True, type=Path)
    verify = subparsers.add_parser("verify")
    verify.add_argument("directory", type=Path)
    verify.add_argument("--projector", required=True, type=Path)
    verify.add_argument("--assembler", required=True, type=Path)
    return parser


def _report(value) -> str:
    return json.dumps(
        {
            "channel_counts": dict(value.channel_counts),
            "manifest_sha256": value.manifest_sha256,
            "observation_count": len(value.observations),
            "output": str(value.directory),
            "projection_count": value.projection_count,
            "task_vertex_count": value.task_vertex_count,
            "verification": "pass",
        },
        sort_keys=True,
        separators=(",", ":"),
    )


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.command == "create":
            result = materialize_authority_observation_federation(
                projections=tuple(arguments.projection),
                destination=arguments.destination,
                projector_path=arguments.projector,
                assembler_path=arguments.assembler,
            )
        else:
            result = verify_authority_observation_federation(
                directory=arguments.directory,
                projector_path=arguments.projector,
                assembler_path=arguments.assembler,
            )
    except (
        AuthorityObservationFederationPackageError,
        FileExistsError,
        OSError,
        TypeError,
        ValueError,
    ) as exc:
        print(f"ambit-authority-observation-federation-v01: {exc}", file=sys.stderr)
        return 65
    print(_report(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

