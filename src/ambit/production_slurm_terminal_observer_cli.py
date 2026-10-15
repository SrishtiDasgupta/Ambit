"""Ordinary-user entry point for post-allocation production Slurm observation."""

from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import time
from pathlib import Path
from typing import Sequence

from .production_slurm_terminal_observer import (
    ProductionSlurmTerminalObserverConfiguration,
    observe_production_slurm_terminal,
    verify_production_slurm_terminal_observer_package,
)
from .slurm_snapshot_collector import (
    SlurmCommandResult,
    SlurmCommandTimedOut,
)


def run_slurm_command_as_identity(
    argv: tuple[str, ...],
    timeout_seconds: int,
    *,
    uid: int,
    gid: int,
) -> SlurmCommandResult:
    """Run only one pinned Slurm query under the allocation owner's identity."""

    if (
        isinstance(uid, bool)
        or not isinstance(uid, int)
        or uid < 1
        or isinstance(gid, bool)
        or not isinstance(gid, int)
        or gid < 1
    ):
        raise ValueError("Slurm query identity is invalid")
    try:
        completed = subprocess.run(
            argv,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout_seconds,
            check=False,
            shell=False,
            cwd="/",
            env={"LANG": "C", "PATH": "/usr/bin:/bin"},
            user=uid,
            group=gid,
            extra_groups=(),
        )
    except subprocess.TimeoutExpired as exc:
        stdout = exc.output if isinstance(exc.output, bytes) else b""
        stderr = exc.stderr if isinstance(exc.stderr, bytes) else b""
        raise SlurmCommandTimedOut(stdout, stderr) from exc
    return SlurmCommandResult(
        completed.returncode,
        completed.stdout,
        completed.stderr,
    )


def _positive(value: str) -> int:
    try:
        result = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if result < 1:
        raise argparse.ArgumentTypeError("must be positive")
    return result


def _nonnegative(value: str) -> float:
    try:
        result = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be numeric") from exc
    if result < 0:
        raise argparse.ArgumentTypeError("must be non-negative")
    return result


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Collect and reconcile final Slurm evidence after one production "
            "allocation exits"
        )
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    create = subparsers.add_parser("create")
    create.add_argument("coordination_root", type=Path)
    create.add_argument("compatibility_manifest", type=Path)
    create.add_argument("destination", type=Path)
    create.add_argument("--workload-observation-relative-path", required=True)
    create.add_argument("--handoff-relative-path", required=True)
    create.add_argument("--scontrol", type=Path, required=True)
    create.add_argument("--scontrol-sha256", required=True)
    create.add_argument("--sacct", type=Path, required=True)
    create.add_argument("--sacct-sha256", required=True)
    create.add_argument("--cluster-name", required=True)
    create.add_argument("--slurm-version", required=True)
    create.add_argument("--collector-host")
    create.add_argument("--command-uid", type=_positive, required=True)
    create.add_argument("--command-gid", type=_positive, required=True)
    create.add_argument("--command-timeout-seconds", type=_positive, default=10)
    create.add_argument(
        "--maximum-accounting-attempts", type=_positive, default=30
    )
    create.add_argument(
        "--retry-interval-seconds", type=_nonnegative, default=1.0
    )
    verify = subparsers.add_parser("verify")
    verify.add_argument("destination", type=Path)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    if arguments.command == "verify":
        result = verify_production_slurm_terminal_observer_package(
            arguments.destination
        )
        print(
            json.dumps(
                {
                    "output": str(result.directory),
                    "run_id": result.run_id,
                    "job_id": result.job_id,
                    "accounting_attempts": result.accounting_attempts,
                    "reconciliation_disposition": (
                        result.reconciliation_disposition.value
                    ),
                    "manifest_sha256": result.manifest_sha256,
                    "verification": "pass",
                },
                sort_keys=True,
                separators=(",", ":"),
            )
        )
        return 0
    if os.geteuid() != 0:
        raise PermissionError("trusted Slurm terminal observer must run as root")
    result = observe_production_slurm_terminal(
        configuration=ProductionSlurmTerminalObserverConfiguration(
            coordination_root=arguments.coordination_root,
            compatibility_manifest_path=arguments.compatibility_manifest,
            workload_observation_relative_path=(
                arguments.workload_observation_relative_path
            ),
            handoff_relative_path=arguments.handoff_relative_path,
            destination=arguments.destination,
            scontrol_path=arguments.scontrol,
            scontrol_sha256=arguments.scontrol_sha256,
            sacct_path=arguments.sacct,
            sacct_sha256=arguments.sacct_sha256,
            cluster_name=arguments.cluster_name,
            slurm_version=arguments.slurm_version,
            collector_host=arguments.collector_host or socket.gethostname(),
            command_timeout_seconds=arguments.command_timeout_seconds,
            maximum_accounting_attempts=arguments.maximum_accounting_attempts,
            retry_interval_seconds=arguments.retry_interval_seconds,
        ),
        runner=lambda argv, timeout: run_slurm_command_as_identity(
            argv,
            timeout,
            uid=arguments.command_uid,
            gid=arguments.command_gid,
        ),
        sleeper=time.sleep,
    )
    print(
        json.dumps(
            {
                "output": str(result.directory),
                "run_id": result.run_id,
                "job_id": result.job_id,
                "accounting_attempts": result.accounting_attempts,
                "reconciliation_disposition": (
                    result.reconciliation_disposition.value
                ),
                "manifest_sha256": result.manifest_sha256,
                "verification": "pass",
            },
            sort_keys=True,
            separators=(",", ":"),
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
