"""Executable boundary called only by the required root-owned SPANK plugin."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from .production_distributed_slurm_hook_helper import (
    ProductionDistributedSlurmHookHelperError,
    await_production_slurm_task_authorization,
    probe_production_slurm_hook_admission,
    publish_production_slurm_post_fork,
)
from .production_distributed_slurm_hook_coordination import (
    ProductionDistributedSlurmHookCoordinationError,
    coordinate_production_slurm_post_fork,
)


_AUTHORIZATION_TIMEOUT_SECONDS = 60.0
_NOT_ADMITTED = 3


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ambit-slurm-launch-hook-v01")
    actions = parser.add_subparsers(dest="action", required=True)
    admission = actions.add_parser("probe-admission")
    admission.add_argument("--coordination-root", required=True, type=Path)
    admission.add_argument("--job-id", required=True, type=int)
    admission.add_argument("--step-id", required=True, type=int)
    for name in ("post-fork", "post-fork-coordinate", "authorize"):
        action = actions.add_parser(name)
        action.add_argument("--coordination-root", required=True, type=Path)
        action.add_argument("--job-id", required=True, type=int)
        action.add_argument("--step-id", required=True, type=int)
        action.add_argument("--local-task-id", required=True, type=int)
        action.add_argument("--task-pid", required=True, type=int)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.action == "probe-admission":
            admitted = probe_production_slurm_hook_admission(
                coordination_root=arguments.coordination_root,
                job_id=arguments.job_id,
                step_number=arguments.step_id,
            )
            print(
                json.dumps(
                    {
                        "disposition": "admitted" if admitted else "not-admitted",
                        "job_id": arguments.job_id,
                        "step_id": f"{arguments.job_id}.{arguments.step_id}",
                        "verification": "pass",
                    },
                    separators=(",", ":"),
                    sort_keys=True,
                )
            )
            return 0 if admitted else _NOT_ADMITTED
        if arguments.action == "post-fork":
            result = publish_production_slurm_post_fork(
                coordination_root=arguments.coordination_root,
                job_id=arguments.job_id,
                step_number=arguments.step_id,
                local_task_id=arguments.local_task_id,
                task_pid=arguments.task_pid,
                observed_at_utc=datetime.now(timezone.utc),
            )
            disposition = "fork-published"
        elif arguments.action == "post-fork-coordinate":
            result = coordinate_production_slurm_post_fork(
                coordination_root=arguments.coordination_root,
                job_id=arguments.job_id,
                step_number=arguments.step_id,
                local_task_id=arguments.local_task_id,
                task_pid=arguments.task_pid,
            )
            disposition = "fork-published-and-launch-authorized"
        else:
            result = await_production_slurm_task_authorization(
                coordination_root=arguments.coordination_root,
                job_id=arguments.job_id,
                step_number=arguments.step_id,
                local_task_id=arguments.local_task_id,
                task_pid=arguments.task_pid,
                timeout_seconds=_AUTHORIZATION_TIMEOUT_SECONDS,
            )
            disposition = "launch-authorized"
    except (
        FileExistsError,
        OSError,
        TypeError,
        ValueError,
        ProductionDistributedSlurmHookHelperError,
        ProductionDistributedSlurmHookCoordinationError,
    ) as exc:
        print(f"ambit-slurm-launch-hook-v01: {exc}", file=sys.stderr)
        return 65
    print(
        json.dumps(
            {
                "disposition": disposition,
                "job_id": result.job_id,
                "local_task_id": result.local_task_id,
                "node_name": result.node_name,
                "step_id": result.step_id,
                "task_pid": result.task_pid,
                "verification": "pass",
            },
            separators=(",", ":"),
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
