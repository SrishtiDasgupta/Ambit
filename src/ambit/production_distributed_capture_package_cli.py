"""CLI for source-bound distributed-capture coordination packages."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

from .production_distributed_capture_package import (
    ProductionDistributedCaptureImplementationSources,
    materialize_production_distributed_capture_package,
    verify_production_distributed_capture_package,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-package-distributed-capture-v01"
    )
    actions = parser.add_subparsers(dest="action", required=True)
    create = actions.add_parser("create")
    create.add_argument("plan", type=Path)
    create.add_argument("destination", type=Path)
    create.add_argument("--registration", action="append", default=[], type=Path)
    create.add_argument("--failure", action="append", default=[], type=Path)
    create.add_argument("--terminal", action="append", default=[], type=Path)
    create.add_argument("--observed-authorization", required=True, type=Path)
    create.add_argument("--assessed-at-utc", required=True)
    create.add_argument("--finished-at-utc")
    verify = actions.add_parser("verify")
    verify.add_argument("directory", type=Path)
    for action in (create, verify):
        action.add_argument("--plan-sha256", required=True)
        for role in ("coordinator", "schema", "codec", "packager"):
            action.add_argument(f"--{role}", required=True, type=Path)
            action.add_argument(f"--{role}-sha256", required=True)
    return parser


def _implementations(arguments: argparse.Namespace) -> ProductionDistributedCaptureImplementationSources:
    return ProductionDistributedCaptureImplementationSources(
        coordinator=arguments.coordinator,
        coordinator_sha256=arguments.coordinator_sha256,
        schema=arguments.schema,
        schema_sha256=arguments.schema_sha256,
        codec=arguments.codec,
        codec_sha256=arguments.codec_sha256,
        packager=arguments.packager,
        packager_sha256=arguments.packager_sha256,
    )


def _time(value: str) -> datetime:
    if not value.endswith("Z"):
        raise ValueError("assessment time must use UTC")
    return datetime.fromisoformat(value[:-1] + "+00:00")


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        implementations = _implementations(arguments)
        if arguments.action == "create":
            package = materialize_production_distributed_capture_package(
                plan_path=arguments.plan,
                expected_plan_sha256=arguments.plan_sha256,
                registration_paths=tuple(arguments.registration),
                failure_paths=tuple(arguments.failure),
                terminal_paths=tuple(arguments.terminal),
                observed_authorization_path=arguments.observed_authorization,
                implementations=implementations,
                assessed_at_utc=_time(arguments.assessed_at_utc),
                finished_at_utc=(
                    _time(arguments.finished_at_utc)
                    if arguments.finished_at_utc is not None
                    else None
                ),
                destination=arguments.destination,
            )
        else:
            package = verify_production_distributed_capture_package(
                directory=arguments.directory,
                expected_plan_sha256=arguments.plan_sha256,
                implementations=implementations,
            )
    except (FileExistsError, OSError, TypeError, ValueError) as exc:
        print(f"ambit-package-distributed-capture-v01: {exc}", file=sys.stderr)
        return 65
    print(
        json.dumps(
            {
                "authorized": package.authorization is not None,
                "destination": str(package.directory),
                "manifest_sha256": hashlib.sha256(
                    (package.directory / "SHA256SUMS").read_bytes()
                ).hexdigest(),
                "run_id": package.plan.run_id,
                "qualified": (
                    package.outcome.qualified
                    if package.outcome is not None
                    else None
                ),
                "verification": "pass",
            },
            separators=(",", ":"),
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
