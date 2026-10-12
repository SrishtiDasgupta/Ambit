"""Command-line entry point for deterministic pilot-spine repeat acceptance."""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path
from typing import Sequence

from .pilot_rc1_repeat_acceptance_run import (
    PilotRC1RepeatAcceptanceRunError,
    materialize_pilot_rc1_repeat_acceptance,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-verify-pilot-rc1-repeats-v01",
        description=(
            "independently verify and replay exactly three preserved pilot-spine runs"
        ),
    )
    parser.add_argument("output", type=Path)
    parser.add_argument("runs", nargs=3, type=Path)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        result = materialize_pilot_rc1_repeat_acceptance(
            tuple(arguments.runs), arguments.output
        )
    except (
        FileExistsError,
        FileNotFoundError,
        PilotRC1RepeatAcceptanceRunError,
    ) as exc:
        print(f"ambit-verify-pilot-rc1-repeats-v01: {exc}", file=sys.stderr)
        return 65
    print(f"output={arguments.output}")
    print(f"disposition={result.disposition}")
    print(f"failures={','.join(result.failures) or 'none'}")
    print(f"repeat_count={result.repeat_count}")
    print(
        "process_event_counts="
        + ",".join(str(item) for item in result.process_event_counts)
    )
    print(
        "filesystem_event_counts="
        + ",".join(str(item) for item in result.filesystem_event_counts)
    )
    print(
        "filesystem_enriched_counts="
        + ",".join(str(item) for item in result.filesystem_enriched_counts)
    )
    print(f"compatibility_scope={result.compatibility_scope}")
    print(
        "experiment_epoch_eligible="
        + str(result.experiment_epoch_eligible).lower()
    )
    print(f"sha256={hashlib.sha256(arguments.output.read_bytes()).hexdigest()}")
    return 0 if result.disposition == "qualified" else 1


if __name__ == "__main__":
    raise SystemExit(main())
