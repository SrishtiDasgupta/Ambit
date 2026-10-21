"""CLI for creating and replaying one N07 package."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from .production_negative_collector_failure_package import (
    ProductionNegativeCollectorFailurePackage,
    ProductionNegativeCollectorFailurePackageError,
    materialize_production_negative_collector_failure_package,
    verify_production_negative_collector_failure_package,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-package-production-negative-collector-failure-v01"
    )
    actions = parser.add_subparsers(dest="action", required=True)
    create = actions.add_parser("create")
    create.add_argument("coordination_root", type=Path)
    create.add_argument("destination", type=Path)
    create.add_argument("--verifier", required=True, type=Path)
    verify = actions.add_parser("verify")
    verify.add_argument("directory", type=Path)
    verify.add_argument("--verifier", required=True, type=Path)
    return parser


def _report(package: ProductionNegativeCollectorFailurePackage) -> dict[str, object]:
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
        "failed_role": package.source.failed_role,
        "collector_pid": package.source.collector_pid,
        "recoverable_event_counts": dict(package.source.recoverable_event_counts),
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
            created = materialize_production_negative_collector_failure_package(
                coordination_root=arguments.coordination_root,
                verifier_path=arguments.verifier,
                destination=arguments.destination,
            )
            package = verify_production_negative_collector_failure_package(
                arguments.destination,
                verifier_path=arguments.verifier,
            )
            if created != package:
                raise ProductionNegativeCollectorFailurePackageError(
                    "created and replayed N07 packages disagree"
                )
        else:
            package = verify_production_negative_collector_failure_package(
                arguments.directory,
                verifier_path=arguments.verifier,
            )
    except (OSError, TypeError, ValueError, RuntimeError) as exc:
        print(
            f"ambit-package-production-negative-collector-failure-v01: {exc}",
            file=sys.stderr,
        )
        return 65
    print(json.dumps(_report(package), separators=(",", ":"), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
