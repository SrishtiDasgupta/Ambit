"""CLI for creating and independently replaying one N06 package."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from .production_negative_timeout_package import (
    ProductionNegativeTimeoutPackage,
    ProductionNegativeTimeoutPackageError,
    materialize_production_negative_timeout_package,
    verify_production_negative_timeout_package,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-package-production-negative-timeout-v01"
    )
    actions = parser.add_subparsers(dest="action", required=True)
    create = actions.add_parser("create")
    create.add_argument("coordination_root", type=Path)
    create.add_argument("workload", type=Path)
    create.add_argument("destination", type=Path)
    create.add_argument("--workload-sha256", required=True)
    create.add_argument("--workload-timeout-seconds", required=True, type=int)
    create.add_argument("--verifier", required=True, type=Path)
    verify = actions.add_parser("verify")
    verify.add_argument("directory", type=Path)
    verify.add_argument("--verifier", required=True, type=Path)
    return parser


def _report(package: ProductionNegativeTimeoutPackage) -> dict[str, object]:
    result = package.result
    return {
        "destination": str(package.directory),
        "cell": result.cell.value,
        "source": result.source.value,
        "observed_outcome": result.observed_outcome.value,
        "disposition": result.disposition.value,
        "run_id": package.source.run_id,
        "job_id": package.source.job_id,
        "step_id": package.source.step_id,
        "workload_timeout_seconds": package.source.workload_timeout_seconds,
        "channel_event_counts": dict(package.source.channel_event_counts),
        "evidence_sha256": result.evidence_sha256,
        "verifier_sha256": result.verifier_sha256,
        "manifest_sha256": hashlib.sha256(
            (package.directory / "SHA256SUMS").read_bytes()
        ).hexdigest(),
        "verification": "pass",
    }


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.action == "create":
            created = materialize_production_negative_timeout_package(
                coordination_root=arguments.coordination_root,
                workload_path=arguments.workload,
                workload_sha256=arguments.workload_sha256,
                workload_timeout_seconds=arguments.workload_timeout_seconds,
                verifier_path=arguments.verifier,
                destination=arguments.destination,
            )
            package = verify_production_negative_timeout_package(
                arguments.destination, verifier_path=arguments.verifier
            )
            if created != package:
                raise ProductionNegativeTimeoutPackageError(
                    "created and replayed N06 packages disagree"
                )
        else:
            package = verify_production_negative_timeout_package(
                arguments.directory, verifier_path=arguments.verifier
            )
    except (OSError, TypeError, ValueError, RuntimeError) as exc:
        print(
            f"ambit-package-production-negative-timeout-v01: {exc}",
            file=sys.stderr,
        )
        return 65
    print(json.dumps(_report(package), separators=(",", ":"), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
