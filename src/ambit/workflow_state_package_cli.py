"""CLI for atomic production workflow-state materialization and replay."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from .workflow_state_package import (
    WorkflowStatePackageError,
    materialize_workflow_state_package,
    verify_workflow_state_package,
)
from .storage.json_workflow_state import encode_workflow_state_timeline


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ambit-package-workflow-state-v01")
    actions = parser.add_subparsers(dest="action", required=True)
    create = actions.add_parser("create")
    create.add_argument("source_stream", type=Path)
    create.add_argument("destination", type=Path)
    create.add_argument("--source-sha256", required=True)
    create.add_argument("--run-id", required=True)
    create.add_argument("--clock-domain-id", required=True)
    create.add_argument("--reconstructor", required=True, type=Path)
    verify = actions.add_parser("verify")
    verify.add_argument("directory", type=Path)
    verify.add_argument("--reconstructor", required=True, type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.action == "create":
            created = materialize_workflow_state_package(
                source_stream=arguments.source_stream,
                expected_source_sha256=arguments.source_sha256,
                destination=arguments.destination,
                run_id=arguments.run_id,
                clock_domain_id=arguments.clock_domain_id,
                reconstructor_path=arguments.reconstructor,
            )
            result = verify_workflow_state_package(
                directory=arguments.destination,
                reconstructor_path=arguments.reconstructor,
            )
            if created.timeline != result.timeline:
                raise WorkflowStatePackageError(
                    "created and replayed timelines disagree"
                )
        else:
            result = verify_workflow_state_package(
                directory=arguments.directory,
                reconstructor_path=arguments.reconstructor,
            )
    except (FileExistsError, OSError, TypeError, ValueError) as exc:
        print(f"ambit-package-workflow-state-v01: {exc}", file=sys.stderr)
        return 65
    print(
        json.dumps(
            {
                "destination": str(result.directory),
                "run_id": result.timeline.run_id,
                "intervals": len(result.timeline.intervals),
                "timeline_sha256": hashlib.sha256(
                    encode_workflow_state_timeline(result.timeline)
                ).hexdigest(),
                "verification": "pass",
            },
            sort_keys=True,
            separators=(",", ":"),
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
