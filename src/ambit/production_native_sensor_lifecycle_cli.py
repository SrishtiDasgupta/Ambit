"""Concrete resident-node bridge from native rank events to seven-channel capture."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import sys
from datetime import datetime, timezone
from pathlib import Path

from .production_distributed_node_service_linux import (
    load_and_hash_production_distributed_node_service_configuration,
    materialize_production_distributed_node_service_configuration,
)
from .production_distributed_node_service_systemd_linux import (
    finalize_production_distributed_node_systemd_service,
    start_production_distributed_node_systemd_service,
)
from .production_distributed_node_supervisor_linux import (
    ProductionDistributedNodeActivationRequest,
    activate_production_distributed_node_supervisor,
    register_production_distributed_node_supervisor,
)
from .production_distributed_slurm_hook_helper import (
    prepare_production_slurm_hook_spool,
    publish_production_slurm_activation_subject,
    publish_production_slurm_rank_subject,
)
from .production_event_stream_activation_linux import (
    ProductionEventStreamImplementationPaths,
)
from .production_event_stream_runtime_linux import (
    ProductionEventStreamRuntimeConfiguration,
)
from .trusted_executable_authority_runtime import (
    TrustedExecutableAuthorityRuntimeTemplate,
)
from .production_native_node_lifecycle import production_native_step_node_root
from .schemas.production_distributed_capture import (
    ProductionChannelCaptureScope,
    ProductionDistributedCapturePlan,
    ProductionDistributedChannelScope,
    ProductionNodeCaptureTerminal,
)
from .schemas.production_distributed_node_service import (
    PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V04,
    ProductionDistributedNodeServiceConfiguration,
    ProductionNativeSnapshotInputs,
)
from .schemas.sensor_bundle import SensorChannel
from .storage.json_production_distributed_capture import (
    encode_production_distributed_capture_record,
    encode_production_distributed_capture_plan,
    write_production_distributed_capture_plan,
)


class ProductionNativeSensorLifecycleError(RuntimeError):
    """Raised when one native allocation cannot own its sensor lifecycle."""


_SCOPES = {
    SensorChannel.PROCESS_LIFECYCLE: ProductionChannelCaptureScope.TARGET_AND_DESCENDANTS,
    SensorChannel.FILESYSTEM: ProductionChannelCaptureScope.TARGET_AND_DESCENDANTS,
    SensorChannel.NETWORK_SERVICE: ProductionChannelCaptureScope.EXACT_CGROUP,
    SensorChannel.CREDENTIAL_CONTEXT: ProductionChannelCaptureScope.NODE_SNAPSHOT,
    SensorChannel.SLURM: ProductionChannelCaptureScope.ALLOCATION,
    SensorChannel.APPTAINER: ProductionChannelCaptureScope.INVOCATION,
    SensorChannel.DEVICE_ACCELERATOR: ProductionChannelCaptureScope.RESOURCE_CONDITIONAL,
}

_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_EXECUTABLE_AUTHORITY_QUALIFICATION_RUN = re.compile(
    r"^trusted-executable-authority-qualification-[0-9]{8}-[0-9]{3}$"
)


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode("utf-8")


def _stable(path: Path, expected_sha256: str, trusted_uid: int = 0) -> bytes:
    descriptor = -1
    try:
        descriptor = os.open(
            path,
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0),
        )
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid != trusted_uid
            or not 0 < before.st_size <= 1024 * 1024
            or before.st_mode & (stat.S_IWGRP | stat.S_IWOTH)
        ):
            raise OSError("unsafe")
        payload = os.read(descriptor, 1024 * 1024 + 1)
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ProductionNativeSensorLifecycleError(
            "sensor lifecycle profile is unavailable or unsafe"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda value: (
        value.st_dev, value.st_ino, value.st_mode, value.st_uid,
        value.st_size, value.st_mtime_ns, value.st_ctime_ns,
    )
    if (
        identity(before) != identity(after)
        or len(payload) != before.st_size
        or hashlib.sha256(payload).hexdigest() != expected_sha256
    ):
        raise ProductionNativeSensorLifecycleError(
            "sensor lifecycle profile digest disagrees"
        )
    return payload


def _profile(
    path: Path, digest: str, *, trusted_uid: int = 0
) -> dict[str, object]:
    payload = _stable(path, digest, trusted_uid=trusted_uid)
    try:
        value = json.loads(payload)
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ProductionNativeSensorLifecycleError(
            "sensor lifecycle profile is invalid"
        ) from exc
    required = {
        "schema_version", "compatibility_manifest_sha256",
        "sensor_bundle_plan_sha256", "coordination_root", "runtime_root",
        "seal_root", "supervisor_executable", "supervisor_executable_sha256",
        "systemd_run", "systemd_run_sha256", "systemctl", "systemctl_sha256",
        "activation_implementation", "activation_implementation_sha256",
        "cgroup_probe", "runtime_identity", "process_collector", "process_bpf",
        "filesystem_collector", "filesystem_bpf", "network_lifecycle_collector",
        "network_lifecycle_bpf", "network_connect_collector", "network_connect_bpf",
        "network_dns_collector", "network_dns_bpf", "dns_server_port",
        "executable_handoff_collector", "successful_exec_collector",
        "successful_exec_bpf", "executable_watch_mounts",
        "executable_trust_domain",
        "executable_authority_qualification",
        "implementation_paths", "channel_preconditions",
        "readiness_timeout_seconds", "stop_timeout_seconds",
    }
    snapshot_fields = {
        "credential_classification", "credential_classification_sha256",
        "credential_configuration", "credential_configuration_sha256",
        "credential_implementation", "credential_implementation_sha256",
        "device_configuration", "device_configuration_sha256",
        "device_implementation", "device_implementation_sha256",
        "scontrol", "scontrol_sha256",
    }
    schema_version = value.get("schema_version") if isinstance(value, dict) else None
    qualification = (
        value.get("executable_authority_qualification")
        if isinstance(value, dict)
        else None
    )
    qualification_fields = {
        "run_id", "manifest", "manifest_sha256", "qualification",
        "qualification_sha256", "handoff_sha256", "successful_exec_sha256",
        "successful_exec_bpf_sha256",
    }
    if (
        not isinstance(value, dict)
        or schema_version != "ambit.production-native-sensor-profile/v0.3"
        or set(value) != required | {"snapshot_inputs"}
        or not isinstance(value["snapshot_inputs"], dict)
        or set(value["snapshot_inputs"]) != snapshot_fields
        or not isinstance(qualification, dict)
        or set(qualification) != qualification_fields
        or not isinstance(qualification["run_id"], str)
        or _EXECUTABLE_AUTHORITY_QUALIFICATION_RUN.fullmatch(
            qualification["run_id"]
        ) is None
        or any(
            not isinstance(qualification[field], str)
            or _DIGEST.fullmatch(qualification[field]) is None
            for field in (
                "manifest_sha256", "qualification_sha256", "handoff_sha256",
                "successful_exec_sha256", "successful_exec_bpf_sha256",
            )
        )
        or any(
            not isinstance(qualification[field], str)
            or not Path(qualification[field]).is_absolute()
            or Path(qualification[field]) == Path("/")
            or ".." in Path(qualification[field]).parts
            for field in ("manifest", "qualification")
        )
        or not isinstance(value["executable_watch_mounts"], list)
        or not value["executable_watch_mounts"]
        or any(
            not isinstance(path, str) for path in value["executable_watch_mounts"]
        )
        or value["executable_watch_mounts"]
        != sorted(set(value["executable_watch_mounts"]))
        or _canonical(value) != payload
    ):
        raise ProductionNativeSensorLifecycleError(
            "sensor lifecycle profile is invalid"
        )
    return value


def _path(profile: dict[str, object], field: str) -> Path:
    value = profile[field]
    path = Path(value) if isinstance(value, str) else Path()
    if not path.is_absolute() or path == Path("/") or ".." in path.parts:
        raise ProductionNativeSensorLifecycleError(f"{field} is invalid")
    return path


def _private(path: Path) -> None:
    path.mkdir(parents=True, mode=0o700, exist_ok=True)
    metadata = path.lstat()
    if (
        stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISDIR(metadata.st_mode)
        or metadata.st_uid != 0
        or stat.S_IMODE(metadata.st_mode) != 0o700
    ):
        raise ProductionNativeSensorLifecycleError(
            "sensor lifecycle directory is unsafe"
        )


def _preconditions(profile: dict[str, object]) -> tuple[tuple[SensorChannel, Path], ...]:
    values = profile["channel_preconditions"]
    if not isinstance(values, list):
        raise ProductionNativeSensorLifecycleError("channel preconditions are invalid")
    try:
        result = tuple(
            (SensorChannel(item["channel"]), Path(item["path"])) for item in values
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ProductionNativeSensorLifecycleError(
            "channel preconditions are invalid"
        ) from exc
    if tuple(item[0] for item in result) != tuple(SensorChannel):
        raise ProductionNativeSensorLifecycleError(
            "channel preconditions are incomplete or reordered"
        )
    return result


def _activate(arguments: argparse.Namespace, profile: dict[str, object]) -> None:
    node_name = os.uname().nodename
    nodes = tuple(arguments.allocated_node)
    if (
        node_name not in nodes
        or nodes != tuple(sorted(set(nodes)))
        or arguments.local_task_id != 0
        or arguments.expected_task_count % len(nodes) != 0
    ):
        raise ProductionNativeSensorLifecycleError(
            "sensor activation disagrees with scheduler placement"
        )
    invocation = (
        arguments.workload_image_sha256,
        tuple(arguments.workload_command_argv_sha256 or ()),
        tuple(arguments.apptainer_executable_sha256 or ()),
    )
    if any(
        not (
            isinstance(value, str)
            and len(value) == 64
            and not any(character not in "0123456789abcdef" for character in value)
            or isinstance(value, tuple)
            and value
            and value == tuple(sorted(set(value)))
            and all(
                len(item) == 64
                and not any(character not in "0123456789abcdef" for character in item)
                for item in value
            )
        )
        for value in invocation
    ):
        raise ProductionNativeSensorLifecycleError(
            "sensor activation lacks frozen workload invocation"
        )
    if profile.get("schema_version") != "ambit.production-native-sensor-profile/v0.3":
        raise ProductionNativeSensorLifecycleError(
            "sensor activation lacks frozen snapshot inputs"
        )
    snapshot = profile.get("snapshot_inputs")
    if not isinstance(snapshot, dict):
        raise ProductionNativeSensorLifecycleError(
            "sensor activation snapshot inputs are invalid"
        )
    coordination_root = _path(profile, "coordination_root")
    runtime_root = production_native_step_node_root(
        root=_path(profile, "runtime_root"),
        job_id=arguments.job_id,
        step_number=arguments.step_number,
        node_name=node_name,
    )
    seal_root = production_native_step_node_root(
        root=_path(profile, "seal_root"),
        job_id=arguments.job_id,
        step_number=arguments.step_number,
        node_name=node_name,
    )
    for path in (coordination_root, runtime_root, seal_root):
        _private(path)
    source_root = coordination_root / f"plan_source_{arguments.job_id}_{arguments.step_number}"
    _private(source_root)
    plan = ProductionDistributedCapturePlan(
        run_id=arguments.run_id,
        nonce=arguments.request_sha256,
        cluster_name=arguments.cluster_name,
        job_id=arguments.job_id,
        expected_nodes=nodes,
        release_sha256=arguments.request_sha256,
        compatibility_manifest_sha256=profile["compatibility_manifest_sha256"],
        sensor_bundle_plan_sha256=profile["sensor_bundle_plan_sha256"],
        channel_scopes=tuple(
            ProductionDistributedChannelScope(channel=channel, scope=_SCOPES[channel])
            for channel in SensorChannel
        ),
        created_at_utc=datetime.fromisoformat(
            arguments.plan_created_at_utc.removesuffix("Z") + "+00:00"
        ),
    )
    plan_path = source_root / "plan.json"
    write_production_distributed_capture_plan(plan_path, plan)
    plan_sha256 = hashlib.sha256(
        encode_production_distributed_capture_plan(plan)
    ).hexdigest()
    spool, _ = prepare_production_slurm_hook_spool(
        coordination_root=coordination_root,
        job_id=arguments.job_id,
        step_number=arguments.step_number,
        plan_path=plan_path,
        plan_sha256=plan_sha256,
    )
    publish_production_slurm_activation_subject(
        coordination_root=coordination_root,
        job_id=arguments.job_id,
        step_number=arguments.step_number,
        local_task_id=arguments.local_task_id,
        task_pid=arguments.task_pid,
        observed_at_utc=datetime.now(timezone.utc),
        observed_host_name=node_name,
    )
    implementation_paths = profile["implementation_paths"]
    if not isinstance(implementation_paths, dict):
        raise ProductionNativeSensorLifecycleError("implementation paths are invalid")
    runtime = ProductionEventStreamRuntimeConfiguration(
        run_id=arguments.run_id,
        coordination_root=runtime_root,
        cluster_name=arguments.cluster_name,
        cgroup_root=Path("/sys/fs/cgroup"),
        cgroup_probe=_path(profile, "cgroup_probe"),
        runtime_identity=_path(profile, "runtime_identity"),
        process_collector=_path(profile, "process_collector"),
        process_bpf=_path(profile, "process_bpf"),
        filesystem_collector=_path(profile, "filesystem_collector"),
        filesystem_bpf=_path(profile, "filesystem_bpf"),
        network_lifecycle_collector=_path(profile, "network_lifecycle_collector"),
        network_lifecycle_bpf=_path(profile, "network_lifecycle_bpf"),
        network_connect_collector=_path(profile, "network_connect_collector"),
        network_connect_bpf=_path(profile, "network_connect_bpf"),
        network_dns_collector=_path(profile, "network_dns_collector"),
        network_dns_bpf=_path(profile, "network_dns_bpf"),
        dns_server_port=profile["dns_server_port"],
        process_output_relative_path="process",
        filesystem_output_relative_path="filesystem",
        network_output_relative_path="network",
        readiness_timeout_seconds=profile["readiness_timeout_seconds"],
        stop_timeout_seconds=profile["stop_timeout_seconds"],
    )
    configuration = ProductionDistributedNodeServiceConfiguration(
        run_id=arguments.run_id,
        job_id=arguments.job_id,
        step_number=arguments.step_number,
        node_name=node_name,
        coordination_root=coordination_root,
        plan_sha256=plan_sha256,
        service_executable=_path(profile, "supervisor_executable"),
        service_executable_sha256=profile["supervisor_executable_sha256"],
        systemd_run=_path(profile, "systemd_run"),
        systemd_run_sha256=profile["systemd_run_sha256"],
        systemctl=_path(profile, "systemctl"),
        systemctl_sha256=profile["systemctl_sha256"],
        activation_implementation=_path(profile, "activation_implementation"),
        activation_implementation_sha256=profile["activation_implementation_sha256"],
        runtime=runtime,
        implementation_paths=ProductionEventStreamImplementationPaths(
            process=implementation_paths["process"],
            filesystem=implementation_paths["filesystem"],
            network=implementation_paths["network"],
        ),
        channel_preconditions=_preconditions(profile),
        seal_destination=seal_root,
        expected_local_task_count=(
            arguments.expected_task_count // len(nodes)
        ),
        request_timeout_seconds=profile["readiness_timeout_seconds"],
        workload_image_sha256=arguments.workload_image_sha256,
        workload_command_argv_sha256=None,
        workload_command_argv_sha256s=tuple(
            arguments.workload_command_argv_sha256
        ),
        apptainer_executable_sha256=None,
        apptainer_executable_sha256s=tuple(
            arguments.apptainer_executable_sha256
        ),
        schema_version="ambit.production-distributed-node-service/v0.7",
        executable_authority=TrustedExecutableAuthorityRuntimeTemplate(
            handoff_collector=_path(profile, "executable_handoff_collector"),
            successful_exec_collector=_path(
                profile, "successful_exec_collector"
            ),
            successful_exec_bpf=_path(profile, "successful_exec_bpf"),
            watched_mounts=tuple(
                Path(path) for path in profile["executable_watch_mounts"]
            ),
            trust_domain=profile["executable_trust_domain"],
            output_relative_path="executable-authority",
        ),
        snapshot_inputs=ProductionNativeSnapshotInputs(
            credential_classification=_path(snapshot, "credential_classification"),
            credential_classification_sha256=snapshot[
                "credential_classification_sha256"
            ],
            credential_configuration=_path(snapshot, "credential_configuration"),
            credential_configuration_sha256=snapshot[
                "credential_configuration_sha256"
            ],
            credential_implementation=_path(snapshot, "credential_implementation"),
            credential_implementation_sha256=snapshot[
                "credential_implementation_sha256"
            ],
            device_configuration=_path(snapshot, "device_configuration"),
            device_configuration_sha256=snapshot["device_configuration_sha256"],
            device_implementation=_path(snapshot, "device_implementation"),
            device_implementation_sha256=snapshot["device_implementation_sha256"],
            scontrol=_path(snapshot, "scontrol"),
            scontrol_sha256=snapshot["scontrol_sha256"],
        ),
    )
    configuration_path, configuration_sha256 = (
        materialize_production_distributed_node_service_configuration(
            configuration=configuration
        )
    )
    start_production_distributed_node_systemd_service(
        configuration=configuration,
        configuration_path=configuration_path,
        configuration_sha256=configuration_sha256,
    )
    activate_production_distributed_node_supervisor(
        socket_path=spool.step / "supervisor.sock",
        activation=ProductionDistributedNodeActivationRequest(
            job_id=arguments.job_id,
            step_number=arguments.step_number,
            local_task_id=0,
            task_pid=arguments.task_pid,
        ),
        expected_run_id=arguments.run_id,
        expected_node_name=node_name,
        timeout_seconds=profile["readiness_timeout_seconds"],
    )


def _finalize(
    arguments: argparse.Namespace, profile: dict[str, object]
) -> ProductionNodeCaptureTerminal:
    configuration, _digest = load_and_hash_production_distributed_node_service_configuration(
        path=(
            _path(profile, "coordination_root")
            / f"job_{arguments.job_id}"
            / f"step_{arguments.step_number}"
            / "node-service.json"
        )
    )
    return finalize_production_distributed_node_systemd_service(
        configuration=configuration
    )


def _register_rank(
    arguments: argparse.Namespace, profile: dict[str, object]
) -> None:
    """Retain one non-activation rank identity after the local spool exists."""

    publish_production_slurm_rank_subject(
        coordination_root=_path(profile, "coordination_root"),
        job_id=arguments.job_id,
        step_number=arguments.step_number,
        local_task_id=arguments.local_task_id,
        task_pid=arguments.task_pid,
        observed_at_utc=datetime.now(timezone.utc),
        observed_host_name=os.uname().nodename,
    )
    register_production_distributed_node_supervisor(
        socket_path=(
            _path(profile, "coordination_root")
            / f"job_{arguments.job_id}"
            / f"step_{arguments.step_number}"
            / "supervisor.sock"
        ),
        registration=ProductionDistributedNodeActivationRequest(
            job_id=arguments.job_id,
            step_number=arguments.step_number,
            local_task_id=arguments.local_task_id,
            task_pid=arguments.task_pid,
        ),
        timeout_seconds=profile["readiness_timeout_seconds"],
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ambit-native-sensor-lifecycle-v01")
    actions = parser.add_subparsers(dest="action", required=True)
    activate = actions.add_parser("activate")
    activate.add_argument("--profile", required=True, type=Path)
    activate.add_argument("--profile-sha256", required=True)
    for name in ("job-id", "step-number", "global-task-id", "local-task-id", "task-pid", "expected-task-count"):
        activate.add_argument(f"--{name}", required=True, type=int)
    activate.add_argument("--run-id", required=True)
    activate.add_argument("--cluster-name", required=True)
    activate.add_argument("--request-sha256", required=True)
    activate.add_argument("--plan-created-at-utc", required=True)
    activate.add_argument("--workload-image-sha256")
    activate.add_argument("--workload-command-argv-sha256", action="append")
    activate.add_argument("--apptainer-executable-sha256", action="append")
    activate.add_argument("--allocated-node", required=True, action="append")
    finalize = actions.add_parser("finalize")
    finalize.add_argument("--profile", required=True, type=Path)
    finalize.add_argument("--profile-sha256", required=True)
    finalize.add_argument("--job-id", required=True, type=int)
    finalize.add_argument("--step-number", required=True, type=int)
    register_rank = actions.add_parser("register-rank")
    register_rank.add_argument("--profile", required=True, type=Path)
    register_rank.add_argument("--profile-sha256", required=True)
    register_rank.add_argument("--job-id", required=True, type=int)
    register_rank.add_argument("--step-number", required=True, type=int)
    register_rank.add_argument("--local-task-id", required=True, type=int)
    register_rank.add_argument("--task-pid", required=True, type=int)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        profile = _profile(arguments.profile, arguments.profile_sha256)
        if arguments.action == "activate":
            _activate(arguments, profile)
            report = {
                "disposition": "ready",
                "job_id": arguments.job_id,
                "step_number": arguments.step_number,
                "verification": "pass",
            }
        elif arguments.action == "register-rank":
            _register_rank(arguments, profile)
            report = {
                "disposition": "rank-retained",
                "job_id": arguments.job_id,
                "local_task_id": arguments.local_task_id,
                "step_number": arguments.step_number,
                "verification": "pass",
            }
        else:
            terminal = _finalize(arguments, profile)
            report = {
                "disposition": "terminal",
                "job_id": arguments.job_id,
                "step_number": arguments.step_number,
                "terminal": json.loads(
                    encode_production_distributed_capture_record(terminal)
                ),
                "verification": "pass",
            }
        sys.stdout.buffer.write(_canonical(report))
    except Exception as exc:
        print(f"ambit-native-sensor-lifecycle-v01: {exc}", file=sys.stderr)
        return 65
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
