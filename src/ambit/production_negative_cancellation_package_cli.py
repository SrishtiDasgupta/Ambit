"""CLI for creating and replaying the source-bound N05 package."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from .production_negative_cancellation_package import (
    ProductionNegativeCancellationPackage,
    ProductionNegativeCancellationPackageError,
    materialize_production_negative_cancellation_package,
    verify_production_negative_cancellation_package,
)


def _common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--verifier", type=Path, required=True)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-package-production-negative-cancellation-v01"
    )
    actions = parser.add_subparsers(dest="action", required=True)
    create = actions.add_parser("create")
    create.add_argument("source", type=Path)
    create.add_argument("destination", type=Path)
    _common(create)
    verify = actions.add_parser("verify")
    verify.add_argument("directory", type=Path)
    _common(verify)
    return parser


def _report(
    package: ProductionNegativeCancellationPackage,
) -> dict[str, object]:
    result = package.result
    return {
        "destination": str(package.directory),
        "cell": result.cell.value,
        "source": result.source.value,
        "observed_outcome": result.observed_outcome.value,
        "disposition": result.disposition.value,
        "run_id": package.source.evidence.run_id,
        "job_id": package.source.evidence.job_id,
        "step_id": package.source.evidence.step_id,
        "accounting_attempts": package.source.accounting_attempts,
        "source_manifest_sha256": package.source.source_manifest_sha256,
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
            created = materialize_production_negative_cancellation_package(
                cancellation_source=arguments.source,
                verifier_path=arguments.verifier,
                destination=arguments.destination,
            )
            result = verify_production_negative_cancellation_package(
                directory=arguments.destination,
                verifier_path=arguments.verifier,
            )
            if created != result:
                raise ProductionNegativeCancellationPackageError(
                    "created and replayed N05 packages disagree"
                )
        else:
            result = verify_production_negative_cancellation_package(
                directory=arguments.directory,
                verifier_path=arguments.verifier,
            )
    except (FileExistsError, OSError, TypeError, ValueError) as exc:
        print(
            f"ambit-package-production-negative-cancellation-v01: {exc}",
            file=sys.stderr,
        )
        return 65
    print(json.dumps(_report(result), separators=(",", ":"), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
