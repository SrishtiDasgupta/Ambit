"""CLI for preserving one scheduler-native LAMMPS evidence allocation."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .lammps_native_evidence_import import (
    LammpsNativeEvidenceImportError,
    create_lammps_native_evidence_import,
    verify_lammps_native_evidence_import,
)


def _selector(value: str) -> tuple[str, str]:
    parts = value.split("=", 1)
    if len(parts) != 2:
        raise argparse.ArgumentTypeError("node selector must be NODE=SHA256")
    return parts[0], parts[1]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ambit-lammps-native-evidence-import-v01")
    subparsers = parser.add_subparsers(dest="command", required=True)
    create = subparsers.add_parser("create")
    create.add_argument("destination", type=Path)
    create.add_argument("--source-root", required=True, type=Path)
    create.add_argument("--run-id", required=True)
    create.add_argument("--job-id", required=True, type=int)
    create.add_argument("--step-number", required=True, type=int)
    create.add_argument("--node-manifest", action="append", required=True, type=_selector)
    create.add_argument("--compatibility-manifest", required=True, type=Path)
    create.add_argument("--compatibility-sha256", required=True)
    create.add_argument("--run-plan", required=True, type=Path)
    create.add_argument("--run-binding", required=True, type=Path)
    create.add_argument("--task-authority-contract", required=True, type=Path)
    create.add_argument("--task-authority-contract-sha256", required=True)
    create.add_argument("--trusted-uid", type=int, default=0)
    verify = subparsers.add_parser("verify")
    verify.add_argument("directory", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.command == "create":
            result = create_lammps_native_evidence_import(
                destination=arguments.destination,
                source_root=arguments.source_root,
                run_id=arguments.run_id,
                job_id=arguments.job_id,
                step_number=arguments.step_number,
                expected_node_manifests=tuple(arguments.node_manifest),
                compatibility_manifest=arguments.compatibility_manifest,
                expected_compatibility_sha256=arguments.compatibility_sha256,
                run_plan=arguments.run_plan,
                run_binding=arguments.run_binding,
                task_authority_contract=arguments.task_authority_contract,
                expected_task_authority_contract_sha256=(
                    arguments.task_authority_contract_sha256
                ),
                trusted_uid=arguments.trusted_uid,
            )
        else:
            result = verify_lammps_native_evidence_import(arguments.directory)
    except (LammpsNativeEvidenceImportError, OSError) as exc:
        print(f"ambit-lammps-native-evidence-import-v01: {exc}", file=sys.stderr)
        return 65
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
