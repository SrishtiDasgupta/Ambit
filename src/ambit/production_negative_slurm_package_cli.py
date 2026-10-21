"""CLI for independently replayed N01--N04 Slurm cell packages."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from .production_negative_slurm_package import (
    materialize_production_negative_slurm_package,
    verify_production_negative_slurm_source,
    verify_production_negative_slurm_package,
)
from .schemas.production_negative_acceptance import (
    NegativeAcceptanceCell,
    NegativeAcceptanceSource,
)


_CELL_CHOICES = tuple(
    item.value
    for item in (
        NegativeAcceptanceCell.DELAYED_TERMINAL_ACCOUNTING,
        NegativeAcceptanceCell.EXHAUSTED_TERMINAL_ACCOUNTING,
        NegativeAcceptanceCell.VERIFIED_EMPTY_FINAL_JOB,
        NegativeAcceptanceCell.TERMINAL_SOURCE_SUBSTITUTION,
    )
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-verify-production-negative-slurm-v01"
    )
    actions = parser.add_subparsers(dest="action", required=True)
    create = actions.add_parser("create")
    create.add_argument("cell", choices=_CELL_CHOICES)
    create.add_argument("slurm_source", type=Path)
    create.add_argument("destination", type=Path)
    create.add_argument(
        "--source",
        choices=tuple(item.value for item in NegativeAcceptanceSource),
        required=True,
    )
    create.add_argument("--verifier", type=Path, required=True)
    source = actions.add_parser("verify-source")
    source.add_argument("cell", choices=_CELL_CHOICES)
    source.add_argument("slurm_source", type=Path)
    source.add_argument(
        "--source",
        choices=tuple(item.value for item in NegativeAcceptanceSource),
        required=True,
    )
    source.add_argument("--verifier", type=Path, required=True)
    verify = actions.add_parser("verify")
    verify.add_argument("directory", type=Path)
    verify.add_argument("--verifier", type=Path, required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.action == "create":
            created = materialize_production_negative_slurm_package(
                cell=NegativeAcceptanceCell(arguments.cell),
                slurm_source=arguments.slurm_source,
                source=NegativeAcceptanceSource(arguments.source),
                verifier_path=arguments.verifier,
                destination=arguments.destination,
            )
            result = verify_production_negative_slurm_package(
                directory=arguments.destination,
                verifier_path=arguments.verifier,
            )
            if created.verification != result.verification:
                raise ValueError("created and replayed cell results disagree")
        elif arguments.action == "verify-source":
            verification = verify_production_negative_slurm_source(
                cell=NegativeAcceptanceCell(arguments.cell),
                slurm_source=arguments.slurm_source,
                source=NegativeAcceptanceSource(arguments.source),
                verifier_path=arguments.verifier,
            )
            observed = verification.result
            print(
                json.dumps(
                    {
                        "source_root": str(arguments.slurm_source),
                        "cell": observed.cell.value,
                        "source": observed.source.value,
                        "observed_outcome": observed.observed_outcome.value,
                        "disposition": observed.disposition.value,
                        "evidence_sha256": observed.evidence_sha256,
                        "verifier_sha256": observed.verifier_sha256,
                        "verification": "pass",
                    },
                    separators=(",", ":"),
                    sort_keys=True,
                )
            )
            return 0
        else:
            result = verify_production_negative_slurm_package(
                directory=arguments.directory,
                verifier_path=arguments.verifier,
            )
    except (FileExistsError, OSError, TypeError, ValueError) as exc:
        print(
            f"ambit-verify-production-negative-slurm-v01: {exc}",
            file=sys.stderr,
        )
        return 65
    observed = result.verification.result
    print(
        json.dumps(
            {
                "destination": str(result.directory),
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
