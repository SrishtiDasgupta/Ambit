"""CLI for read-only verification of one lifecycle failure package."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from .network_channel_lifecycle_qualification import (
    NetworkChannelLifecycleQualificationError,
    NetworkChannelLifecycleScenario,
    validate_network_channel_lifecycle_failure,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ambit-verify-network-lifecycle-v01")
    parser.add_argument("run_id")
    parser.add_argument("scenario", choices=[item.value for item in NetworkChannelLifecycleScenario])
    parser.add_argument("runtime_evidence", type=Path)
    arguments = parser.parse_args(argv)
    try:
        result = validate_network_channel_lifecycle_failure(
            arguments.runtime_evidence,
            arguments.run_id,
            NetworkChannelLifecycleScenario(arguments.scenario),
        )
    except (NetworkChannelLifecycleQualificationError, OSError, ValueError) as exc:
        print(f"ambit-verify-network-lifecycle-v01: {exc}", file=sys.stderr)
        return 65
    if result.disposition != "pass":
        print(
            "ambit-verify-network-lifecycle-v01: failure evidence disagrees",
            file=sys.stderr,
        )
        return 65
    print(f"run_id={arguments.run_id}")
    print(f"scenario={result.scenario.value}")
    print("verification=pass")
    print(f"failure_code={result.failure_code}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
