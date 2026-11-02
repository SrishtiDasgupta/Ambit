"""CLI for LAMMPS-specific experiment-epoch admission and replay."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from .lammps_experiment_epoch_admission_package import (
    LammpsExperimentEpochAdmissionPackageError,
    LammpsExperimentEpochEvidenceSource,
    materialize_lammps_experiment_epoch_admission,
    verify_lammps_experiment_epoch_admission,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ambit-admit-lammps-experiment-epoch-v01")
    actions = parser.add_subparsers(dest="action", required=True)
    create = actions.add_parser("create")
    create.add_argument("epoch_id")
    create.add_argument("compatibility_epoch")
    create.add_argument("destination", type=Path)
    create.add_argument("--adapter", required=True, type=Path)
    create.add_argument("--package", required=True, type=Path)
    create.add_argument("--cli", required=True, type=Path)
    create.add_argument("--readiness-package", required=True, type=Path)
    create.add_argument("--evaluator", required=True, type=Path)
    create.add_argument(
        "--evidence-source",
        action="append",
        nargs=2,
        required=True,
        metavar=("ROLE", "PATH"),
    )
    verify = actions.add_parser("verify")
    verify.add_argument("directory", type=Path)
    verify.add_argument("--adapter", required=True, type=Path)
    verify.add_argument("--package", required=True, type=Path)
    verify.add_argument("--cli", required=True, type=Path)
    verify.add_argument("--readiness-package", required=True, type=Path)
    verify.add_argument("--evaluator", required=True, type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.action == "create":
            result = materialize_lammps_experiment_epoch_admission(
                epoch_id=arguments.epoch_id,
                compatibility_epoch=arguments.compatibility_epoch,
                evidence_sources=tuple(
                    LammpsExperimentEpochEvidenceSource(role, Path(path))
                    for role, path in arguments.evidence_source
                ),
                adapter_path=arguments.adapter,
                package_path=arguments.package,
                cli_path=arguments.cli,
                readiness_package_path=arguments.readiness_package,
                evaluator_path=arguments.evaluator,
                destination=arguments.destination,
            )
            replayed = verify_lammps_experiment_epoch_admission(
                directory=arguments.destination,
                adapter_path=arguments.adapter,
                package_path=arguments.package,
                cli_path=arguments.cli,
                readiness_package_path=arguments.readiness_package,
                evaluator_path=arguments.evaluator,
            )
            if result.decision != replayed.decision:
                raise LammpsExperimentEpochAdmissionPackageError(
                    "created and replayed decisions disagree"
                )
        else:
            result = verify_lammps_experiment_epoch_admission(
                directory=arguments.directory,
                adapter_path=arguments.adapter,
                package_path=arguments.package,
                cli_path=arguments.cli,
                readiness_package_path=arguments.readiness_package,
                evaluator_path=arguments.evaluator,
            )
    except (FileExistsError, OSError, TypeError, ValueError) as exc:
        print(f"ambit-admit-lammps-experiment-epoch-v01: {exc}", file=sys.stderr)
        return 65
    manifest = result.directory / "SHA256SUMS"
    print(
        json.dumps(
            {
                "destination": str(result.directory),
                "epoch_id": result.decision.epoch_id,
                "compatibility_epoch": result.decision.compatibility_epoch,
                "disposition": result.decision.disposition.value,
                "passed_gates": len(result.decision.passed_gates),
                "blocked_gates": len(result.decision.blocked_gates),
                "blocker_codes": list(result.decision.blocker_codes),
                "manifest_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest(),
                "verification": "pass",
            },
            allow_nan=False,
            separators=(",", ":"),
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
