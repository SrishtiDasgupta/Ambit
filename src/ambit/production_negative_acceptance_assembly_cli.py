"""CLI for semantic assembly of the exact-ten negative campaign."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import sys
from pathlib import Path

from .production_negative_acceptance_assembly import (
    NegativeAcceptancePackageSource,
    NegativeAcceptanceReplayImplementations,
    ProductionNegativeAcceptanceAssemblyError,
    assemble_production_negative_acceptance_package,
    verify_production_negative_acceptance_assembly,
)
from .schemas.production_negative_acceptance import NegativeAcceptanceCell
from .storage.json_production_negative_acceptance import (
    decode_negative_acceptance_plan,
)


_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-assemble-production-negative-acceptance-v01"
    )
    actions = parser.add_subparsers(dest="action", required=True)
    create = actions.add_parser("create")
    create.add_argument("plan", type=Path)
    create.add_argument("destination", type=Path)
    create.add_argument("--plan-sha256", required=True)
    verify = actions.add_parser("verify")
    verify.add_argument("directory", type=Path)
    for action in (create, verify):
        action.add_argument("--evaluator", required=True, type=Path)
        action.add_argument("--slurm-verifier", required=True, type=Path)
        action.add_argument("--cancellation-verifier", required=True, type=Path)
        action.add_argument("--timeout-verifier", required=True, type=Path)
        action.add_argument(
            "--collector-failure-verifier", required=True, type=Path
        )
        action.add_argument(
            "--interruption-target-verifier", required=True, type=Path
        )
        action.add_argument("--interruption-verifier", required=True, type=Path)
        action.add_argument(
            "--sensor-bundle-target-verifier", required=True, type=Path
        )
        action.add_argument(
            "--sensor-bundle-fault-verifier", required=True, type=Path
        )
        action.add_argument(
            "--cell-package",
            action="append",
            nargs=3,
            required=True,
            metavar=("CELL", "PATH", "MANIFEST_SHA256"),
        )
    return parser


def _regular(path: Path, field: str) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    descriptor = os.open(path, flags)
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise ValueError(f"{field} must be a regular file")
        chunks: list[bytes] = []
        while chunk := os.read(descriptor, 1024 * 1024):
            chunks.append(chunk)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    payload = b"".join(chunks)
    identity = lambda item: (  # noqa: E731
        item.st_dev,
        item.st_ino,
        item.st_size,
        item.st_mtime_ns,
        item.st_ctime_ns,
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise ValueError(f"{field} changed while read")
    return payload


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        sources = tuple(
            NegativeAcceptancePackageSource(
                NegativeAcceptanceCell(cell), Path(path), manifest_sha256
            )
            for cell, path, manifest_sha256 in arguments.cell_package
        )
        implementations = NegativeAcceptanceReplayImplementations(
            arguments.slurm_verifier,
            arguments.cancellation_verifier,
            arguments.timeout_verifier,
            arguments.collector_failure_verifier,
            arguments.interruption_target_verifier,
            arguments.interruption_verifier,
            arguments.sensor_bundle_target_verifier,
            arguments.sensor_bundle_fault_verifier,
        )
        if arguments.action == "create":
            plan_payload = _regular(arguments.plan, "negative acceptance plan")
            if (
                _SHA256.fullmatch(arguments.plan_sha256) is None
                or hashlib.sha256(plan_payload).hexdigest()
                != arguments.plan_sha256
            ):
                raise ProductionNegativeAcceptanceAssemblyError(
                    "negative acceptance plan digest disagrees"
                )
            plan = decode_negative_acceptance_plan(plan_payload)
            assemble_production_negative_acceptance_package(
                plan=plan,
                package_sources=sources,
                implementations=implementations,
                evaluator_path=arguments.evaluator,
                destination=arguments.destination,
            )
            directory = arguments.destination
        else:
            directory = arguments.directory
        replayed = verify_production_negative_acceptance_assembly(
            directory=directory,
            package_sources=sources,
            implementations=implementations,
            evaluator_path=arguments.evaluator,
        )
    except (FileExistsError, OSError, TypeError, ValueError) as exc:
        print(
            f"ambit-assemble-production-negative-acceptance-v01: {exc}",
            file=sys.stderr,
        )
        return 65
    print(
        json.dumps(
            {
                "campaign_id": replayed.report.campaign_id,
                "compatibility_epoch": replayed.report.compatibility_epoch,
                "destination": str(replayed.directory),
                "failed_cells": len(replayed.report.failed_cells),
                "manifest_sha256": hashlib.sha256(
                    (replayed.directory / "SHA256SUMS").read_bytes()
                ).hexdigest(),
                "passed_cells": len(replayed.report.passed_cells),
                "qualified": replayed.report.qualified,
                "result_count": replayed.report.result_count,
                "verification": "pass",
            },
            separators=(",", ":"),
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
