"""CLI for source-bound Slurm channel admission."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .slurm_channel_qualification_binding import (
    SlurmChannelImplementationSources,
    SlurmChannelQualificationBindingError,
    materialize_slurm_channel_qualification_binding,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ambit-bind-slurm-channel-v01")
    parser.add_argument("reconciliation_root", type=Path)
    parser.add_argument("destination", type=Path)
    for name in (
        "channel-adapter",
        "reconciliation-runner",
        "reconciliation-semantics",
        "reconciliation-artifact-schema",
        "reconciliation-schema",
        "reconciliation-report-schema",
        "normalized-snapshot-schema",
        "snapshot-schema",
        "reconciliation-codec",
        "outcome-schema",
        "outcome-codec",
    ):
        parser.add_argument(f"--{name}", required=True, type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        result = materialize_slurm_channel_qualification_binding(
            reconciliation_root=arguments.reconciliation_root,
            destination=arguments.destination,
            implementation=SlurmChannelImplementationSources(
                channel_adapter=arguments.channel_adapter,
                reconciliation_runner=arguments.reconciliation_runner,
                reconciliation_semantics=arguments.reconciliation_semantics,
                reconciliation_artifact_schema=(
                    arguments.reconciliation_artifact_schema
                ),
                reconciliation_schema=arguments.reconciliation_schema,
                reconciliation_report_schema=(
                    arguments.reconciliation_report_schema
                ),
                normalized_snapshot_schema=arguments.normalized_snapshot_schema,
                snapshot_schema=arguments.snapshot_schema,
                reconciliation_codec=arguments.reconciliation_codec,
                outcome_schema=arguments.outcome_schema,
                outcome_codec=arguments.outcome_codec,
            ),
        )
    except (SlurmChannelQualificationBindingError, FileExistsError) as exc:
        print(f"ambit-bind-slurm-channel-v01: {exc}", file=sys.stderr)
        return 65
    print(
        json.dumps(
            {
                "channel": result.binding.channel.value,
                "destination": str(arguments.destination),
                "implementation_sha256": result.binding.implementation_sha256,
                "qualification_run_id": result.binding.qualification_run_id,
                "source_evidence_sha256": result.binding.source_evidence_sha256,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
