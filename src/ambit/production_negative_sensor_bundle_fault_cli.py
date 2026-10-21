"""CLI for production-bound N09/N10 seven-channel package faults."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from .production_negative_sensor_bundle_fault import (
    ProductionNegativeSensorBundleFaultError,
    materialize_production_negative_sensor_bundle_fault,
    verify_production_negative_sensor_bundle_fault,
)
from .schemas.production_negative_acceptance import NegativeAcceptanceCell


_CELL_CHOICES = (
    NegativeAcceptanceCell.MISSING_EVIDENCE.value,
    NegativeAcceptanceCell.MANIFEST_CONSISTENT_SUBSTITUTION.value,
)


def _common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--target-verifier", type=Path, required=True)
    parser.add_argument("--verifier", type=Path, required=True)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-verify-production-negative-sensor-bundle-fault-v01"
    )
    actions = parser.add_subparsers(dest="action", required=True)
    create = actions.add_parser("create")
    create.add_argument("cell", choices=_CELL_CHOICES)
    create.add_argument("baseline_package", type=Path)
    create.add_argument("destination", type=Path)
    _common(create)
    verify = actions.add_parser("verify")
    verify.add_argument("directory", type=Path)
    _common(verify)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.action == "create":
            created = materialize_production_negative_sensor_bundle_fault(
                cell=NegativeAcceptanceCell(arguments.cell),
                baseline_package=arguments.baseline_package,
                target_verifier_path=arguments.target_verifier,
                verifier_path=arguments.verifier,
                destination=arguments.destination,
            )
            result = verify_production_negative_sensor_bundle_fault(
                directory=arguments.destination,
                target_verifier_path=arguments.target_verifier,
                verifier_path=arguments.verifier,
            )
            if created.verification != result.verification:
                raise ProductionNegativeSensorBundleFaultError(
                    "created and replayed sensor-bundle fault results disagree"
                )
        else:
            result = verify_production_negative_sensor_bundle_fault(
                directory=arguments.directory,
                target_verifier_path=arguments.target_verifier,
                verifier_path=arguments.verifier,
            )
    except (FileExistsError, OSError, TypeError, ValueError) as exc:
        print(
            "ambit-verify-production-negative-sensor-bundle-fault-v01: "
            f"{exc}",
            file=sys.stderr,
        )
        return 65
    observed = result.verification.result
    print(
        json.dumps(
            {
                "destination": str(result.directory),
                "target": "production-seven-channel-sensor-bundle",
                "cell": observed.cell.value,
                "source": observed.source.value,
                "observed_outcome": observed.observed_outcome.value,
                "disposition": observed.disposition.value,
                "evidence_sha256": observed.evidence_sha256,
                "verifier_sha256": observed.verifier_sha256,
                "manifest_sha256": hashlib.sha256(
                    (result.directory / "SHA256SUMS").read_bytes()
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
