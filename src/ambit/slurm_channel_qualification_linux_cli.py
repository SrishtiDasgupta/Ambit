"""Command-line entry point for fresh production Slurm qualification."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .slurm_channel_qualification_linux import (
    SlurmQualificationLinuxError,
    execute_slurm_channel_qualification,
)


def _positive(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if parsed < 1:
        raise argparse.ArgumentTypeError("must be positive")
    return parsed


def _default_shell() -> Path:
    return Path("/bin/sh").resolve(strict=True)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ambit-qualify-slurm-channel-v01")
    parser.add_argument("run_id")
    parser.add_argument("destination", type=Path)
    parser.add_argument("--cluster-name", required=True)
    parser.add_argument("--partition", required=True)
    parser.add_argument("--target-node", required=True)
    parser.add_argument("--python", type=Path, default=Path("/usr/bin/python3.10"))
    parser.add_argument("--sbatch", type=Path, default=Path("/usr/bin/sbatch"))
    parser.add_argument("--sacct", type=Path, default=Path("/usr/bin/sacct"))
    parser.add_argument("--scontrol", type=Path, default=Path("/usr/bin/scontrol"))
    parser.add_argument("--scancel", type=Path, default=Path("/usr/bin/scancel"))
    parser.add_argument("--srun", type=Path, default=Path("/usr/bin/srun"))
    parser.add_argument("--shell", type=Path, default=_default_shell())
    parser.add_argument("--readiness-timeout-seconds", type=_positive, default=120)
    parser.add_argument("--completion-timeout-seconds", type=_positive, default=300)
    parser.add_argument("--command-timeout-seconds", type=_positive, default=10)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        result = execute_slurm_channel_qualification(
            run_id=arguments.run_id,
            destination=arguments.destination,
            cluster_name=arguments.cluster_name,
            partition=arguments.partition,
            target_node=arguments.target_node,
            python_path=arguments.python,
            sbatch_path=arguments.sbatch,
            sacct_path=arguments.sacct,
            scontrol_path=arguments.scontrol,
            scancel_path=arguments.scancel,
            srun_path=arguments.srun,
            shell_path=arguments.shell,
            readiness_timeout_seconds=arguments.readiness_timeout_seconds,
            completion_timeout_seconds=arguments.completion_timeout_seconds,
            command_timeout_seconds=arguments.command_timeout_seconds,
            progress=lambda message: print(
                f"ambit-qualify-slurm-channel-v01: {message}",
                file=sys.stderr,
                flush=True,
            ),
        )
    except (
        FileExistsError,
        OSError,
        PermissionError,
        ValueError,
        SlurmQualificationLinuxError,
    ) as exc:
        print(f"ambit-qualify-slurm-channel-v01: {exc}", file=sys.stderr)
        return 65
    print(
        json.dumps(
            {
                "output": str(result.destination),
                "job_id": result.job_id,
                "step_component": result.step_component,
                "terminal_state": result.terminal_state,
                "exit_code": result.exit_code,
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
