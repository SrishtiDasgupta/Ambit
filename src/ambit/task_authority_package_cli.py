"""CLI for atomic task-authority evaluation materialization and replay."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from .task_authority_package import (
    TaskAuthorityPackageError,
    materialize_task_authority_package,
    verify_task_authority_package,
)
from .storage.json_task_authority import encode_task_authority_report


def _implementations(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--projector", required=True, type=Path)
    parser.add_argument("--assembler", required=True, type=Path)
    parser.add_argument("--evaluator", required=True, type=Path)
    parser.add_argument("--reconstructor", required=True, type=Path)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ambit-package-task-authority-v01")
    actions = parser.add_subparsers(dest="action", required=True)
    create = actions.add_parser("create")
    create.add_argument("contract", type=Path)
    create.add_argument("bindings", type=Path)
    create.add_argument("observation_assembly_package", type=Path)
    create.add_argument("workflow_state_package", type=Path)
    create.add_argument("destination", type=Path)
    create.add_argument("--observations-sha256", required=True)
    create.add_argument(
        "--observation-assembly-manifest-sha256", required=True
    )
    _implementations(create)
    verify = actions.add_parser("verify")
    verify.add_argument("directory", type=Path)
    _implementations(verify)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.action == "create":
            created = materialize_task_authority_package(
                contract_path=arguments.contract,
                bindings_path=arguments.bindings,
                observation_assembly_package=(
                    arguments.observation_assembly_package
                ),
                expected_observations_sha256=arguments.observations_sha256,
                expected_observation_assembly_manifest_sha256=(
                    arguments.observation_assembly_manifest_sha256
                ),
                workflow_state_package=arguments.workflow_state_package,
                destination=arguments.destination,
                projector_path=arguments.projector,
                assembler_path=arguments.assembler,
                evaluator_path=arguments.evaluator,
                reconstructor_path=arguments.reconstructor,
            )
            result = verify_task_authority_package(
                directory=arguments.destination,
                projector_path=arguments.projector,
                assembler_path=arguments.assembler,
                evaluator_path=arguments.evaluator,
                reconstructor_path=arguments.reconstructor,
            )
            if created.report != result.report:
                raise TaskAuthorityPackageError(
                    "created and replayed authority reports disagree"
                )
        else:
            result = verify_task_authority_package(
                directory=arguments.directory,
                projector_path=arguments.projector,
                assembler_path=arguments.assembler,
                evaluator_path=arguments.evaluator,
                reconstructor_path=arguments.reconstructor,
            )
    except (FileExistsError, OSError, TypeError, ValueError) as exc:
        print(f"ambit-package-task-authority-v01: {exc}", file=sys.stderr)
        return 65
    print(
        json.dumps(
            {
                "destination": str(result.directory),
                "run_id": result.report.run_id,
                "task_id": result.report.task_id,
                "classifications": len(result.report.classifications),
                "unsatisfied_required_rules": len(
                    result.report.unsatisfied_required_rule_ids
                ),
                "report_sha256": hashlib.sha256(
                    encode_task_authority_report(result.report)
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
