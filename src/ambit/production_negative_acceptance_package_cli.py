"""CLI for source-bound production negative-acceptance packaging."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import sys
from pathlib import Path

from .production_negative_acceptance_package import (
    NegativeAcceptanceEvidenceSource,
    NegativeAcceptanceVerifierSource,
    ProductionNegativeAcceptancePackageError,
    materialize_production_negative_acceptance_package,
    verify_production_negative_acceptance_package,
)
from .schemas.production_negative_acceptance import NegativeAcceptanceCell
from .storage.json_production_negative_acceptance import (
    decode_negative_acceptance_plan,
    decode_negative_acceptance_results,
)


_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-package-production-negative-acceptance-v01"
    )
    actions = parser.add_subparsers(dest="action", required=True)
    create = actions.add_parser("create")
    create.add_argument("plan", type=Path)
    create.add_argument("results", type=Path)
    create.add_argument("destination", type=Path)
    create.add_argument("--plan-sha256", required=True)
    create.add_argument("--results-sha256", required=True)
    create.add_argument("--evaluator", required=True, type=Path)
    create.add_argument(
        "--evidence-source",
        action="append",
        nargs=2,
        required=True,
        metavar=("CELL", "PATH"),
    )
    create.add_argument(
        "--verifier-source",
        action="append",
        nargs=2,
        required=True,
        metavar=("CELL", "PATH"),
    )
    verify = actions.add_parser("verify")
    verify.add_argument("directory", type=Path)
    verify.add_argument("--evaluator", required=True, type=Path)
    return parser


def _regular_bytes(path: Path, field: str) -> bytes:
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
    before_identity = (
        before.st_dev,
        before.st_ino,
        before.st_size,
        before.st_mtime_ns,
        before.st_ctime_ns,
    )
    after_identity = (
        after.st_dev,
        after.st_ino,
        after.st_size,
        after.st_mtime_ns,
        after.st_ctime_ns,
    )
    if before_identity != after_identity or len(payload) != before.st_size:
        raise ValueError(f"{field} changed while read")
    return payload


def _declared_payload(path: Path, digest: str, field: str) -> bytes:
    payload = _regular_bytes(path, field)
    if (
        _SHA256.fullmatch(digest) is None
        or hashlib.sha256(payload).hexdigest() != digest
    ):
        raise ProductionNegativeAcceptancePackageError(
            f"{field} digest disagrees"
        )
    return payload


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.action == "create":
            plan = decode_negative_acceptance_plan(
                _declared_payload(
                    arguments.plan,
                    arguments.plan_sha256,
                    "plan",
                )
            )
            results = decode_negative_acceptance_results(
                _declared_payload(
                    arguments.results,
                    arguments.results_sha256,
                    "results",
                )
            )
            evidence_sources = tuple(
                NegativeAcceptanceEvidenceSource(
                    cell=NegativeAcceptanceCell(cell),
                    path=Path(path),
                )
                for cell, path in arguments.evidence_source
            )
            verifier_sources = tuple(
                NegativeAcceptanceVerifierSource(
                    cell=NegativeAcceptanceCell(cell),
                    path=Path(path),
                )
                for cell, path in arguments.verifier_source
            )
            created = materialize_production_negative_acceptance_package(
                plan=plan,
                results=results,
                evidence_sources=evidence_sources,
                verifier_sources=verifier_sources,
                evaluator_path=arguments.evaluator,
                destination=arguments.destination,
            )
            result = verify_production_negative_acceptance_package(
                directory=arguments.destination,
                evaluator_path=arguments.evaluator,
            )
            if created.report != result.report:
                raise ProductionNegativeAcceptancePackageError(
                    "created and replayed reports disagree"
                )
        else:
            result = verify_production_negative_acceptance_package(
                directory=arguments.directory,
                evaluator_path=arguments.evaluator,
            )
    except (FileExistsError, OSError, TypeError, ValueError) as exc:
        print(
            f"ambit-package-production-negative-acceptance-v01: {exc}",
            file=sys.stderr,
        )
        return 65
    print(
        json.dumps(
            {
                "destination": str(result.directory),
                "campaign_id": result.report.campaign_id,
                "compatibility_epoch": result.report.compatibility_epoch,
                "result_count": result.report.result_count,
                "passed_cells": len(result.report.passed_cells),
                "failed_cells": len(result.report.failed_cells),
                "qualified": result.report.qualified,
                "manifest_sha256": hashlib.sha256(
                    (result.directory / "SHA256SUMS").read_bytes()
                ).hexdigest(),
                "verification": "pass",
            },
            separators=(",", ":"),
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
