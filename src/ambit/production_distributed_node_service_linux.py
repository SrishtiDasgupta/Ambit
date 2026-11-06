"""Root-owned foreground service for one distributed capture node."""

from __future__ import annotations

import hashlib
import os
import stat
from pathlib import Path

from .production_distributed_node_runtime_linux import (
    ProductionDistributedNodeRuntimeFactory,
)
from .production_distributed_node_sealer import ProductionDistributedNodeSealer
from .production_distributed_node_supervisor_linux import (
    run_production_distributed_deferred_node_supervisor,
)
from .production_snapshot_capture_linux import (
    ProductionSnapshotCaptureConfiguration,
)
from .production_distributed_slurm_hook_helper import (
    ProductionSlurmHookSpool,
    load_production_slurm_hook_plan,
    production_slurm_hook_spool,
)
from .schemas.production_distributed_node_service import (
    ProductionDistributedNodeServiceConfiguration,
)
from .schemas.production_distributed_capture import (
    ProductionDistributedCapturePlan,
    ProductionNodeCaptureTerminal,
)
from .schemas.sensor_bundle import SensorChannel
from .storage.json_production_distributed_node_service import (
    decode_production_distributed_node_service_configuration,
    encode_production_distributed_node_service_configuration,
    write_production_distributed_node_service_configuration,
)


class ProductionDistributedNodeServiceLinuxError(RuntimeError):
    """Raised when a root-owned node service cannot run exactly once."""


def _matching_plan(
    configuration: ProductionDistributedNodeServiceConfiguration,
    trusted_uid: int,
) -> tuple[ProductionSlurmHookSpool, ProductionDistributedCapturePlan]:
    spool = production_slurm_hook_spool(
        coordination_root=configuration.coordination_root,
        job_id=configuration.job_id,
        step_number=configuration.step_number,
        trusted_uid=trusted_uid,
    )
    plan, plan_sha256 = load_production_slurm_hook_plan(
        spool=spool, trusted_uid=trusted_uid
    )
    if (
        plan.run_id != configuration.run_id
        or plan.job_id != configuration.job_id
        or plan.cluster_name != configuration.runtime.cluster_name
        or configuration.node_name not in plan.expected_nodes
        or plan_sha256 != configuration.plan_sha256
    ):
        raise ProductionDistributedNodeServiceLinuxError(
            "node service configuration disagrees with trusted plan"
        )
    return spool, plan


def _stable_bytes(
    path: Path,
    trusted_uid: int,
    label: str,
    *,
    require_executable: bool = False,
) -> bytes:
    descriptor = -1
    try:
        descriptor = os.open(
            path,
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid != trusted_uid
            or before.st_size < 1
            or before.st_size > 256 * 1024 * 1024
            or (require_executable and not before.st_mode & stat.S_IXUSR)
            or before.st_mode & (stat.S_IWGRP | stat.S_IWOTH)
        ):
            raise OSError("unsafe")
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ProductionDistributedNodeServiceLinuxError(
            f"{label} is unavailable or unsafe"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda value: (
        value.st_dev, value.st_ino, value.st_mode, value.st_uid,
        value.st_size, value.st_mtime_ns, value.st_ctime_ns,
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise ProductionDistributedNodeServiceLinuxError(
            f"{label} changed while read"
        )
    return payload


def _write_snapshot_control(path: Path, payload: bytes, trusted_uid: int) -> None:
    try:
        parent = path.parent
        parent.mkdir(mode=0o700, exist_ok=False)
        metadata = parent.lstat()
        if (
            stat.S_ISLNK(metadata.st_mode)
            or not stat.S_ISDIR(metadata.st_mode)
            or metadata.st_uid != trusted_uid
            or stat.S_IMODE(metadata.st_mode) != 0o700
        ):
            raise OSError("unsafe parent")
    except FileExistsError:
        metadata = path.parent.lstat()
        if (
            stat.S_ISLNK(metadata.st_mode)
            or not stat.S_ISDIR(metadata.st_mode)
            or metadata.st_uid != trusted_uid
            or stat.S_IMODE(metadata.st_mode) != 0o700
        ):
            raise ProductionDistributedNodeServiceLinuxError(
                "snapshot control parent is unsafe"
            )
    except OSError as exc:
        raise ProductionDistributedNodeServiceLinuxError(
            "snapshot control parent cannot be created"
        ) from exc
    try:
        descriptor = os.open(
            path,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL
            | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0),
            0o400,
        )
        try:
            os.fchmod(descriptor, 0o400)
            with os.fdopen(descriptor, "wb", closefd=False) as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
        finally:
            os.close(descriptor)
    except OSError as exc:
        raise ProductionDistributedNodeServiceLinuxError(
            "snapshot control cannot be staged"
        ) from exc


def _stage_snapshot_configuration(
    configuration: ProductionDistributedNodeServiceConfiguration,
    trusted_uid: int,
) -> ProductionSnapshotCaptureConfiguration | None:
    """Copy frozen snapshot controls into the unique private runtime root."""

    inputs = configuration.snapshot_inputs
    if inputs is None:
        return None
    root = configuration.runtime.coordination_root
    try:
        metadata = root.lstat()
    except OSError as exc:
        raise ProductionDistributedNodeServiceLinuxError(
            "snapshot runtime root is unavailable"
        ) from exc
    if (
        stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISDIR(metadata.st_mode)
        or metadata.st_uid != trusted_uid
        or stat.S_IMODE(metadata.st_mode) != 0o700
    ):
        raise ProductionDistributedNodeServiceLinuxError(
            "snapshot runtime root is unsafe"
        )
    names = {
        "credential_classification": "credential-classification.json",
        "credential_configuration": "credential-configuration.json",
        "credential_implementation": "credential-implementation.json",
        "device_configuration": "device-configuration.json",
        "device_implementation": "device-implementation.json",
    }
    for field, destination_name in names.items():
        payload = _stable_bytes(
            getattr(inputs, field), trusted_uid, f"snapshot {field}"
        )
        if hashlib.sha256(payload).hexdigest() != getattr(
            inputs, f"{field}_sha256"
        ):
            raise ProductionDistributedNodeServiceLinuxError(
                f"snapshot {field} digest disagrees"
            )
        _write_snapshot_control(
            root / "snapshot-controls" / destination_name,
            payload,
            trusted_uid,
        )
    scontrol = _stable_bytes(
        inputs.scontrol, trusted_uid, "snapshot scontrol", require_executable=True
    )
    if hashlib.sha256(scontrol).hexdigest() != inputs.scontrol_sha256:
        raise ProductionDistributedNodeServiceLinuxError(
            "snapshot scontrol digest disagrees"
        )
    return ProductionSnapshotCaptureConfiguration(
        coordination_root=root,
        credential_capture_relative_path="snapshots/credential-context",
        credential_classification_relative_path=(
            "snapshot-controls/credential-classification.json"
        ),
        credential_configuration_relative_path=(
            "snapshot-controls/credential-configuration.json"
        ),
        credential_implementation_relative_path=(
            "snapshot-controls/credential-implementation.json"
        ),
        device_capture_relative_path="snapshots/device-accelerator",
        device_configuration_relative_path=(
            "snapshot-controls/device-configuration.json"
        ),
        device_implementation_relative_path=(
            "snapshot-controls/device-implementation.json"
        ),
        scontrol_path=inputs.scontrol,
        scontrol_sha256=inputs.scontrol_sha256,
    )


def load_production_distributed_node_service_configuration(
    *,
    path: Path,
    expected_sha256: str,
    trusted_uid: int = 0,
) -> ProductionDistributedNodeServiceConfiguration:
    """Load one exact root-owned canonical service configuration."""

    if (
        not isinstance(path, Path)
        or not path.is_absolute()
        or path == Path("/")
        or ".." in path.parts
        or not isinstance(expected_sha256, str)
        or len(expected_sha256) != 64
        or any(
            character not in "0123456789abcdef"
            for character in expected_sha256
        )
        or isinstance(trusted_uid, bool)
        or not isinstance(trusted_uid, int)
        or trusted_uid < 0
    ):
        raise ProductionDistributedNodeServiceLinuxError(
            "node service configuration reference is invalid"
        )
    payload = _stable_bytes(path, trusted_uid, "node service configuration")
    if hashlib.sha256(payload).hexdigest() != expected_sha256:
        raise ProductionDistributedNodeServiceLinuxError(
            "node service configuration digest disagrees"
        )
    try:
        return decode_production_distributed_node_service_configuration(payload)
    except (TypeError, ValueError) as exc:
        raise ProductionDistributedNodeServiceLinuxError(
            "node service configuration is invalid"
        ) from exc


def load_and_hash_production_distributed_node_service_configuration(
    *,
    path: Path,
    trusted_uid: int = 0,
) -> tuple[ProductionDistributedNodeServiceConfiguration, str]:
    """Load canonical root-owned configuration and return its exact digest."""

    if (
        not isinstance(path, Path)
        or not path.is_absolute()
        or path == Path("/")
        or ".." in path.parts
        or isinstance(trusted_uid, bool)
        or not isinstance(trusted_uid, int)
        or trusted_uid < 0
    ):
        raise ProductionDistributedNodeServiceLinuxError(
            "node service configuration reference is invalid"
        )
    payload = _stable_bytes(path, trusted_uid, "node service configuration")
    try:
        configuration = (
            decode_production_distributed_node_service_configuration(payload)
        )
    except (TypeError, ValueError) as exc:
        raise ProductionDistributedNodeServiceLinuxError(
            "node service configuration is invalid"
        ) from exc
    return configuration, hashlib.sha256(payload).hexdigest()


def materialize_production_distributed_node_service_configuration(
    *,
    configuration: ProductionDistributedNodeServiceConfiguration,
    effective_uid: int | None = None,
    trusted_uid: int = 0,
) -> tuple[Path, str]:
    """Publish one plan-bound service configuration into its trusted spool."""

    uid = os.geteuid() if effective_uid is None else effective_uid
    if (
        not isinstance(configuration, ProductionDistributedNodeServiceConfiguration)
        or uid != 0
        or trusted_uid != 0
        or os.uname().nodename != configuration.node_name
    ):
        raise ProductionDistributedNodeServiceLinuxError(
            "node service materialization identity is invalid"
        )
    spool, _ = _matching_plan(configuration, trusted_uid)
    destination = spool.step / "node-service.json"
    try:
        write_production_distributed_node_service_configuration(
            destination, configuration
        )
    except (OSError, TypeError, ValueError) as exc:
        raise ProductionDistributedNodeServiceLinuxError(
            "node service configuration cannot be published"
        ) from exc
    payload = encode_production_distributed_node_service_configuration(
        configuration
    )
    return destination, hashlib.sha256(payload).hexdigest()


def run_production_distributed_node_service(
    *,
    configuration: ProductionDistributedNodeServiceConfiguration,
    effective_uid: int | None = None,
    trusted_uid: int = 0,
) -> ProductionNodeCaptureTerminal:
    """Run waiting, activation, and terminal ownership in one foreground process."""

    uid = os.geteuid() if effective_uid is None else effective_uid
    if (
        not isinstance(configuration, ProductionDistributedNodeServiceConfiguration)
        or uid != 0
        or trusted_uid != 0
        or os.uname().nodename != configuration.node_name
    ):
        raise ProductionDistributedNodeServiceLinuxError(
            "node service identity is invalid"
        )
    implementation = _stable_bytes(
        configuration.activation_implementation,
        trusted_uid,
        "activation implementation",
    )
    if hashlib.sha256(implementation).hexdigest() != (
        configuration.activation_implementation_sha256
    ):
        raise ProductionDistributedNodeServiceLinuxError(
            "activation implementation digest disagrees"
        )
    spool, plan = _matching_plan(configuration, trusted_uid)
    snapshot_configuration = _stage_snapshot_configuration(
        configuration, trusted_uid
    )
    sealer = ProductionDistributedNodeSealer(
        run_id=configuration.run_id,
        job_id=configuration.job_id,
        node_name=configuration.node_name,
        destination=configuration.seal_destination,
        channel_preconditions=configuration.channel_preconditions,
        step_number=configuration.step_number,
        snapshot_packages=(
            (
                (
                    SensorChannel.CREDENTIAL_CONTEXT,
                    configuration.runtime.coordination_root
                    / "snapshots/credential-context",
                ),
                (
                    SensorChannel.DEVICE_ACCELERATOR,
                    configuration.runtime.coordination_root
                    / "snapshots/device-accelerator",
                ),
            )
            if snapshot_configuration is not None
            else ()
        ),
        invocation_directory=(
            spool.step / "invocations"
            if snapshot_configuration is not None
            else None
        ),
        expected_local_task_count=(
            configuration.expected_local_task_count
            if snapshot_configuration is not None
            else None
        ),
        trusted_uid=trusted_uid,
    )
    factory = ProductionDistributedNodeRuntimeFactory(
        plan=plan,
        spool=spool,
        node_name=configuration.node_name,
        runtime_configuration=configuration.runtime,
        executable_authority=configuration.executable_authority,
        implementation_paths=configuration.implementation_paths,
        channel_preconditions=configuration.channel_preconditions,
        activation_implementation=configuration.activation_implementation,
        registration_path=spool.step / f"capture-ready.{configuration.node_name}.json",
        failure_path=spool.step / f"capture-failure.{configuration.node_name}.json",
        failure_evidence_path=(
            spool.step / f"capture-failure-evidence.{configuration.node_name}.json"
        ),
        sealer=sealer,
        expected_local_task_count=configuration.expected_local_task_count,
        workload_image_sha256=configuration.workload_image_sha256,
        workload_command_argv_sha256=(
            configuration.workload_command_argv_sha256
        ),
        workload_command_argv_sha256s=(
            configuration.workload_command_argv_sha256s
        ),
        apptainer_executable_sha256=(
            configuration.apptainer_executable_sha256
        ),
        apptainer_executable_sha256s=(
            configuration.apptainer_executable_sha256s
        ),
        snapshot_configuration=snapshot_configuration,
        trusted_uid=trusted_uid,
    )
    return run_production_distributed_deferred_node_supervisor(
        run_id=configuration.run_id,
        job_id=configuration.job_id,
        node_name=configuration.node_name,
        activator=factory,
        socket_path=spool.step / "supervisor.sock",
        terminal_path=spool.step / f"capture-terminal.{configuration.node_name}.json",
        failure_evidence_path=(
            spool.step / f"supervisor-failure-evidence.{configuration.node_name}.json"
        ),
        request_timeout_seconds=configuration.request_timeout_seconds,
        effective_uid=uid,
        trusted_uid=trusted_uid,
    )
