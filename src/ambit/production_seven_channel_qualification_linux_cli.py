"""In-allocation CLI for one exact seven-channel production qualification."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

from .production_apptainer_launcher_linux import (
    ProductionApptainerLaunchRequest,
    observe_process_start_ticks,
)
from .production_event_stream_activation_linux import (
    ProductionEventStreamImplementationPaths,
)
from .production_event_stream_runtime_linux import (
    ProductionEventStreamRuntimeConfiguration,
)
from .production_event_stream_terminal_linux import (
    ProductionEventStreamTerminalConfiguration,
)
from .production_seven_channel_activation_linux import (
    ProductionSevenChannelActivationRequest,
)
from .production_seven_channel_controls import (
    ProductionSevenChannelControlSources,
    ProductionSevenChannelControlsError,
    materialize_production_seven_channel_controls,
)
from .production_seven_channel_qualification_linux import (
    ProductionSevenChannelQualificationConfiguration,
    ProductionSevenChannelQualificationLinuxError,
    run_production_seven_channel_qualification,
)
from .production_slurm_precondition import ProductionSlurmPreconditionActivation
from .production_slurm_step_bridge import (
    ProductionSlurmStepBridgeError,
    join_verified_production_slurm_step,
)
from .production_workflow_state_source import (
    ProductionWorkflowStateSourceConfiguration,
)
from .production_snapshot_capture_linux import (
    ProductionSnapshotCaptureConfiguration,
)
from .schemas.operation_records import InitiatorReference, InitiatorType
from .schemas.sensor_bundle import SensorChannel
from .storage.json_production_workload_barrier import (
    encode_production_workload_release,
)


_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_STEP = re.compile(r"^[A-Za-z0-9._-]+$")
_MAX_VERIFIER_BYTES = 64 * 1024 * 1024


@dataclass(frozen=True)
class ProductionSevenChannelQualificationInvocation:
    """The exact runtime transaction and its compatibility-bound controls."""

    configuration: ProductionSevenChannelQualificationConfiguration
    controls: ProductionSevenChannelControlSources


def _prepare_roots(
    coordination_root: Path,
    barrier_root: Path,
    *,
    execution_uid: int,
    execution_gid: int,
) -> None:
    if os.geteuid() != 0:
        raise PermissionError("qualification launcher must run as root")
    for path, label in (
        (coordination_root, "trusted evidence root"),
        (barrier_root, "barrier root"),
    ):
        if path.exists() or path.is_symlink():
            raise FileExistsError(f"{label} already exists: {path}")
    coordination_root.mkdir(mode=0o700)
    coordination_root.chmod(0o700)
    barrier_root.mkdir(mode=0o700)
    barrier_root.chmod(0o700)
    qualification_root = barrier_root / "qualification"
    qualification_root.mkdir(mode=0o700)
    qualification_root.chmod(0o700)
    os.chown(qualification_root, execution_uid, execution_gid)
    os.chown(barrier_root, execution_uid, execution_gid)
    trusted_metadata = coordination_root.lstat()
    barrier_metadata = barrier_root.lstat()
    qualification_metadata = qualification_root.lstat()
    if (
        trusted_metadata.st_uid != 0
        or trusted_metadata.st_gid != 0
        or stat.S_IMODE(trusted_metadata.st_mode) != 0o700
        or barrier_metadata.st_uid != execution_uid
        or barrier_metadata.st_gid != execution_gid
        or stat.S_IMODE(barrier_metadata.st_mode) != 0o700
        or qualification_metadata.st_uid != execution_uid
        or qualification_metadata.st_gid != execution_gid
        or stat.S_IMODE(qualification_metadata.st_mode) != 0o700
    ):
        raise PermissionError("qualification root ownership is invalid")


def _positive(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if parsed < 1:
        raise argparse.ArgumentTypeError("must be positive")
    return parsed


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(
        prog="ambit-qualify-production-seven-channel-v01"
    )
    result.add_argument("run_id")
    result.add_argument("coordination_root", type=Path)
    result.add_argument("barrier_root", type=Path)
    result.add_argument("--nonce", required=True)
    result.add_argument("--coordinator-sha256", required=True)
    result.add_argument("--cluster-name", required=True)
    result.add_argument("--compatibility-manifest", required=True, type=Path)
    result.add_argument("--compatibility-manifest-sha256", required=True)
    result.add_argument("--apptainer", required=True, type=Path)
    result.add_argument("--apptainer-sha256", required=True)
    result.add_argument("--sif", required=True, type=Path)
    result.add_argument("--sif-sha256", required=True)
    result.add_argument("--gate", required=True, type=Path)
    result.add_argument("--gate-sha256", required=True)
    result.add_argument("--scontrol", required=True, type=Path)
    result.add_argument("--scontrol-sha256", required=True)
    result.add_argument("--collector-host", required=True)
    result.add_argument("--job-id", required=True, type=_positive)
    result.add_argument("--step-holder-ready", required=True, type=Path)
    result.add_argument("--execution-uid", required=True, type=_positive)
    result.add_argument("--execution-gid", required=True, type=_positive)
    result.add_argument("--cgroup-root", type=Path, default=Path("/sys/fs/cgroup"))
    result.add_argument("--cgroup-probe", required=True, type=Path)
    result.add_argument("--runtime-identity", required=True, type=Path)
    result.add_argument("--process-collector", required=True, type=Path)
    result.add_argument("--process-bpf", required=True, type=Path)
    result.add_argument("--filesystem-collector", required=True, type=Path)
    result.add_argument("--filesystem-bpf", required=True, type=Path)
    result.add_argument("--network-lifecycle-collector", required=True, type=Path)
    result.add_argument("--network-lifecycle-bpf", required=True, type=Path)
    result.add_argument("--network-connect-collector", required=True, type=Path)
    result.add_argument("--network-connect-bpf", required=True, type=Path)
    result.add_argument("--network-dns-collector", required=True, type=Path)
    result.add_argument("--network-dns-bpf", required=True, type=Path)
    result.add_argument("--workload", required=True, type=Path)
    result.add_argument("--workload-sha256", required=True)
    result.add_argument("--credential-classification", required=True, type=Path)
    result.add_argument(
        "--channel-control",
        action="append",
        nargs=3,
        required=True,
        metavar=("CHANNEL", "CONFIGURATION", "IMPLEMENTATION"),
    )
    result.add_argument(
        "--verifier",
        action="append",
        nargs=3,
        required=True,
        metavar=("CHANNEL", "PATH", "SHA256"),
    )
    result.add_argument("--readiness-timeout-seconds", type=_positive, default=120)
    result.add_argument("--stop-timeout-seconds", type=_positive, default=30)
    result.add_argument("--workload-timeout-seconds", type=_positive, default=120)
    result.add_argument("--service-timeout-seconds", type=_positive, default=30)
    result.add_argument("--device-timeout-seconds", type=_positive, default=10)
    result.add_argument("--slurm-timeout-seconds", type=_positive, default=10)
    return result


def _stable_digest(path: Path, expected: str, label: str) -> str:
    if not path.is_absolute() or _DIGEST.fullmatch(expected) is None:
        raise ValueError(f"{label} declaration is invalid")
    descriptor = -1
    digest = hashlib.sha256()
    try:
        descriptor = os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_size < 1
            or before.st_size > _MAX_VERIFIER_BYTES
        ):
            raise OSError("unsafe")
        for block in iter(lambda: os.read(descriptor, 1024 * 1024), b""):
            digest.update(block)
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ValueError(f"{label} is unavailable or unsafe") from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda item: (
        item.st_dev,
        item.st_ino,
        item.st_size,
        item.st_mtime_ns,
        item.st_ctime_ns,
        item.st_mode,
    )
    if identity(before) != identity(after):
        raise ValueError(f"{label} changed while hashed")
    observed = digest.hexdigest()
    if observed != expected:
        raise ValueError(f"{label} digest disagrees")
    return observed


def _ordered_controls(
    raw: object,
) -> ProductionSevenChannelControlSources:
    if not isinstance(raw, (list, tuple)):
        raise ValueError("channel controls are incomplete or reordered")
    try:
        values = tuple(
            (SensorChannel(item[0]), Path(item[1]), Path(item[2])) for item in raw
        )
    except (IndexError, TypeError, ValueError) as exc:
        raise ValueError("channel controls are incomplete or reordered") from exc
    if tuple(item[0] for item in values) != tuple(SensorChannel):
        raise ValueError("channel controls are incomplete or reordered")
    return values


def _ordered_verifiers(raw: object) -> tuple[tuple[SensorChannel, str], ...]:
    if not isinstance(raw, (list, tuple)):
        raise ValueError("verifiers are incomplete or reordered")
    try:
        declared = tuple(
            (SensorChannel(item[0]), Path(item[1]), item[2]) for item in raw
        )
    except (IndexError, TypeError, ValueError) as exc:
        raise ValueError("verifiers are incomplete or reordered") from exc
    if tuple(item[0] for item in declared) != tuple(SensorChannel):
        raise ValueError("verifiers are incomplete or reordered")
    return tuple(
        (channel, _stable_digest(path, digest, f"{channel.value} verifier"))
        for channel, path, digest in declared
    )


def _invocation(
    arguments: argparse.Namespace,
    *,
    environment: Mapping[str, str],
    controller_observed_identity: str,
    boot_id: str,
) -> ProductionSevenChannelQualificationInvocation:
    job_id = environment.get("SLURM_JOB_ID")
    step_id = environment.get("SLURM_STEP_ID")
    if (
        not isinstance(job_id, str)
        or not job_id.isdigit()
        or int(job_id) < 1
        or not isinstance(step_id, str)
        or _STEP.fullmatch(step_id) is None
    ):
        raise ValueError("qualification must run inside one active Slurm step")
    if _DIGEST.fullmatch(arguments.coordinator_sha256) is None:
        raise ValueError("qualification coordinator digest is invalid")
    controls = _ordered_controls(arguments.channel_control)
    verifier_digests = _ordered_verifiers(arguments.verifier)
    root = arguments.coordination_root
    launch = ProductionApptainerLaunchRequest(
        coordination_root=root,
        barrier_root=arguments.barrier_root,
        run_id=arguments.run_id,
        nonce=arguments.nonce,
        cluster_name=arguments.cluster_name,
        apptainer_path=arguments.apptainer,
        apptainer_sha256=arguments.apptainer_sha256,
        sif_path=arguments.sif,
        sif_sha256=arguments.sif_sha256,
        gate_path=arguments.gate,
        gate_sha256=arguments.gate_sha256,
        execution_uid=arguments.execution_uid,
        execution_gid=arguments.execution_gid,
        command_argv=(str(arguments.workload),),
        runtime_options=(
            "--containall",
            "--no-pid",
            "--cleanenv",
            "--env",
            f"SLURM_JOB_ID={job_id}",
            "--env",
            f"SLURM_STEP_ID={step_id}",
            "--bind",
            f"{arguments.barrier_root}:{arguments.barrier_root}",
            "--bind",
            f"{arguments.gate}:{arguments.gate}:ro",
            "--bind",
            f"{arguments.sif}:{arguments.sif}:ro",
            "--bind",
            f"{arguments.workload}:{arguments.workload}:ro",
        ),
        live_relative_path="live/apptainer",
        configuration_relative_path="controls/apptainer/configuration.json",
        implementation_manifest_relative_path=(
            "controls/apptainer/implementation.json"
        ),
    )
    snapshot = ProductionSnapshotCaptureConfiguration(
        coordination_root=root,
        credential_capture_relative_path="live/credential-context",
        credential_classification_relative_path=(
            "controls/credential-context/classification.json"
        ),
        credential_configuration_relative_path=(
            "controls/credential-context/configuration.json"
        ),
        credential_implementation_relative_path=(
            "controls/credential-context/implementation.json"
        ),
        device_capture_relative_path="live/device-accelerator",
        device_configuration_relative_path=(
            "controls/device-accelerator/configuration.json"
        ),
        device_implementation_relative_path=(
            "controls/device-accelerator/implementation.json"
        ),
        scontrol_path=arguments.scontrol,
        scontrol_sha256=arguments.scontrol_sha256,
        device_timeout_seconds=arguments.device_timeout_seconds,
    )
    slurm = ProductionSlurmPreconditionActivation(
        live_relative_path="live/slurm",
        configuration_relative_path="controls/slurm/configuration.json",
        implementation_manifest_relative_path="controls/slurm/implementation.json",
        scontrol_path=arguments.scontrol,
        scontrol_sha256=arguments.scontrol_sha256,
        collector_host=arguments.collector_host,
        timeout_seconds=arguments.slurm_timeout_seconds,
    )
    activation = ProductionSevenChannelActivationRequest(
        launch=launch,
        snapshot=snapshot,
        slurm=slurm,
        event_stream_implementation_paths=ProductionEventStreamImplementationPaths(
            process="controls/process-lifecycle/implementation.json",
            filesystem="controls/filesystem/implementation.json",
            network="controls/network-service/implementation.json",
        ),
        verifier_implementation_sha256=verifier_digests,
        readiness_timeout_seconds=arguments.readiness_timeout_seconds,
    )
    runtime = ProductionEventStreamRuntimeConfiguration(
        run_id=arguments.run_id,
        coordination_root=root,
        cluster_name=arguments.cluster_name,
        cgroup_root=arguments.cgroup_root,
        cgroup_probe=arguments.cgroup_probe,
        runtime_identity=arguments.runtime_identity,
        process_collector=arguments.process_collector,
        process_bpf=arguments.process_bpf,
        filesystem_collector=arguments.filesystem_collector,
        filesystem_bpf=arguments.filesystem_bpf,
        network_lifecycle_collector=arguments.network_lifecycle_collector,
        network_lifecycle_bpf=arguments.network_lifecycle_bpf,
        network_connect_collector=arguments.network_connect_collector,
        network_connect_bpf=arguments.network_connect_bpf,
        network_dns_collector=arguments.network_dns_collector,
        network_dns_bpf=arguments.network_dns_bpf,
        dns_server_port=1,
        process_output_relative_path="runtime/process-lifecycle",
        filesystem_output_relative_path="runtime/filesystem",
        network_output_relative_path="runtime/network-service",
        readiness_timeout_seconds=arguments.readiness_timeout_seconds,
        stop_timeout_seconds=arguments.stop_timeout_seconds,
    )
    terminal = ProductionEventStreamTerminalConfiguration(
        coordination_root=root,
        process_capture_relative_path="terminal/process-lifecycle",
        filesystem_capture_relative_path="terminal/filesystem",
        network_capture_relative_path="terminal/network-service",
        apptainer_capture_relative_path="terminal/apptainer",
        workload_observation_relative_path="terminal/workload-execution.json",
        slurm_handoff_relative_path="terminal/slurm-handoff",
        compatibility_manifest_path=arguments.compatibility_manifest,
        workload_timeout_seconds=arguments.workload_timeout_seconds,
    )
    configuration = ProductionSevenChannelQualificationConfiguration(
        activation_template=activation,
        runtime_template=runtime,
        terminal=terminal,
        expected_compatibility_manifest_sha256=(
            arguments.compatibility_manifest_sha256
        ),
        workload_path=arguments.workload,
        workload_sha256=arguments.workload_sha256,
        workload_truth_relative_path="qualification/network-workload.json",
        service_result_relative_path="qualification/network-service.json",
        service_timeout_seconds=arguments.service_timeout_seconds,
        workflow_state=ProductionWorkflowStateSourceConfiguration(
            destination=root / "workflow-state-source",
            run_id=arguments.run_id,
            source_host=arguments.collector_host,
            boot_id=boot_id,
            controller=InitiatorReference(
                InitiatorType.CONTROLLER,
                controller_observed_identity,
                (
                    "production-seven-channel-coordinator-sha256:"
                    f"{arguments.coordinator_sha256}"
                ),
            ),
        ),
    )
    return ProductionSevenChannelQualificationInvocation(
        configuration=configuration,
        controls=ProductionSevenChannelControlSources(
            channels=controls,
            credential_classification=arguments.credential_classification,
        ),
    )


def main(argv: list[str] | None = None) -> int:
    arguments = parser().parse_args(argv)
    try:
        step = join_verified_production_slurm_step(
            arguments.step_holder_ready,
            expected_run_id=arguments.run_id,
            expected_job_id=arguments.job_id,
            expected_uid=arguments.execution_uid,
            expected_gid=arguments.execution_gid,
            expected_node_name=arguments.collector_host,
        )
        invocation_environment = dict(os.environ)
        invocation_environment["SLURM_JOB_ID"] = str(step.job_id)
        invocation_environment["SLURM_STEP_ID"] = step.step_id
        controller_pid = os.getpid()
        controller_start_ticks = observe_process_start_ticks(controller_pid)
        invocation = _invocation(
            arguments,
            environment=invocation_environment,
            controller_observed_identity=(
                f"linux-process-observed:{step.boot_id}:{controller_pid}:"
                f"{controller_start_ticks}"
            ),
            boot_id=step.boot_id,
        )
        _prepare_roots(
            arguments.coordination_root,
            arguments.barrier_root,
            execution_uid=arguments.execution_uid,
            execution_gid=arguments.execution_gid,
        )
        materialize_production_seven_channel_controls(
            coordination_root=arguments.coordination_root,
            compatibility_manifest_path=arguments.compatibility_manifest,
            expected_compatibility_manifest_sha256=(
                arguments.compatibility_manifest_sha256
            ),
            sources=invocation.controls,
        )
        result = run_production_seven_channel_qualification(
            invocation.configuration
        )
    except (
        FileExistsError,
        OSError,
        TypeError,
        ValueError,
        RuntimeError,
        ProductionSlurmStepBridgeError,
        ProductionSevenChannelControlsError,
        ProductionSevenChannelQualificationLinuxError,
    ) as exc:
        print(
            f"ambit-qualify-production-seven-channel-v01: {exc}",
            file=sys.stderr,
        )
        return 65
    if result.workflow_state is None:
        print(
            "ambit-qualify-production-seven-channel-v01: "
            "workflow-state source is absent",
            file=sys.stderr,
        )
        return 65
    print(
        json.dumps(
            {
                "run_id": result.live.ready.run_id,
                "job_id": result.live.ready.subject.job_id,
                "step_id": result.live.ready.subject.step_id,
                "release_sha256": hashlib.sha256(
                    encode_production_workload_release(result.released.release)
                ).hexdigest(),
                "termination": result.terminal.workload.termination.value,
                "exit_code": result.terminal.workload.exit_code,
                "workflow_state_source": str(result.workflow_state.directory),
                "workflow_state_manifest_sha256": hashlib.sha256(
                    (
                        result.workflow_state.directory / "SHA256SUMS"
                    ).read_bytes()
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
