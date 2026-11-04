"""Executable boundary called only by the required root-owned SPANK plugin."""

from __future__ import annotations

import argparse
import json
import sys
import time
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
from .production_launch_gate_timing import (
    ProductionLaunchGateTiming,
    write_production_launch_gate_timing,
)
from .production_distributed_slurm_hook_helper import production_slurm_hook_spool
from .production_native_launch_client import (
    ProductionNativeJobFinalizationRequest,
    ProductionNativeLaunchClientError,
    ProductionNativeLaunchClientRequest,
    request_production_native_job_finalization_service,
    request_production_native_launch_service,
)


_AUTHORIZATION_TIMEOUT_SECONDS = 60.0
_FINALIZATION_TIMEOUT_SECONDS = 180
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
        action.add_argument("--callback-monotonic-ns", type=int)
    for name in (
        "native-probe",
        "native-register",
        "native-authorize",
        "native-released",
        "native-finalize",
    ):
        action = actions.add_parser(name)
        action.add_argument("--event-socket", required=True, type=Path)
        action.add_argument("--run-id", required=True)
        action.add_argument("--attempt-ordinal", required=True, type=int)
        action.add_argument("--job-id", required=True, type=int)
        action.add_argument("--step-id", required=True, type=int)
        if name in {"native-register", "native-authorize", "native-released"}:
            action.add_argument("--global-task-id", required=True, type=int)
            action.add_argument("--local-task-id", required=True, type=int)
            action.add_argument("--task-pid", required=True, type=int)
            if name == "native-released":
                action.add_argument(
                    "--released-monotonic-ns", required=True, type=int
                )
            else:
                action.add_argument(
                    "--callback-monotonic-ns", required=True, type=int
                )
            if name == "native-authorize":
                action.add_argument("--job-argv", nargs=argparse.REMAINDER)
    finalize_job = actions.add_parser("native-finalize-job")
    finalize_job.add_argument("--event-socket", required=True, type=Path)
    finalize_job.add_argument("--run-id", required=True)
    finalize_job.add_argument("--attempt-ordinal", required=True, type=int)
    finalize_job.add_argument("--job-id", required=True, type=int)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    helper_monotonic_ns = time.monotonic_ns()
    try:
        if arguments.action == "native-finalize-job":
            response = request_production_native_job_finalization_service(
                socket_path=arguments.event_socket,
                request=ProductionNativeJobFinalizationRequest(
                    run_id=arguments.run_id,
                    attempt_ordinal=arguments.attempt_ordinal,
                    job_id=arguments.job_id,
                ),
                timeout_seconds=_FINALIZATION_TIMEOUT_SECONDS,
            )
            print(json.dumps(response, separators=(",", ":"), sort_keys=True))
            return 0 if response["disposition"] == "job-finalized" else 65
        if arguments.action.startswith("native-"):
            native_action = arguments.action.removeprefix("native-")
            response = request_production_native_launch_service(
                socket_path=arguments.event_socket,
                request=ProductionNativeLaunchClientRequest(
                    action=native_action,
                    run_id=arguments.run_id,
                    attempt_ordinal=arguments.attempt_ordinal,
                    job_id=arguments.job_id,
                    step_number=arguments.step_id,
                    global_task_id=getattr(arguments, "global_task_id", None),
                    local_task_id=getattr(arguments, "local_task_id", None),
                    task_pid=getattr(arguments, "task_pid", None),
                    callback_monotonic_ns=getattr(
                        arguments, "callback_monotonic_ns", None
                    ),
                    released_monotonic_ns=getattr(
                        arguments, "released_monotonic_ns", None
                    ),
                    job_argv=(
                        tuple(arguments.job_argv)
                        if getattr(arguments, "job_argv", None) is not None
                        else None
                    ),
                ),
                timeout_seconds=(
                    60 if native_action == "authorize" else (
                        _FINALIZATION_TIMEOUT_SECONDS
                        if native_action == "finalize" else 30
                    )
                ),
            )
            print(json.dumps(response, separators=(",", ":"), sort_keys=True))
            if native_action == "probe" and response["disposition"] == "not-admitted":
                return _NOT_ADMITTED
            expected = {
                "probe": "admitted",
                "register": "registered",
                "authorize": "authorized",
                "released": "release-retained",
                "finalize": "finalized",
            }[native_action]
            return 0 if response["disposition"] == expected else 65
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
            if (
                arguments.callback_monotonic_ns is None
                or arguments.callback_monotonic_ns < 1
            ):
                raise ProductionDistributedSlurmHookHelperError(
                    "callback monotonic identity is missing"
                )
            result = await_production_slurm_task_authorization(
                coordination_root=arguments.coordination_root,
                job_id=arguments.job_id,
                step_number=arguments.step_id,
                local_task_id=arguments.local_task_id,
                task_pid=arguments.task_pid,
                timeout_seconds=_AUTHORIZATION_TIMEOUT_SECONDS,
            )
            authorization_monotonic_ns = time.monotonic_ns()
            spool = production_slurm_hook_spool(
                coordination_root=arguments.coordination_root,
                job_id=arguments.job_id,
                step_number=arguments.step_id,
            )
            write_production_launch_gate_timing(
                spool.step
                / "launch-gate-timings"
                / f"{result.node_name}.{arguments.local_task_id}.json",
                ProductionLaunchGateTiming(
                    run_id=result.run_id,
                    job_id=result.job_id,
                    step_number=arguments.step_id,
                    node_name=result.node_name,
                    local_task_id=arguments.local_task_id,
                    callback_monotonic_ns=arguments.callback_monotonic_ns,
                    helper_monotonic_ns=helper_monotonic_ns,
                    authorization_monotonic_ns=authorization_monotonic_ns,
                    observed_at_utc=datetime.now(timezone.utc),
                ),
            )
            disposition = "launch-authorized"
    except (
        FileExistsError,
        OSError,
        TypeError,
        ValueError,
        ProductionDistributedSlurmHookHelperError,
        ProductionDistributedSlurmHookCoordinationError,
        ProductionNativeLaunchClientError,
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
