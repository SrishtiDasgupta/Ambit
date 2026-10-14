"""CLI for source-bound Apptainer channel admission."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .apptainer_channel_qualification_binding import (
    ApptainerChannelImplementationSources,
    ApptainerChannelQualificationBindingError,
    materialize_apptainer_channel_qualification_binding,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ambit-bind-apptainer-channel-v01")
    parser.add_argument("capture_root", type=Path)
    parser.add_argument("destination", type=Path)
    for name in (
        "capture-materializer",
        "observation-schema",
        "observation-codec",
        "projection-validator",
        "projection-codec",
        "outcome-codec",
    ):
        parser.add_argument(f"--{name}", required=True, type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        result = materialize_apptainer_channel_qualification_binding(
            capture_root=arguments.capture_root,
            destination=arguments.destination,
            implementation=ApptainerChannelImplementationSources(
                capture_materializer=arguments.capture_materializer,
                observation_schema=arguments.observation_schema,
                observation_codec=arguments.observation_codec,
                projection_validator=arguments.projection_validator,
                projection_codec=arguments.projection_codec,
                outcome_codec=arguments.outcome_codec,
            ),
        )
    except (ApptainerChannelQualificationBindingError, FileExistsError) as exc:
        print(f"ambit-bind-apptainer-channel-v01: {exc}", file=sys.stderr)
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
