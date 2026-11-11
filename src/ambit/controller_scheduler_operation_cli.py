"""CLI for the durable controller scheduler-operation gateway."""

from __future__ import annotations

import argparse
import json
import os
import re
import stat
import sys
from pathlib import Path, PurePosixPath

from .controller_scheduler_operation_linux import (
    ControllerSchedulerOperationLinuxError,
    execute_controller_scheduler_operation,
    verify_controller_scheduler_operation_package,
)
from .controller_scheduler_operation_recovery import (
    ControllerSchedulerOperationRecoveryError,
    recover_controller_scheduler_operation,
    verify_controller_scheduler_operation_recovery,
)
from .schemas.controller_scheduler_operation import (
    ControllerSchedulerOperationError,
    ControllerSchedulerOperationKind,
    ControllerSchedulerOperationOutcome,
)
from .schemas.operation_records import DecisionSourceType
from .controller_scheduler_inventory_client import SocketInventoryClient


def _positive(value: str) -> int:
    try:
        result = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if result < 1:
        raise argparse.ArgumentTypeError("must be positive")
    return result


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ambit-controller-scheduler-operation-v01")
    commands = parser.add_subparsers(dest="action", required=True)
    execute = commands.add_parser("execute")
    execute.add_argument("run_id")
    execute.add_argument("operation_id")
    execute.add_argument("source_sequence", type=_positive)
    execute.add_argument("destination", type=Path)
    execute.add_argument(
        "--decision-source-type",
        required=True,
        choices=[item.value for item in DecisionSourceType],
    )
    execute.add_argument("--decision-source-identity", required=True)
    execute.add_argument(
        "--operation",
        required=True,
        choices=[item.value for item in ControllerSchedulerOperationKind],
    )
    execute.add_argument("--cluster-name", required=True)
    execute.add_argument("--target-job-id", type=_positive)
    execute.add_argument("--command", required=True, type=Path)
    execute.add_argument("--command-sha256", required=True)
    execute.add_argument("--normalizer", required=True, type=Path)
    execute.add_argument("--timeout-seconds", type=_positive, default=30)
    execute.add_argument('--inventory-socket', type=Path,
                         help='Trusted receiver socket; defaults to AMBIT_CONTROLLER_CAPTURE_SOCKET when present')
    verify = commands.add_parser("verify")
    verify.add_argument("directory", type=Path)
    verify.add_argument("--normalizer", required=True, type=Path)
    discover = commands.add_parser("discover-submit")
    discover.add_argument("scheduler_operations_root", type=Path)
    discover.add_argument("--run-id", required=True)
    discover.add_argument("--batch-script", required=True, type=Path)
    discover.add_argument("--normalizer", required=True, type=Path)
    recover = commands.add_parser("recover")
    recover.add_argument("source_partial", type=Path)
    recover.add_argument("destination", type=Path)
    recover.add_argument("--normalizer", required=True, type=Path)
    verify_recovery = commands.add_parser("verify-recovery")
    verify_recovery.add_argument("directory", type=Path)
    verify_recovery.add_argument("--normalizer", required=True, type=Path)
    return parser


_OPERATION_DIRECTORY = re.compile(r"^operation-[0-9]{6}$")


def _discover_submit(
    scheduler_operations_root: Path,
    *,
    run_id: str,
    batch_script: Path,
    normalizer_path: Path,
) -> object:
    root = scheduler_operations_root
    batch = batch_script
    if not isinstance(root, Path) or not root.is_absolute():
        raise ValueError("scheduler operations root must be absolute")
    if not isinstance(batch, Path) or not batch.is_absolute():
        raise ValueError("batch script must be absolute")
    batch_text = batch.as_posix()
    batch_pure = PurePosixPath(batch_text)
    if ".." in batch_pure.parts or batch_pure.as_posix() != batch_text:
        raise ValueError("batch script path is invalid")
    root_metadata = root.lstat()
    if stat.S_ISLNK(root_metadata.st_mode) or not stat.S_ISDIR(root_metadata.st_mode):
        raise ValueError("scheduler operations root is unavailable or unsafe")
    members = sorted(root.iterdir(), key=lambda item: item.name)
    if not members:
        raise ValueError("scheduler operation stream is empty")
    matches: list[object] = []
    for member in members:
        metadata = member.lstat()
        if (
            _OPERATION_DIRECTORY.fullmatch(member.name) is None
            or stat.S_ISLNK(metadata.st_mode)
            or not stat.S_ISDIR(metadata.st_mode)
        ):
            raise ValueError("scheduler operation stream contains an unsafe member")
        result = verify_controller_scheduler_operation_package(
            member,
            normalizer_path=normalizer_path,
        )
        observation = result.observation
        if (
            observation.run_id == run_id
            and observation.operation is ControllerSchedulerOperationKind.SUBMIT
            and observation.outcome is ControllerSchedulerOperationOutcome.SUCCEEDED
            and observation.argv[-1] == batch_text
        ):
            matches.append(result)
    if len(matches) != 1:
        raise ValueError("scheduler stream must contain exactly one matching submit")
    return matches[0]


def _summary(result: object) -> str:
    return json.dumps(
        {
            "output": str(result.destination),
            "run_id": result.observation.run_id,
            "operation_id": result.observation.operation_id,
            "source_sequence": result.observation.source_sequence,
            "operation": result.observation.operation.value,
            "outcome": result.observation.outcome.value,
            "argv": list(result.observation.argv),
            "claimed_submitted_job_id": (
                result.observation.claimed_submitted_job_id
            ),
            "manifest_sha256": result.manifest_sha256,
            "verification": "pass",
        },
        sort_keys=True,
        separators=(",", ":"),
    )


def _recovery_summary(result: object) -> str:
    return json.dumps(
        {
            "output": str(result.destination),
            "run_id": result.recovery.run_id,
            "operation_id": result.recovery.operation_id,
            "phase": result.recovery.phase.value,
            "disposition": result.recovery.disposition.value,
            "manifest_sha256": result.manifest_sha256,
            "verification": "pass",
        },
        sort_keys=True,
        separators=(",", ":"),
    )


def main(argv: list[str] | None = None) -> int:
    values = list(sys.argv[1:] if argv is None else argv)
    command_args: list[str] = []
    if values and values[0] == "execute" and "--" in values:
        boundary = values.index("--")
        command_args = values[boundary + 1 :]
        values = values[:boundary]
    arguments = _parser().parse_args(values)
    try:
        if arguments.action == "verify":
            result = verify_controller_scheduler_operation_package(
                arguments.directory,
                normalizer_path=arguments.normalizer,
            )
            print(_summary(result))
            return 0
        if arguments.action == "discover-submit":
            result = _discover_submit(
                arguments.scheduler_operations_root,
                run_id=arguments.run_id,
                batch_script=arguments.batch_script,
                normalizer_path=arguments.normalizer,
            )
            print(_summary(result))
            return 0
        if arguments.action == "recover":
            recovered = recover_controller_scheduler_operation(
                source_partial=arguments.source_partial,
                destination=arguments.destination,
                normalizer_path=arguments.normalizer,
            )
            print(_recovery_summary(recovered))
            return 0
        if arguments.action == "verify-recovery":
            recovered = verify_controller_scheduler_operation_recovery(
                arguments.directory,
                normalizer_path=arguments.normalizer,
            )
            print(_recovery_summary(recovered))
            return 0
        command_argv = (str(arguments.command), *command_args)
        inventory_socket = arguments.inventory_socket
        if inventory_socket is None and os.environ.get('AMBIT_CONTROLLER_CAPTURE_SOCKET'):
            inventory_socket = Path(os.environ['AMBIT_CONTROLLER_CAPTURE_SOCKET'])
        result = execute_controller_scheduler_operation(
            run_id=arguments.run_id,
            operation_id=arguments.operation_id,
            source_sequence=arguments.source_sequence,
            decision_source_type=DecisionSourceType(
                arguments.decision_source_type
            ),
            decision_source_identity=arguments.decision_source_identity,
            operation=ControllerSchedulerOperationKind(arguments.operation),
            scheduler_cluster=arguments.cluster_name,
            target_job_id=arguments.target_job_id,
            command_path=arguments.command,
            command_sha256=arguments.command_sha256,
            argv=command_argv,
            destination=arguments.destination,
            normalizer_path=arguments.normalizer,
            timeout_seconds=arguments.timeout_seconds,
            inventory=None if inventory_socket is None else SocketInventoryClient(arguments.run_id, inventory_socket),
        )
    except (
        ControllerSchedulerOperationError,
        ControllerSchedulerOperationLinuxError,
        ControllerSchedulerOperationRecoveryError,
        FileExistsError,
        OSError,
        ValueError,
    ) as exc:
        print(f"ambit-controller-scheduler-operation-v01: {exc}", file=sys.stderr)
        return 65
    sys.stdout.buffer.write(result.command_stdout)
    sys.stdout.buffer.flush()
    sys.stderr.buffer.write(result.command_stderr)
    sys.stderr.buffer.flush()
    if result.observation.exit_code is None:
        return 65
    if result.observation.exit_code < 0:
        return 128 + abs(result.observation.exit_code)
    return min(result.observation.exit_code, 255)


if __name__ == "__main__":
    raise SystemExit(main())
