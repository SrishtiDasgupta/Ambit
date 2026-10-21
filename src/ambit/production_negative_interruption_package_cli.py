"""CLI for the production-bound N08 interrupted-publication package."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from .production_negative_interruption_package import (
    ProductionNegativeInterruptionPackage,
    ProductionNegativeInterruptionPackageError,
    materialize_production_negative_interruption_package,
    verify_production_negative_interruption_package,
)
from .production_sensor_bundle_package import (
    PRODUCTION_SENSOR_BUNDLE_PUBLICATION_MILESTONES_V01,
)


def _common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--target-verifier", type=Path, required=True)
    parser.add_argument("--verifier", type=Path, required=True)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-verify-production-negative-interruption-v01"
    )
    actions = parser.add_subparsers(dest="action", required=True)
    create = actions.add_parser("create")
    create.add_argument("destination", type=Path)
    for milestone in PRODUCTION_SENSOR_BUNDLE_PUBLICATION_MILESTONES_V01:
        create.add_argument(f"--{milestone}-partial", type=Path, required=True)
        create.add_argument(f"--{milestone}-intended", type=Path, required=True)
        create.add_argument(f"--{milestone}-redispatch", type=Path, required=True)
    _common(create)
    verify = actions.add_parser("verify")
    verify.add_argument("directory", type=Path)
    _common(verify)
    return parser


def _report(
    package: ProductionNegativeInterruptionPackage,
) -> dict[str, object]:
    observed = package.result
    return {
        "destination": str(package.directory),
        "cell": observed.cell.value,
        "source": observed.source.value,
        "observed_outcome": observed.observed_outcome.value,
        "disposition": observed.disposition.value,
        "milestones": [item.milestone for item in package.inspections],
        "evidence_sha256": observed.evidence_sha256,
        "verifier_sha256": observed.verifier_sha256,
        "manifest_sha256": hashlib.sha256(
            (package.directory / "SHA256SUMS").read_bytes()
        ).hexdigest(),
        "verification": "pass",
    }


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.action == "create":
            interrupted_sources = tuple(
                (
                    milestone,
                    getattr(arguments, f"{milestone.replace('-', '_')}_partial"),
                    getattr(arguments, f"{milestone.replace('-', '_')}_intended"),
                    getattr(arguments, f"{milestone.replace('-', '_')}_redispatch"),
                )
                for milestone in PRODUCTION_SENSOR_BUNDLE_PUBLICATION_MILESTONES_V01
            )
            created = materialize_production_negative_interruption_package(
                interrupted_sources=interrupted_sources,
                target_verifier_path=arguments.target_verifier,
                verifier_path=arguments.verifier,
                destination=arguments.destination,
            )
            result = verify_production_negative_interruption_package(
                directory=arguments.destination,
                target_verifier_path=arguments.target_verifier,
                verifier_path=arguments.verifier,
            )
            if created != result:
                raise ProductionNegativeInterruptionPackageError(
                    "created and replayed N08 packages disagree"
                )
        else:
            result = verify_production_negative_interruption_package(
                directory=arguments.directory,
                target_verifier_path=arguments.target_verifier,
                verifier_path=arguments.verifier,
            )
    except (FileExistsError, OSError, TypeError, ValueError) as exc:
        print(
            f"ambit-verify-production-negative-interruption-v01: {exc}",
            file=sys.stderr,
        )
        return 65
    print(json.dumps(_report(result), separators=(",", ":"), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
