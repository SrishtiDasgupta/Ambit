"""CLI for the source-bound production negative-acceptance G10 package."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from .production_negative_acceptance_readiness_package import (
    materialize_production_negative_acceptance_readiness_package,
    verify_production_negative_acceptance_readiness_package,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-bind-production-negative-acceptance-readiness-v01"
    )
    actions = parser.add_subparsers(dest="action", required=True)
    create = actions.add_parser("create")
    create.add_argument("source_package", type=Path)
    create.add_argument("destination", type=Path)
    verify = actions.add_parser("verify")
    verify.add_argument("directory", type=Path)
    verify.add_argument("source_package", type=Path)
    for action in (create, verify):
        action.add_argument("--source-manifest-sha256", required=True)
        action.add_argument("--compatibility-epoch", required=True)
        action.add_argument("--artifact-id", required=True)
        action.add_argument("--evaluator", required=True, type=Path)
        action.add_argument("--adapter", required=True, type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    common = {
        "source_package": arguments.source_package,
        "source_manifest_sha256": arguments.source_manifest_sha256,
        "expected_compatibility_epoch": arguments.compatibility_epoch,
        "artifact_id": arguments.artifact_id,
        "evaluator_path": arguments.evaluator,
        "adapter_path": arguments.adapter,
    }
    try:
        if arguments.action == "create":
            package = materialize_production_negative_acceptance_readiness_package(
                destination=arguments.destination, **common
            )
        else:
            package = verify_production_negative_acceptance_readiness_package(
                directory=arguments.directory, **common
            )
    except (FileExistsError, OSError, TypeError, ValueError) as exc:
        print(
            f"ambit-bind-production-negative-acceptance-readiness-v01: {exc}",
            file=sys.stderr,
        )
        return 65
    print(
        json.dumps(
            {
                "artifact_id": package.artifact.artifact_id,
                "artifact_sha256": package.artifact.sha256,
                "destination": str(package.directory),
                "disposition": package.assessment.disposition.value,
                "gate": package.assessment.gate.value,
                "manifest_sha256": hashlib.sha256(
                    (package.directory / "SHA256SUMS").read_bytes()
                ).hexdigest(),
                "verification": "pass",
            },
            separators=(",", ":"),
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
