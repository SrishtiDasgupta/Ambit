"""CLI for source-verified experiment-readiness packaging and replay."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import sys
from pathlib import Path

from .experiment_readiness_package import (
    ExperimentReadinessArtifactSource,
    ExperimentReadinessPackageError,
    materialize_experiment_readiness_package,
    verify_experiment_readiness_package,
)
from .storage.json_experiment_readiness import (
    decode_experiment_readiness_input,
)


_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ambit-package-experiment-readiness-v01")
    actions = parser.add_subparsers(dest="action", required=True)
    create = actions.add_parser("create")
    create.add_argument("input", type=Path)
    create.add_argument("destination", type=Path)
    create.add_argument("--input-sha256", required=True)
    create.add_argument("--evaluator", required=True, type=Path)
    create.add_argument(
        "--artifact-source",
        action="append",
        nargs=2,
        required=True,
        metavar=("ARTIFACT_ID", "PATH"),
    )
    verify = actions.add_parser("verify")
    verify.add_argument("directory", type=Path)
    verify.add_argument("--evaluator", required=True, type=Path)
    return parser


def _regular_bytes(path: Path) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    descriptor = os.open(path, flags)
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise ValueError("readiness input must be a regular file")
        chunks: list[bytes] = []
        while chunk := os.read(descriptor, 1024 * 1024):
            chunks.append(chunk)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    payload = b"".join(chunks)
    if (
        before.st_dev,
        before.st_ino,
        before.st_size,
        before.st_mtime_ns,
        before.st_ctime_ns,
    ) != (
        after.st_dev,
        after.st_ino,
        after.st_size,
        after.st_mtime_ns,
        after.st_ctime_ns,
    ) or len(payload) != before.st_size:
        raise ValueError("readiness input changed while read")
    return payload


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.action == "create":
            input_payload = _regular_bytes(arguments.input)
            if (
                _SHA256.fullmatch(arguments.input_sha256) is None
                or hashlib.sha256(input_payload).hexdigest()
                != arguments.input_sha256
            ):
                raise ExperimentReadinessPackageError(
                    "readiness input digest disagrees"
                )
            readiness_input = decode_experiment_readiness_input(input_payload)
            sources = tuple(
                ExperimentReadinessArtifactSource(identifier, Path(path))
                for identifier, path in arguments.artifact_source
            )
            created = materialize_experiment_readiness_package(
                readiness_input=readiness_input,
                artifact_sources=sources,
                evaluator_path=arguments.evaluator,
                destination=arguments.destination,
            )
            result = verify_experiment_readiness_package(
                directory=arguments.destination,
                evaluator_path=arguments.evaluator,
            )
            if created.decision != result.decision:
                raise ExperimentReadinessPackageError(
                    "created and replayed readiness decisions disagree"
                )
        else:
            result = verify_experiment_readiness_package(
                directory=arguments.directory,
                evaluator_path=arguments.evaluator,
            )
    except (FileExistsError, OSError, TypeError, ValueError) as exc:
        print(f"ambit-package-experiment-readiness-v01: {exc}", file=sys.stderr)
        return 65
    manifest_path = result.directory / "SHA256SUMS"
    print(
        json.dumps(
            {
                "destination": str(result.directory),
                "epoch_id": result.decision.epoch_id,
                "compatibility_epoch": result.decision.compatibility_epoch,
                "disposition": result.decision.disposition.value,
                "passed_gates": len(result.decision.passed_gates),
                "blocked_gates": len(result.decision.blocked_gates),
                "evidence_count": len(
                    tuple((result.directory / "evidence").iterdir())
                ),
                "manifest_sha256": hashlib.sha256(
                    manifest_path.read_bytes()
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

