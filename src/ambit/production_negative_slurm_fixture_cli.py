"""Root-only CLI for source-bound production Slurm N01--N04 fixtures."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .production_negative_slurm_fixture import (
    materialize_production_negative_slurm_fixture,
    verify_production_negative_slurm_fixture,
)
from .schemas.production_negative_acceptance import NegativeAcceptanceCell


_CELL_CHOICES = tuple(
    cell.value
    for cell in (
        NegativeAcceptanceCell.DELAYED_TERMINAL_ACCOUNTING,
        NegativeAcceptanceCell.EXHAUSTED_TERMINAL_ACCOUNTING,
        NegativeAcceptanceCell.VERIFIED_EMPTY_FINAL_JOB,
        NegativeAcceptanceCell.TERMINAL_SOURCE_SUBSTITUTION,
    )
)


def _positive(value: str) -> int:
    try:
        result = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if result < 1:
        raise argparse.ArgumentTypeError("must be positive")
    return result


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-materialize-production-negative-slurm-fixture-v01"
    )
    actions = parser.add_subparsers(dest="action", required=True)
    create = actions.add_parser("create")
    create.add_argument("cell", choices=_CELL_CHOICES)
    create.add_argument("coordination_root", type=Path)
    create.add_argument("compatibility_manifest", type=Path)
    create.add_argument("destination", type=Path)
    create.add_argument("--workload-observation-relative-path", required=True)
    create.add_argument("--handoff-relative-path", required=True)
    create.add_argument("--scontrol", type=Path, required=True)
    create.add_argument("--scontrol-sha256", required=True)
    create.add_argument("--sacct", type=Path, required=True)
    create.add_argument("--sacct-sha256", required=True)
    create.add_argument("--cluster-name", required=True)
    create.add_argument("--slurm-version", required=True)
    create.add_argument("--collector-host", required=True)
    create.add_argument("--command-uid", type=_positive, required=True)
    create.add_argument("--command-gid", type=_positive, required=True)
    create.add_argument("--generator", type=Path, required=True)
    create.add_argument("--verifier", type=Path, required=True)
    create.add_argument("--command-timeout-seconds", type=_positive, default=10)
    verify = actions.add_parser("verify")
    verify.add_argument("directory", type=Path)
    verify.add_argument("--generator", type=Path, required=True)
    verify.add_argument("--verifier", type=Path, required=True)
    return parser


def _report(result) -> str:
    observed = result.verification.result
    return json.dumps(
        {
            "source_root": str(result.directory),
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


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.action == "create":
            if os.geteuid() != 0:
                raise PermissionError("trusted fixture materialization must run as root")
            result = materialize_production_negative_slurm_fixture(
                cell=NegativeAcceptanceCell(arguments.cell),
                coordination_root=arguments.coordination_root,
                compatibility_manifest_path=arguments.compatibility_manifest,
                workload_observation_relative_path=(
                    arguments.workload_observation_relative_path
                ),
                handoff_relative_path=arguments.handoff_relative_path,
                destination=arguments.destination,
                scontrol_path=arguments.scontrol,
                scontrol_sha256=arguments.scontrol_sha256,
                sacct_path=arguments.sacct,
                sacct_sha256=arguments.sacct_sha256,
                cluster_name=arguments.cluster_name,
                slurm_version=arguments.slurm_version,
                collector_host=arguments.collector_host,
                command_uid=arguments.command_uid,
                command_gid=arguments.command_gid,
                generator_path=arguments.generator,
                verifier_path=arguments.verifier,
                command_timeout_seconds=arguments.command_timeout_seconds,
            )
        else:
            result = verify_production_negative_slurm_fixture(
                directory=arguments.directory,
                generator_path=arguments.generator,
                verifier_path=arguments.verifier,
            )
    except (OSError, TypeError, ValueError) as exc:
        print(
            f"ambit-materialize-production-negative-slurm-fixture-v01: {exc}",
            file=sys.stderr,
        )
        return 65
    print(_report(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
