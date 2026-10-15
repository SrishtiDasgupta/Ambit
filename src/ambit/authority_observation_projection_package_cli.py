"""CLI for atomic authority-observation projection and replay."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from .authority_observation_projection_package import (
    AuthorityObservationProjectionPackageError,
    materialize_authority_observation_projection,
    verify_authority_observation_projection,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ambit-package-authority-observations-v01")
    actions = parser.add_subparsers(dest="action", required=True)
    create = actions.add_parser("create")
    create.add_argument(
        "channel", choices=("canonical", "filesystem", "network")
    )
    create.add_argument("operation_stream", type=Path)
    create.add_argument("operation_bindings", type=Path)
    create.add_argument("destination", type=Path)
    create.add_argument("--operation-stream-sha256", required=True)
    create.add_argument("--operation-bindings-sha256", required=True)
    create.add_argument("--contract-task-id", required=True)
    create.add_argument("--task-vertex-id", required=True)
    create.add_argument("--projector", required=True, type=Path)
    verify = actions.add_parser("verify")
    verify.add_argument("directory", type=Path)
    verify.add_argument("--projector", required=True, type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.action == "create":
            created = materialize_authority_observation_projection(
                channel=arguments.channel,
                operation_stream=arguments.operation_stream,
                operation_bindings=arguments.operation_bindings,
                expected_operation_stream_sha256=(
                    arguments.operation_stream_sha256
                ),
                expected_operation_bindings_sha256=(
                    arguments.operation_bindings_sha256
                ),
                destination=arguments.destination,
                contract_task_id=arguments.contract_task_id,
                task_vertex_id=arguments.task_vertex_id,
                projector_path=arguments.projector,
            )
            result = verify_authority_observation_projection(
                directory=arguments.destination,
                projector_path=arguments.projector,
            )
            if created.observations != result.observations:
                raise AuthorityObservationProjectionPackageError(
                    "created and replayed observations disagree"
                )
        else:
            result = verify_authority_observation_projection(
                directory=arguments.directory,
                projector_path=arguments.projector,
            )
    except (FileExistsError, OSError, TypeError, ValueError) as exc:
        print(f"ambit-package-authority-observations-v01: {exc}", file=sys.stderr)
        return 65
    provenance = json.loads(
        (result.directory / "authority-observation-projection-provenance.json")
        .read_bytes()
    )
    observations = result.directory / "authority-observations.jsonl"
    print(
        json.dumps(
            {
                "destination": str(result.directory),
                "channel": provenance["channel"],
                "run_id": provenance["run_id"],
                "contract_task_id": provenance["contract_task_id"],
                "task_vertex_id": provenance["task_vertex_id"],
                "observations": len(result.observations),
                "observations_sha256": hashlib.sha256(
                    observations.read_bytes()
                ).hexdigest(),
                "manifest_sha256": hashlib.sha256(
                    (result.directory / "SHA256SUMS").read_bytes()
                ).hexdigest(),
                "verification": "pass",
            },
            sort_keys=True,
            separators=(",", ":"),
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
