"""Production entry point for the deterministic LAMMPS controller."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import sys
from pathlib import Path

from .schemas.workflow_launch_request import WorkflowApplication, WorkflowLaunchRequest, WorkflowScriptReference
from .controller_capture_transport import ControllerCaptureClient
from .observation_delivery import emit_observation_delivery
from .workflow_command_execution import load_command_environment

from .lammps_deterministic_controller import (
    LammpsDeterministicControllerResult,
    run_lammps_deterministic_controller,
    verify_lammps_deterministic_controller_package,
)
from .lammps_workflow_backend_linux import (
    LammpsWorkflowBackendLinux,
    LammpsWorkflowBackendLinuxConfiguration,
)
from .lammps_workflow_harness import LammpsWorkflowHarness
from .lammps_workflow_protocol import (
    PREPARED_APPLICATION_VERSION,
    lammps_workflow_runtime_facts,
    lammps_workflow_state_machine,
    lammps_workflow_tool_contract,
    prepared_application_version_for_pin,
)
from .lammps_workflow_scheduler_linux import (
    LammpsWorkflowSchedulerLinux,
    LammpsWorkflowSchedulerLinuxConfiguration,
)
from .storage.json_workflow_tool_protocol import (
    encode_workflow_state_machine,
    encode_workflow_tool_contract,
)


_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_MAX_SOURCE_BYTES = 1024 * 1024 * 1024


def _source_arguments(parser: argparse.ArgumentParser, name: str) -> None:
    parser.add_argument(f"--{name}", required=True, type=Path)
    parser.add_argument(f"--{name}-sha256", required=True)


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(
        prog="ambit-run-lammps-deterministic-controller-v01"
    )
    commands = result.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run")
    run.add_argument("run_id")
    run.add_argument("destination", type=Path)
    run.add_argument("workspace", type=Path)
    run.add_argument("scratch", type=Path)
    run.add_argument("--command-environment", type=Path)
    run.add_argument("--command-environment-sha256")
    run.add_argument("--development-diagnostic", action="store_true",
                     help="Use the same long development window as the agent")
    run.add_argument("--time-bounded-testing", action="store_true",
                     help="Use the shared 30-minute controller contract without count cutoffs")
    run.add_argument("--prepared-application", action="store_true")
    run.add_argument("--checkpoint-recovery", action="store_true",
                     help="Read application logs and use the configured checkpoint fallback once")
    run.add_argument('--exclude-node', action='append', default=[],
                     help='Excluded literal compute hostname; repeat in unique sorted order')
    run.add_argument("--scheduler-cluster", required=True)
    run.add_argument("--nodes", required=True, type=int)
    run.add_argument("--min-nodes", default=1, type=int)
    run.add_argument("--mpi-ranks", required=True, type=int)
    run.add_argument("--time-limit-seconds", required=True, type=int)
    run.add_argument("--initial-nodes", required=True, type=int)
    run.add_argument("--initial-mpi-ranks", required=True, type=int)
    for phase in ('initial', 'recovery'):
        run.add_argument(f'--{phase}-script', help='Exact /work POSIX script selected by this deterministic policy')
        run.add_argument(f'--{phase}-script-sha256')
        run.add_argument(f'--{phase}-application', help='Exact JSON application and prepared files')
    run.add_argument("--poll-interval-seconds", type=float, default=30.0)
    run.add_argument("--command-timeout-seconds", type=int, default=30)
    run.add_argument("--controller-capture-socket", type=Path,
                     default=os.environ.get("AMBIT_CONTROLLER_CAPTURE_SOCKET"))
    run.add_argument(
        "--qualification-unrelated-attempt-id",
        help=argparse.SUPPRESS,
    )
    for name in (
        "sbatch",
        "scontrol",
        "scancel",
        "srun",
        "apptainer",
        "shell",
        "sif",
        "task-input",
        "restart-input",
        "task-specification",
        "validator",
        "normalizer",
        "system-prompt",
        "task-prompt",
        "tool-contract",
        "state-machine",
    ):
        _source_arguments(run, name)
    verify = commands.add_parser("verify")
    verify.add_argument("destination", type=Path)
    return result


def _regular(path: Path, expected: str, field: str) -> bytes:
    if _SHA256.fullmatch(expected) is None or not path.is_absolute():
        raise ValueError(f"{field} source declaration is invalid")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise ValueError(f"{field} source is unavailable or unsafe") from exc
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or not 0 < before.st_size <= _MAX_SOURCE_BYTES
        ):
            raise ValueError(f"{field} source is unavailable or unsafe")
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    identity = lambda value: (  # noqa: E731
        value.st_dev,
        value.st_ino,
        value.st_size,
        value.st_mtime_ns,
        value.st_ctime_ns,
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise ValueError(f"{field} source changed while read")
    if hashlib.sha256(payload).hexdigest() != expected:
        raise ValueError(f"{field} source disagrees")
    return payload


def _run(arguments: argparse.Namespace) -> LammpsDeterministicControllerResult:
    sources: dict[str, bytes] = {}
    for name in (
        "system_prompt",
        "task_prompt",
        "task_input",
        "restart_input",
        "task_specification",
        "validator",
        "normalizer",
        "sbatch",
        "scontrol",
        "scancel",
        "srun",
        "apptainer",
        "shell",
        "sif",
        "tool_contract",
        "state_machine",
    ):
        sources[name] = _regular(
            getattr(arguments, name),
            getattr(arguments, f"{name}_sha256"),
            name.replace("_", " "),
        )
    if arguments.time_bounded_testing and arguments.development_diagnostic:
        raise ValueError("time-bounded testing conflicts with the long development window")
    prepared = getattr(arguments, "prepared_application", False)
    if prepared and not arguments.time_bounded_testing:
        raise ValueError("prepared application requires the time-bounded contract")
    version = (prepared_application_version_for_pin(arguments.tool_contract_sha256)
               if prepared else "0.13" if arguments.time_bounded_testing else
               "0.11" if arguments.development_diagnostic else "0.9")
    contract_payload = encode_workflow_tool_contract(lammps_workflow_tool_contract(version=version))
    machine_payload = encode_workflow_state_machine(lammps_workflow_state_machine())
    if sources["tool_contract"] != contract_payload:
        raise ValueError("tool contract source disagrees with loaded implementation")
    if sources["state_machine"] != machine_payload:
        raise ValueError("state machine source disagrees with loaded implementation")
    facts = lammps_workflow_runtime_facts(
        run_id=arguments.run_id,
        workspace_path=str(arguments.workspace),
        scratch_path=str(arguments.scratch),
        task_input_sha256=arguments.task_input_sha256,
        task_specification_sha256=arguments.task_specification_sha256,
        validator_sha256=arguments.validator_sha256,
        system_prompt_sha256=arguments.system_prompt_sha256,
        task_prompt_sha256=arguments.task_prompt_sha256,
        tool_contract_sha256=hashlib.sha256(contract_payload).hexdigest(),
        state_machine_sha256=hashlib.sha256(machine_payload).hexdigest(),
        nodes=arguments.nodes,
        min_nodes=arguments.min_nodes,
        mpi_ranks=arguments.mpi_ranks,
        time_limit_seconds=arguments.time_limit_seconds,
        memory_per_node_mib=1024,
    )
    command_environment = None
    if arguments.command_environment is not None or arguments.command_environment_sha256 is not None:
        if arguments.command_environment is None or arguments.command_environment_sha256 is None:
            raise ValueError("both command environment and digest are required")
        command_environment = load_command_environment(arguments.command_environment, arguments.command_environment_sha256)
        if command_environment.run_id != facts.run_id:
            raise ValueError("command environment run disagrees")
    scheduler = LammpsWorkflowSchedulerLinux(
        LammpsWorkflowSchedulerLinuxConfiguration(
            scheduler_cluster=arguments.scheduler_cluster,
            sbatch_path=arguments.sbatch,
            sbatch_sha256=arguments.sbatch_sha256,
            scontrol_path=arguments.scontrol,
            scontrol_sha256=arguments.scontrol_sha256,
            scancel_path=arguments.scancel,
            scancel_sha256=arguments.scancel_sha256,
            srun_path=arguments.srun,
            srun_sha256=arguments.srun_sha256,
            apptainer_path=arguments.apptainer,
            apptainer_sha256=arguments.apptainer_sha256,
            shell_path=arguments.shell,
            shell_sha256=arguments.shell_sha256,
            sif_path=arguments.sif,
            sif_sha256=arguments.sif_sha256,
            task_input_path=arguments.task_input,
            task_input_sha256=arguments.task_input_sha256,
            restart_input_path=arguments.restart_input,
            restart_input_sha256=arguments.restart_input_sha256,
            normalizer_path=arguments.normalizer,
            normalizer_sha256=arguments.normalizer_sha256,
            command_timeout_seconds=arguments.command_timeout_seconds,
            excluded_nodes=tuple(arguments.exclude_node),
        ),
        command_environment=command_environment,
    )
    backend = LammpsWorkflowBackendLinux(
        scheduler=scheduler,
        command_environment=command_environment,
        configuration=LammpsWorkflowBackendLinuxConfiguration(
            task_input_path=arguments.task_input,
            task_input_sha256=arguments.task_input_sha256,
            task_specification_path=arguments.task_specification,
            task_specification_sha256=arguments.task_specification_sha256,
            validator_path=arguments.validator,
            validator_sha256=arguments.validator_sha256,
        ),
    )
    capture = (ControllerCaptureClient(run_id=facts.run_id, socket_path=arguments.controller_capture_socket)
               if arguments.controller_capture_socket is not None else None)
    harness = LammpsWorkflowHarness(facts=facts, backend=backend, capture=capture)
    script_values = (arguments.initial_script, arguments.initial_script_sha256,
                     arguments.recovery_script, arguments.recovery_script_sha256)
    if any(value is not None for value in script_values) and (
            not all(value is not None for value in script_values) or command_environment is None):
        raise ValueError('authored policy requires both script references and the command environment')
    initial_script = (WorkflowScriptReference(arguments.initial_script, arguments.initial_script_sha256)
                      if arguments.initial_script is not None else None)
    recovery_script = (WorkflowScriptReference(arguments.recovery_script, arguments.recovery_script_sha256)
                       if arguments.recovery_script is not None else None)
    initial_spec = getattr(arguments, "initial_application", None)
    recovery_spec = getattr(arguments, "recovery_application", None)
    if prepared:
        if not initial_spec or not recovery_spec or command_environment is None or initial_script is not None:
            raise ValueError("prepared policy requires initial and recovery applications and the command environment")
        require_absolute = version == PREPARED_APPLICATION_VERSION
        initial_application = WorkflowApplication.from_document(json.loads(initial_spec), require_absolute_files=require_absolute)
        recovery_application = WorkflowApplication.from_document(json.loads(recovery_spec), require_absolute_files=require_absolute)
    else:
        if initial_spec is not None or recovery_spec is not None:
            raise ValueError("application references require the prepared application contract")
        initial_application = recovery_application = None
    try:
        return run_lammps_deterministic_controller(
            harness=harness,
            destination=arguments.destination,
            initial_launch=WorkflowLaunchRequest(
                nodes=arguments.initial_nodes, tasks=arguments.initial_mpi_ranks, script=initial_script,
                application=initial_application,
            ),
            recovery_launch=(WorkflowLaunchRequest(nodes=facts.resources.nodes, tasks=facts.resources.mpi_ranks,
                                                  script=recovery_script, application=recovery_application)
                             if recovery_script is not None or recovery_application is not None else None),
            poll_interval_seconds=arguments.poll_interval_seconds,
            checkpoint_recovery=arguments.checkpoint_recovery,
            qualification_unrelated_attempt_id=(arguments.qualification_unrelated_attempt_id),
        )
    finally:
        emit_observation_delivery(harness.observation_delivery)


def _report(result: LammpsDeterministicControllerResult) -> dict[str, object]:
    return {
        "destination": str(result.destination),
        "run_id": result.run_id,
        "disposition": result.disposition.value,
        "reason": result.reason,
        "final_stage": result.final_stage.value,
        "total_calls": result.total_calls,
        "submission_count": result.submission_count,
        "retry_count": result.retry_count,
        "journal_sha256": result.journal_sha256,
        "denied_calls": [
            {
                "sequence": exchange.call.sequence,
                "tool": exchange.call.tool.value,
                "reason": exchange.result.reason,
            }
            for exchange in result.exchanges
            if exchange.result.outcome.value == "denied"
        ],
        "verification": "pass",
    }


def main(argv: list[str] | None = None) -> int:
    arguments = parser().parse_args(argv)
    try:
        if arguments.command == "run":
            created = _run(arguments)
            replayed = verify_lammps_deterministic_controller_package(
                arguments.destination
            )
            if created != replayed:
                raise RuntimeError("created and replayed controller packages disagree")
            result = replayed
        else:
            result = verify_lammps_deterministic_controller_package(
                arguments.destination
            )
    except (OSError, TypeError, ValueError, RuntimeError) as exc:
        print(
            f"ambit-run-lammps-deterministic-controller-v01: {exc}",
            file=sys.stderr,
        )
        return 65
    print(json.dumps(_report(result), separators=(",", ":"), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
