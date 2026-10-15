"""Independent replay CLI for a sealed production workflow-state source."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

from .production_workflow_state_source import (
    ProductionWorkflowStateSourceError,
    verify_production_workflow_state_source,
)

_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-verify-production-workflow-state-source-v01"
    )
    actions = parser.add_subparsers(dest="action", required=True)
    verify = actions.add_parser("verify")
    verify.add_argument("directory", type=Path)
    verify.add_argument("--coordinator-sha256", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        source = verify_production_workflow_state_source(arguments.directory)
        if (
            _SHA256.fullmatch(arguments.coordinator_sha256) is None
            or source.controller.canonical_identity
            != "production-seven-channel-coordinator-sha256:"
            f"{arguments.coordinator_sha256}"
        ):
            raise ProductionWorkflowStateSourceError(
                "workflow-state coordinator identity disagrees"
            )
        manifest_sha256 = hashlib.sha256(
            (source.directory / "SHA256SUMS").read_bytes()
        ).hexdigest()
    except (
        OSError,
        TypeError,
        ValueError,
        ProductionWorkflowStateSourceError,
    ) as exc:
        print(
            f"ambit-verify-production-workflow-state-source-v01: {exc}",
            file=sys.stderr,
        )
        return 65
    print(
        json.dumps(
            {
                "clock_domain_id": source.clock_domain_id,
                "destination": str(source.directory),
                "manifest_sha256": manifest_sha256,
                "records": len(source.records),
                "run_id": source.run_id,
                "verification": "pass",
            },
            sort_keys=True,
            separators=(",", ":"),
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
