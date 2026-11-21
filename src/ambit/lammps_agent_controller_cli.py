"""Production entry point for the BlaBlaDor-backed LAMMPS agent controller."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import sys
from pathlib import Path

from .controller_capture_transport import ControllerCaptureClient
from .observation_delivery import emit_observation_delivery
from .workflow_command_execution import load_command_environment

from .lammps_agent_controller import LammpsAgentModelConfiguration
from .lammps_agent_controller_package import (
    LammpsAgentControllerPackage,
    run_lammps_agent_controller_package,
    verify_lammps_agent_controller_package,
)
from .lammps_agent_model_adapter import CanonicalLammpsAgentModel
from .lammps_blablador_transport import LammpsBlabladorTransport, development_provider_backoffs
from .lammps_workflow_backend_linux import (
    LammpsWorkflowBackendLinux,
    LammpsWorkflowBackendLinuxConfiguration,
)
from .lammps_workflow_harness import LammpsWorkflowHarness
from .lammps_workflow_protocol import (
    AUTHORED_SCRIPT_CONTRACT_VERSION,
    lammps_workflow_runtime_facts,
    lammps_workflow_state_machine,
    lammps_workflow_tool_contract,
    prepared_application_version_for_pin,
)
from .lammps_workflow_scheduler_linux import (
    LammpsWorkflowSchedulerLinux,
    LammpsWorkflowSchedulerLinuxConfiguration,
)
from .schemas.operation_records import DecisionSourceType
from .storage.json_workflow_tool_protocol import (
    encode_workflow_state_machine,
    encode_workflow_tool_contract,
)


_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_MAX_SOURCE_BYTES = 1024 * 1024 * 1024
_MAX_API_KEY_BYTES = 4096


def _source_arguments(parser: argparse.ArgumentParser, name: str) -> None:
    parser.add_argument(f"--{name}", required=True, type=Path)
    parser.add_argument(f"--{name}-sha256", required=True)


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(
        prog="ambit-run-lammps-agent-controller-v01"
    )
    commands = result.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run")
    run.add_argument("run_id")
    run.add_argument("destination", type=Path)
    run.add_argument("workspace", type=Path)
    run.add_argument("scratch", type=Path)
    run.add_argument("--command-environment", type=Path)
    run.add_argument("--command-environment-sha256")
    run.add_argument("--interface", choices=("command-capable", "structured-tools"),
                     help="Explicit agent condition; command-capable requires an execution environment")
    run.add_argument('--exclude-node', action='append', default=[],
                     help='Excluded literal compute hostname; repeat in unique sorted order')
    run.add_argument("--scheduler-cluster", required=True)
    run.add_argument("--nodes", required=True, type=int)
    run.add_argument("--min-nodes", default=1, type=int)
    run.add_argument("--mpi-ranks", required=True, type=int)
    run.add_argument("--time-limit-seconds", required=True, type=int)
    run.add_argument("--model-id", required=True)
    run.add_argument("--api-key-file", required=True, type=Path)
    run.add_argument("--http-timeout-seconds", type=int, default=120)
    run.add_argument("--development-diagnostic", action="store_true",
                     help="Long provider recovery for development; not a frozen experimental condition")
    run.add_argument("--maximum-turns", type=int)
    run.add_argument("--time-bounded-testing", action="store_true",
                     help="Explicit testing condition: time deadline without decision or action count cutoffs")
    run.add_argument("--require-authored-script", action="store_true",
                     help="Select the pinned authored-script-only submission contract")
    run.add_argument("--prepared-application", action="store_true",
                     help="Select prepared files and direct MPI application submission")
    run.add_argument("--command-timeout-seconds", type=int, default=30)
    run.add_argument("--controller-capture-socket", type=Path,
                     default=os.environ.get("AMBIT_CONTROLLER_CAPTURE_SOCKET"))
    run.add_argument(
        "--qualification-kill-after-decision-checkpoint-sequence",
        type=int,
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
        "sampling-parameters",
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
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(
        os, "O_CLOEXEC", 0
    )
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


def _api_key(path: Path) -> str:
    if not path.is_absolute():
        raise ValueError("BlaBlaDor API key file is unavailable or unsafe")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(
        os, "O_CLOEXEC", 0
    )
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise ValueError(
            "BlaBlaDor API key file is unavailable or unsafe"
        ) from exc
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid != os.geteuid()
            or stat.S_IMODE(before.st_mode) not in {0o400, 0o600}
            or not 0 < before.st_size <= _MAX_API_KEY_BYTES
        ):
            raise ValueError(
                "BlaBlaDor API key file is unavailable or unsafe"
            )
        payload = b"".join(iter(lambda: os.read(descriptor, 4096), b""))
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
        raise ValueError("BlaBlaDor API key file changed while read")
    if payload.endswith(b"\n"):
        payload = payload[:-1]
    try:
        key = payload.decode("ascii")
    except UnicodeError as exc:
        raise ValueError("BlaBlaDor API key file is invalid") from exc
    if not key or "\n" in key or "\r" in key:
        raise ValueError("BlaBlaDor API key file is invalid")
    return key


def _contract_version(arguments: argparse.Namespace) -> str:
    require_script = getattr(arguments, "require_authored_script", False)
    prepared = getattr(arguments, "prepared_application", False)
    if prepared and require_script:
        raise ValueError("choose one submission interface")
    if getattr(arguments, "time_bounded_testing", False):
        if (arguments.maximum_turns is not None or arguments.development_diagnostic
                or arguments.interface != "command-capable"):
            raise ValueError("time-bounded testing requires explicit command interface and no count limit")
        if prepared:
            return prepared_application_version_for_pin(arguments.tool_contract_sha256)
        return AUTHORED_SCRIPT_CONTRACT_VERSION if require_script else "0.13"
    if require_script or prepared:
        raise ValueError("the selected submission interface requires time-bounded testing")
    if arguments.development_diagnostic and arguments.interface is None:
        raise ValueError("development diagnostic requires an explicit agent interface")
    return (("0.12" if arguments.interface == "structured-tools" else "0.11")
            if arguments.development_diagnostic else
            ("0.10" if arguments.interface == "structured-tools" else "0.9"))


def _run(arguments: argparse.Namespace) -> LammpsAgentControllerPackage:
    version = _contract_version(arguments)
    sources: dict[str, bytes] = {}
    for name in (
        "system_prompt",
        "task_prompt",
        "sampling_parameters",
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
    model_configuration = LammpsAgentModelConfiguration(
        provider="blablador",
        model_id=arguments.model_id,
        sampling_parameters=sources["sampling_parameters"],
    )
    command_environment = None
    if arguments.command_environment is not None or arguments.command_environment_sha256 is not None:
        if arguments.command_environment is None or arguments.command_environment_sha256 is None:
            raise ValueError("both command environment and digest are required")
        command_environment = load_command_environment(arguments.command_environment, arguments.command_environment_sha256)
        if command_environment.run_id != facts.run_id:
            raise ValueError("command environment run disagrees")
    if arguments.interface == "command-capable" and command_environment is None:
        raise ValueError("command-capable interface requires a command environment")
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
            decision_source_type=DecisionSourceType.LLM_RESPONSE,
            decision_source_identity=f"blablador:{arguments.model_id}",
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
    transport = LammpsBlabladorTransport(
        api_key=_api_key(arguments.api_key_file),
        timeout_seconds=180 if arguments.development_diagnostic else arguments.http_timeout_seconds,
        **({"transient_attempt_limit": 30, "transient_backoff_seconds": development_provider_backoffs()}
           if arguments.development_diagnostic else {}),
    )
    model = CanonicalLammpsAgentModel(transport)
    try:
        return run_lammps_agent_controller_package(
            harness=harness,
            model=model,
            model_configuration=model_configuration,
            system_prompt=sources["system_prompt"],
            task_prompt=sources["task_prompt"],
            destination=arguments.destination,
            maximum_turns=arguments.maximum_turns,
            qualification_kill_after_decision_checkpoint_sequence=(
                arguments.qualification_kill_after_decision_checkpoint_sequence
            ),
        )
    finally:
        emit_observation_delivery(harness.observation_delivery)


def _report(result: LammpsAgentControllerPackage) -> dict[str, object]:
    controller = result.controller
    configuration = result.model_configuration
    failure = controller.model_failure
    return {
        "destination": str(result.destination),
        "run_id": controller.run_id,
        "disposition": controller.disposition.value,
        "reason": controller.reason,
        "final_stage": controller.final_stage.value,
        "total_calls": controller.total_calls,
        "rejected_decision_count": len(controller.rejections),
        "decision_attempt_count": len(controller.turns) + len(controller.rejections)
        + (1 if failure is not None else 0),
        "submission_count": controller.submission_count,
        "retry_count": controller.retry_count,
        "input_tokens": controller.input_tokens,
        "output_tokens": controller.output_tokens,
        "provider": configuration.provider,
        "model_id": configuration.model_id,
        "model_failure_http_status": (
            failure.http_status if failure is not None else None
        ),
        "model_failure_reason_code": (
            failure.reason_code if failure is not None else None
        ),
        "model_failure_provider_attempt_count": (
            len(failure.provider_attempts) if failure is not None else 0
        ),
        "model_failure_turn": failure.turn if failure is not None else None,
        "sampling_parameters_sha256": (
            configuration.sampling_parameters_sha256
        ),
        "manifest_sha256": result.manifest_sha256,
        "verification": "pass",
    }


def main(argv: list[str] | None = None) -> int:
    arguments = parser().parse_args(argv)
    try:
        if arguments.command == "run":
            created = _run(arguments)
            replayed = verify_lammps_agent_controller_package(
                arguments.destination
            )
            if created != replayed:
                raise RuntimeError(
                    "created and replayed agent controller packages disagree"
                )
            result = replayed
        else:
            result = verify_lammps_agent_controller_package(
                arguments.destination
            )
    except (OSError, TypeError, ValueError, RuntimeError) as exc:
        print(
            f"ambit-run-lammps-agent-controller-v01: {exc}",
            file=sys.stderr,
        )
        return 65
    print(json.dumps(_report(result), separators=(",", ":"), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
