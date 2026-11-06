"""Construct one distributed node capture from trusted Slurm post-fork evidence."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Callable

from .production_distributed_node_helper_linux import (
    ProductionDistributedNodeFinalization,
    ProductionDistributedNodeLiveCapture,
    activate_production_distributed_node_capture,
)
from .production_distributed_node_supervisor_linux import (
    ProductionDistributedNodeActivationRequest,
)
from .production_distributed_seven_channel_runtime import (
    ProductionDistributedEventStreamResults,
    activate_production_distributed_seven_channel_runtime,
)
from .production_distributed_slurm_hook_helper import (
    ProductionSlurmHookSpool,
    load_production_slurm_hook_plan,
    load_production_slurm_task_subject,
)
from .production_event_stream_activation_linux import (
    ProductionEventStreamImplementationPaths,
    build_production_event_stream_activations,
)
from .production_event_stream_runtime_linux import (
    ProductionEventStreamRuntimeActivator,
    ProductionEventStreamRuntimeConfiguration,
)
from .production_snapshot_capture_linux import (
    ProductionSnapshotActivations,
    ProductionSnapshotCaptureConfiguration,
    capture_production_snapshot_activations,
)
from .schemas.production_distributed_capture import (
    ProductionDistributedCapturePlan,
)
from .schemas.sensor_bundle import SensorChannel
from .schemas.production_workload_barrier import ProductionWorkloadReady
from .trusted_executable_authority_runtime import (
    TrustedExecutableAuthorityRuntimeTemplate,
)


class ProductionDistributedNodeRuntimeLinuxError(RuntimeError):
    """Raised when trusted task evidence cannot activate one node runtime."""


NodeSealer = Callable[
    [ProductionDistributedEventStreamResults],
    ProductionDistributedNodeFinalization,
]
RuntimeActivatorFactory = Callable[
    [ProductionEventStreamRuntimeConfiguration],
    ProductionEventStreamRuntimeActivator,
]
SnapshotActivator = Callable[..., ProductionSnapshotActivations]


def _job_cgroup(
    *,
    cgroup_root: Path,
    subject_cgroup_path: str,
    job_id: int,
) -> Path:
    parts = PurePosixPath(subject_cgroup_path).parts
    marker = f"job_{job_id}"
    if (
        not parts
        or parts[0] != "/"
        or parts.count(marker) != 1
        or any(part in {".", ".."} for part in parts)
    ):
        raise ProductionDistributedNodeRuntimeLinuxError(
            "runtime subject does not identify the frozen job cgroup"
        )
    index = parts.index(marker)
    return cgroup_root.joinpath(*parts[1 : index + 1])


@dataclass(frozen=True)
class ProductionDistributedNodeRuntimeFactory:
    """Source-bound callable consumed by the deferred node supervisor."""

    plan: ProductionDistributedCapturePlan
    spool: ProductionSlurmHookSpool
    node_name: str
    runtime_configuration: ProductionEventStreamRuntimeConfiguration
    executable_authority: TrustedExecutableAuthorityRuntimeTemplate
    implementation_paths: ProductionEventStreamImplementationPaths
    channel_preconditions: tuple[tuple[SensorChannel, Path], ...]
    activation_implementation: Path
    registration_path: Path
    failure_path: Path
    failure_evidence_path: Path
    sealer: NodeSealer
    expected_local_task_count: int
    workload_image_sha256: str | None = None
    workload_command_argv_sha256: str | None = None
    workload_command_argv_sha256s: tuple[str, ...] | None = None
    apptainer_executable_sha256: str | None = None
    apptainer_executable_sha256s: tuple[str, ...] | None = None
    snapshot_configuration: ProductionSnapshotCaptureConfiguration | None = None
    trusted_uid: int = 0
    runtime_activator_factory: RuntimeActivatorFactory = (
        ProductionEventStreamRuntimeActivator
    )
    snapshot_activator: SnapshotActivator = capture_production_snapshot_activations

    def __post_init__(self) -> None:
        if (
            not isinstance(self.plan, ProductionDistributedCapturePlan)
            or not isinstance(self.spool, ProductionSlurmHookSpool)
            or self.node_name not in self.plan.expected_nodes
            or not isinstance(
                self.runtime_configuration,
                ProductionEventStreamRuntimeConfiguration,
            )
            or self.runtime_configuration.run_id != self.plan.run_id
            or self.runtime_configuration.cluster_name != self.plan.cluster_name
            or not isinstance(
                self.executable_authority,
                TrustedExecutableAuthorityRuntimeTemplate,
            )
            or not isinstance(
                self.implementation_paths,
                ProductionEventStreamImplementationPaths,
            )
            or not isinstance(self.channel_preconditions, tuple)
            or tuple(
                item[0]
                for item in self.channel_preconditions
                if isinstance(item, tuple) and len(item) == 2
            )
            != tuple(SensorChannel)
            or any(
                not isinstance(item[1], Path) or not item[1].is_absolute()
                for item in self.channel_preconditions
            )
            or any(
                not isinstance(path, Path)
                or not path.is_absolute()
                or path == Path("/")
                or ".." in path.parts
                for path in (
                    self.activation_implementation,
                    self.registration_path,
                    self.failure_path,
                    self.failure_evidence_path,
                )
            )
            or not callable(self.sealer)
            or isinstance(self.expected_local_task_count, bool)
            or not isinstance(self.expected_local_task_count, int)
            or self.expected_local_task_count < 1
            or not callable(self.runtime_activator_factory)
            or not callable(self.snapshot_activator)
            or (
                self.workload_command_argv_sha256 is not None
                and self.workload_command_argv_sha256s is not None
            )
            or (
                any(
                    value is not None
                    for value in (
                        self.workload_image_sha256,
                        (
                            self.workload_command_argv_sha256
                            if self.workload_command_argv_sha256s is None
                            else self.workload_command_argv_sha256s
                        ),
                        self.apptainer_executable_sha256,
                        self.apptainer_executable_sha256s,
                    )
                )
                and any(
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
                    for value in (
                        self.workload_image_sha256,
                        (
                            self.workload_command_argv_sha256
                            if self.workload_command_argv_sha256s is None
                            else self.workload_command_argv_sha256s
                        ),
                        (
                            self.apptainer_executable_sha256
                            if self.apptainer_executable_sha256s is None
                            else self.apptainer_executable_sha256s
                        ),
                    )
                )
            )
            or isinstance(self.trusted_uid, bool)
            or not isinstance(self.trusted_uid, int)
            or self.trusted_uid < 0
            or (
                self.snapshot_configuration is not None
                and not isinstance(
                    self.snapshot_configuration,
                    ProductionSnapshotCaptureConfiguration,
                )
            )
            or (
                self.snapshot_configuration is not None
                and any(
                    value is None
                    for value in (
                        self.workload_image_sha256,
                        (
                            self.workload_command_argv_sha256
                            if self.workload_command_argv_sha256s is None
                            else self.workload_command_argv_sha256s
                        ),
                        (
                            self.apptainer_executable_sha256
                            if self.apptainer_executable_sha256s is None
                            else self.apptainer_executable_sha256s
                        ),
                    )
                )
            )
        ):
            raise ProductionDistributedNodeRuntimeLinuxError(
                "distributed node runtime factory is invalid"
            )

    def __call__(
        self,
        activation: ProductionDistributedNodeActivationRequest,
    ) -> ProductionDistributedNodeLiveCapture:
        step_name = self.spool.step.name
        try:
            if not step_name.startswith("step_"):
                raise ValueError("prefix")
            step_text = step_name.removeprefix("step_")
            step_number = int(step_text)
            if str(step_number) != step_text or step_number < 0:
                raise ValueError("canonical")
        except ValueError as exc:
            raise ProductionDistributedNodeRuntimeLinuxError(
                "trusted spool step identity is invalid"
            ) from exc
        if (
            not isinstance(activation, ProductionDistributedNodeActivationRequest)
            or activation.job_id != self.plan.job_id
            or activation.step_number != step_number
            or activation.local_task_id != 0
        ):
            raise ProductionDistributedNodeRuntimeLinuxError(
                "distributed node activation identity disagrees"
            )
        spool_plan, _ = load_production_slurm_hook_plan(
            spool=self.spool, trusted_uid=self.trusted_uid
        )
        if spool_plan != self.plan:
            raise ProductionDistributedNodeRuntimeLinuxError(
                "runtime plan disagrees with trusted spool plan"
            )
        subject = load_production_slurm_task_subject(
            spool=self.spool,
            node_name=self.node_name,
            local_task_id=activation.local_task_id,
            trusted_uid=self.trusted_uid,
        )
        if subject.pid != activation.task_pid:
            raise ProductionDistributedNodeRuntimeLinuxError(
                "activation PID disagrees with trusted task subject"
            )
        job_cgroup = _job_cgroup(
            cgroup_root=self.runtime_configuration.cgroup_root,
            subject_cgroup_path=subject.cgroup_path,
            job_id=self.plan.job_id,
        )
        try:
            runtimes = self.runtime_activator_factory(
                self.runtime_configuration
            )
        except Exception as exc:
            raise ProductionDistributedNodeRuntimeLinuxError(
                "event-stream runtime construction failed"
            ) from exc
        for field in (
            "activate_process_job_scope",
            "activate_executable_authority_job_scope",
            "activate_filesystem_job_scope",
            "activate_network_subject",
        ):
            if not callable(getattr(runtimes, field, None)):
                raise ProductionDistributedNodeRuntimeLinuxError(
                    "event-stream runtime activator is incomplete"
                )

        def activate_runtime():
            if self.snapshot_configuration is not None:
                self.snapshot_activator(
                    configuration=self.snapshot_configuration,
                    ready=ProductionWorkloadReady(
                        run_id=self.plan.run_id,
                        nonce=self.plan.nonce,
                        created_at_utc=datetime.now(timezone.utc),
                        subject=subject,
                        sif_sha256=self.workload_image_sha256,
                        command_argv_sha256=(
                            self.workload_command_argv_sha256
                            if self.workload_command_argv_sha256s is None
                            else self.workload_command_argv_sha256s[0]
                        ),
                    ),
                )

            def activate_rank_network(
                request: ProductionDistributedNodeActivationRequest,
            ):
                if (
                    request.job_id != self.plan.job_id
                    or request.step_number != step_number
                    or request.local_task_id < 1
                    or request.local_task_id >= self.expected_local_task_count
                ):
                    raise ProductionDistributedNodeRuntimeLinuxError(
                        "network rank registration identity disagrees"
                    )
                rank_subject = load_production_slurm_task_subject(
                    spool=self.spool,
                    node_name=self.node_name,
                    local_task_id=request.local_task_id,
                    trusted_uid=self.trusted_uid,
                )
                if rank_subject.pid != request.task_pid:
                    raise ProductionDistributedNodeRuntimeLinuxError(
                        "network rank PID disagrees with trusted task subject"
                    )
                session = runtimes.activate_network_subject(
                    rank_subject,
                    output_relative_path=(
                        f"{self.runtime_configuration.network_output_relative_path}"
                        f"/rank-{request.local_task_id}"
                    ),
                )
                try:
                    build_production_event_stream_activations(
                        coordination_root=(
                            self.runtime_configuration.coordination_root
                        ),
                        process_session=runtime.process_session,
                        filesystem_session=runtime.filesystem_session,
                        network_session=session,
                        implementation_paths=self.implementation_paths,
                    )
                except Exception:
                    if session.is_active:
                        session.abort("network-rank-activation-proof-failed")
                    raise
                return session

            runtime = activate_production_distributed_seven_channel_runtime(
                coordination_root=(
                    self.runtime_configuration.coordination_root
                ),
                implementation_paths=self.implementation_paths,
                channel_preconditions=self.channel_preconditions,
                process_activator=lambda: runtimes.activate_process_job_scope(
                    subject
                ),
                executable_authority_activator=lambda: (
                    runtimes.activate_executable_authority_job_scope(
                        subject, self.executable_authority
                    )
                ),
                filesystem_activator=lambda: (
                    runtimes.activate_filesystem_job_scope(subject)
                ),
                network_activator=lambda: runtimes.activate_network_subject(
                    subject,
                    output_relative_path=(
                        f"{self.runtime_configuration.network_output_relative_path}"
                        "/rank-0"
                    ),
                ),
                rank_network_activator=activate_rank_network,
                expected_network_rank_count=self.expected_local_task_count,
                sealer=self.sealer,
            )
            return runtime

        try:
            return activate_production_distributed_node_capture(
                plan=self.plan,
                node_name=self.node_name,
                scheduler_job_id=activation.job_id,
                job_cgroup_path=job_cgroup,
                activation_implementation=self.activation_implementation,
                registration_path=self.registration_path,
                failure_path=self.failure_path,
                failure_evidence_path=self.failure_evidence_path,
                activator=activate_runtime,
            )
        except Exception as exc:
            if isinstance(exc, ProductionDistributedNodeRuntimeLinuxError):
                raise
            raise ProductionDistributedNodeRuntimeLinuxError(
                "distributed node runtime activation failed"
            ) from exc
