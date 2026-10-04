"""Ordinary-user command for one raw and normalized Slurm snapshot."""

from __future__ import annotations

import argparse
import os
import re
import socket
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol, Sequence

from .schemas.slurm_normalization_report import SlurmNormalizationDisposition
from .schemas.slurm_snapshot import SlurmSnapshotKind, SlurmSnapshotRequest
from .slurm_snapshot_collector import (
    SlurmCommandResult,
    SlurmCommandTimedOut,
    SlurmSnapshotCollectorConfiguration,
    collect_slurm_snapshot,
)
from .slurm_snapshot_normalization_run import (
    run_slurm_snapshot_normalization,
)
from .storage.json_slurm_normalization import read_slurm_normalization_report


_SLURM_VERSION_RE = re.compile(r"^slurm [0-9]+\.[0-9]+\.[0-9]+$")


class SlurmCaptureSystem(Protocol):
    """Trusted host operations used by the production command."""

    def geteuid(self) -> int: ...

    def hostname(self) -> str: ...

    def run(
        self, argv: tuple[str, ...], timeout_seconds: int
    ) -> SlurmCommandResult: ...


def run_subprocess_slurm_command(
    argv: tuple[str, ...], timeout_seconds: int
) -> SlurmCommandResult:
    """Run one already-validated argument vector without invoking a shell."""

    try:
        completed = subprocess.run(
            argv,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout_seconds,
            check=False,
            shell=False,
        )
    except subprocess.TimeoutExpired as exc:
        stdout = exc.output if isinstance(exc.output, bytes) else b""
        stderr = exc.stderr if isinstance(exc.stderr, bytes) else b""
        raise SlurmCommandTimedOut(stdout, stderr) from exc
    return SlurmCommandResult(
        completed.returncode, completed.stdout, completed.stderr
    )


class _ProductionSlurmCaptureSystem:
    def geteuid(self) -> int:
        return os.geteuid()

    def hostname(self) -> str:
        return socket.gethostname()

    def run(
        self, argv: tuple[str, ...], timeout_seconds: int
    ) -> SlurmCommandResult:
        return run_subprocess_slurm_command(argv, timeout_seconds)


def _positive(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if parsed < 1:
        raise argparse.ArgumentTypeError("must be positive")
    return parsed


def _bounded_timeout(value: str) -> int:
    parsed = _positive(value)
    if parsed > 120:
        raise argparse.ArgumentTypeError("must not exceed 120 seconds")
    return parsed


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Capture and normalize one existing Slurm job or step snapshot. "
            "This command never submits or modifies a job."
        )
    )
    parser.add_argument("--raw-root", type=Path, required=True)
    parser.add_argument("--derived-root", type=Path, required=True)
    parser.add_argument("--snapshot-id", required=True)
    parser.add_argument("--normalization-id", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument(
        "--kind",
        choices=tuple(kind.value for kind in SlurmSnapshotKind),
        required=True,
    )
    parser.add_argument("--cluster-name", required=True)
    parser.add_argument("--job-id", type=_positive, required=True)
    parser.add_argument("--step-id")
    parser.add_argument("--scontrol-path", type=Path, required=True)
    parser.add_argument("--sacct-path", type=Path, required=True)
    parser.add_argument(
        "--timeout-seconds", type=_bounded_timeout, default=10
    )
    return parser


def _executable(path: Path, field: str) -> Path:
    value = Path(path)
    if not value.is_absolute() or not value.is_file() or not os.access(value, os.X_OK):
        raise ValueError(f"{field} must be an absolute executable regular file")
    return value


def _directory(path: Path, field: str) -> Path:
    value = Path(path)
    if not value.is_absolute() or not value.is_dir():
        raise ValueError(f"{field} must be an existing absolute directory")
    return value


def _discover_version(
    system: SlurmCaptureSystem, scontrol: Path, timeout_seconds: int
) -> str:
    result = system.run((str(scontrol), "--version"), timeout_seconds)
    if result.returncode != 0 or result.stderr:
        raise ValueError("Slurm version probe failed")
    try:
        version = result.stdout.decode("ascii").strip()
    except UnicodeDecodeError as exc:
        raise ValueError("Slurm version output is not ASCII") from exc
    if not _SLURM_VERSION_RE.fullmatch(version):
        raise ValueError("Slurm version output has an unsupported format")
    return version


def main(
    argv: Sequence[str] | None = None,
    *,
    system: SlurmCaptureSystem | None = None,
) -> int:
    parser = _parser()
    arguments = parser.parse_args(argv)
    kind = SlurmSnapshotKind(arguments.kind)
    if kind is SlurmSnapshotKind.LIVE_STEP and arguments.step_id is None:
        parser.error("--step-id is required for live-step")
    if kind is not SlurmSnapshotKind.LIVE_STEP and arguments.step_id is not None:
        parser.error("--step-id is only valid for live-step")

    operations = system or _ProductionSlurmCaptureSystem()
    if operations.geteuid() == 0:
        raise PermissionError("Slurm capture must run as an ordinary user")
    raw_root = _directory(arguments.raw_root, "raw-root")
    derived_root = _directory(arguments.derived_root, "derived-root")
    scontrol = _executable(arguments.scontrol_path, "scontrol-path")
    sacct = _executable(arguments.sacct_path, "sacct-path")
    hostname = operations.hostname()
    if not isinstance(hostname, str) or not hostname:
        raise ValueError("hostname discovery returned an empty value")
    version = _discover_version(operations, scontrol, arguments.timeout_seconds)

    request = SlurmSnapshotRequest(
        snapshot_id=arguments.snapshot_id,
        run_id=arguments.run_id,
        kind=kind,
        cluster_name=arguments.cluster_name,
        job_id=arguments.job_id,
        step_id=arguments.step_id,
    )
    configuration = SlurmSnapshotCollectorConfiguration(
        scontrol_path=scontrol,
        sacct_path=sacct,
        slurm_version=version,
        collector_host=hostname,
        timeout_seconds=arguments.timeout_seconds,
    )
    clock = lambda: datetime.now(timezone.utc)
    raw = collect_slurm_snapshot(
        root=raw_root,
        request=request,
        configuration=configuration,
        runner=operations.run,
        clock=clock,
    )
    normalized = run_slurm_snapshot_normalization(
        root=derived_root,
        normalization_id=arguments.normalization_id,
        source_snapshot_directory=raw,
        clock=clock,
    )
    report = read_slurm_normalization_report(
        normalized / "normalization-report.json"
    )
    print(f"raw={raw}")
    print(f"normalization={normalized}")
    print(f"disposition={report.disposition.value}")
    return (
        0
        if report.disposition is SlurmNormalizationDisposition.NORMALIZED
        else 2
    )


if __name__ == "__main__":
    raise SystemExit(main())
