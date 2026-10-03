"""Linux calibration lifecycle coordination behind an injected backend.

This module owns ordering and failure-safe cleanup. The backend owns concrete Linux
and process operations; a production backend is deliberately added separately.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable, Protocol

from .process_sensor_calibration_run import (
    CalibrationExecutionContext,
    CalibrationExecutionOutput,
    CalibrationExecutor,
)
from .process_sensor_calibration_validator import (
    validate_process_sensor_calibration,
)
from .schemas.process_sensor_calibration import (
    CalibrationFailure,
    CalibrationProvenance,
    ProcessSensorCalibrationCell,
    ProcessSensorCalibrationResult,
    ProcessSensorCalibrationValidationError,
    ProcessStressWorkload,
)
from .schemas.process_sensor_records import ProcessSensorScopeMatch
from .schemas.run_artifacts import VersionedReference
from .storage.json_run_artifacts import sha256_file


class LinuxCalibrationConfigurationError(ValueError):
    """Raised when trusted Linux executor configuration is unsafe or incomplete."""


def _positive_integer(value: int, field: str) -> None:
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise LinuxCalibrationConfigurationError(
            f"{field} must be a positive integer"
        )


@dataclass(frozen=True)
class LinuxCalibrationConfiguration:
    """Trusted, campaign-level inputs for the direct Linux calibration executor."""

    collector_executable: Path
    bpf_object: Path
    workload_executable: Path
    cgroup_parent: Path
    cluster_name: str
    readiness_timeout_seconds: int
    stop_timeout_seconds: int
    collector_version: VersionedReference
    validator_version: VersionedReference

    def __post_init__(self) -> None:
        for field in (
            "collector_executable",
            "bpf_object",
            "workload_executable",
            "cgroup_parent",
        ):
            value = getattr(self, field)
            if not isinstance(value, Path) or not value.is_absolute():
                raise LinuxCalibrationConfigurationError(
                    f"{field} must be an absolute Path"
                )
        if self.cgroup_parent == Path("/"):
            raise LinuxCalibrationConfigurationError(
                "cgroup_parent cannot be the filesystem root"
            )
        if not isinstance(self.cluster_name, str) or not self.cluster_name.strip():
            raise LinuxCalibrationConfigurationError(
                "cluster_name must be non-empty text"
            )
        _positive_integer(
            self.readiness_timeout_seconds, "readiness_timeout_seconds"
        )
        _positive_integer(self.stop_timeout_seconds, "stop_timeout_seconds")
        if not isinstance(self.collector_version, VersionedReference):
            raise LinuxCalibrationConfigurationError(
                "collector_version must be a VersionedReference"
            )
        if not isinstance(self.validator_version, VersionedReference):
            raise LinuxCalibrationConfigurationError(
                "validator_version must be a VersionedReference"
            )


@dataclass(frozen=True)
class LinuxHostIdentity:
    """Host facts captured independently by the trusted executor backend."""

    node_name: str
    boot_id: str
    kernel_release: str
    kernel_btf_sha256: str


@dataclass(frozen=True)
class CollectorLaunchRequest:
    """Complete trusted input for one collector process."""

    executable: Path
    bpf_object: Path
    cluster_name: str
    target_cgroup: Path
    scope_match: ProcessSensorScopeMatch
    ring_capacity_bytes: int
    drain_interval_microseconds: int
    cpu: int
    process_stream_path: Path
    stderr_path: Path


@dataclass(frozen=True)
class WorkloadLaunchRequest:
    """Complete trusted input for one deterministic calibration workload."""

    executable: Path
    workload: ProcessStressWorkload
    workload_cgroup: Path
    cpu: int
    timeout_seconds: int
    stdout_path: Path
    stderr_path: Path


class LinuxCollectorHandle(Protocol):
    """Opaque backend handle retaining independently verified affinity."""

    actual_affinity: tuple[int, ...]


class LinuxCalibrationBackend(Protocol):
    """Narrow boundary for privileged Linux and process operations."""

    def bpf_inventory(self) -> tuple[str, ...]: ...

    def host_identity(self) -> LinuxHostIdentity: ...

    def create_cgroup(self, path: Path) -> None: ...

    def cgroup_id(self, path: Path) -> int: ...

    def start_collector(
        self, request: CollectorLaunchRequest
    ) -> LinuxCollectorHandle: ...

    def wait_collector_ready(
        self, handle: LinuxCollectorHandle, timeout_seconds: int
    ) -> None: ...

    def run_workload(self, request: WorkloadLaunchRequest) -> tuple[int, ...]: ...

    def stop_collector(
        self, handle: LinuxCollectorHandle, timeout_seconds: int
    ) -> bool:
        """Return whether the collector finalized, clean or incomplete."""
        ...

    def remove_cgroup(self, path: Path) -> bool: ...


CalibrationValidator = Callable[..., ProcessSensorCalibrationResult]
Clock = Callable[[], datetime]


def _cgroup_paths(
    configuration: LinuxCalibrationConfiguration,
    context: CalibrationExecutionContext,
) -> tuple[Path, Path]:
    target = configuration.cgroup_parent / context.plan.run_id
    if context.cell.scope_match is ProcessSensorScopeMatch.EXACT:
        return target, target
    return target, target / "worker"


def make_linux_calibration_executor(
    configuration: LinuxCalibrationConfiguration,
    *,
    backend: LinuxCalibrationBackend,
    validator: CalibrationValidator = validate_process_sensor_calibration,
    clock: Clock,
) -> CalibrationExecutor:
    """Return one executor that coordinates a direct privileged Linux run."""

    def execute(context: CalibrationExecutionContext) -> CalibrationExecutionOutput:
        target_cgroup, workload_cgroup = _cgroup_paths(configuration, context)
        inventory_before = backend.bpf_inventory()
        host = backend.host_identity()
        created: list[Path] = []
        handle: LinuxCollectorHandle | None = None
        stop_attempted = False
        collector_finalized = True
        cleanup_clean = True
        inventory_after: tuple[str, ...] | None = None
        collector_affinity: tuple[int, ...] | None = None
        workload_affinity: tuple[int, ...] | None = None
        target_cgroup_id: int | None = None
        workload_cgroup_id: int | None = None

        try:
            backend.create_cgroup(target_cgroup)
            created.append(target_cgroup)
            if workload_cgroup != target_cgroup:
                backend.create_cgroup(workload_cgroup)
                created.append(workload_cgroup)

            target_cgroup_id = backend.cgroup_id(target_cgroup)
            workload_cgroup_id = backend.cgroup_id(workload_cgroup)
            handle = backend.start_collector(
                CollectorLaunchRequest(
                    executable=configuration.collector_executable,
                    bpf_object=configuration.bpf_object,
                    cluster_name=configuration.cluster_name,
                    target_cgroup=target_cgroup,
                    scope_match=context.cell.scope_match,
                    ring_capacity_bytes=context.cell.ring_capacity_bytes,
                    drain_interval_microseconds=(
                        context.cell.drain_interval_microseconds
                    ),
                    cpu=context.cell.collector_cpu,
                    process_stream_path=context.process_stream_path,
                    stderr_path=context.collector_stderr_path,
                )
            )
            collector_affinity = tuple(handle.actual_affinity)
            backend.wait_collector_ready(
                handle, configuration.readiness_timeout_seconds
            )
            workload_affinity = tuple(
                backend.run_workload(
                    WorkloadLaunchRequest(
                        executable=configuration.workload_executable,
                        workload=context.cell.workload,
                        workload_cgroup=workload_cgroup,
                        cpu=context.cell.workload_cpu,
                        timeout_seconds=context.cell.timeout_seconds,
                        stdout_path=context.workload_record_path,
                        stderr_path=context.workload_stderr_path,
                    )
                )
            )
            stop_attempted = True
            collector_finalized = backend.stop_collector(
                handle, configuration.stop_timeout_seconds
            )
        finally:
            if handle is not None and not stop_attempted:
                try:
                    backend.stop_collector(handle, configuration.stop_timeout_seconds)
                except Exception:
                    pass
            for path in reversed(created):
                try:
                    if not backend.remove_cgroup(path):
                        cleanup_clean = False
                except Exception:
                    cleanup_clean = False
            inventory_after = backend.bpf_inventory()

        assert target_cgroup_id is not None
        assert workload_cgroup_id is not None
        assert collector_affinity is not None
        assert workload_affinity is not None
        assert inventory_after is not None

        failures: set[CalibrationFailure] = set()
        if not collector_finalized:
            failures.add(CalibrationFailure.COLLECTOR_STOP_FAILED)
        if not cleanup_clean:
            failures.add(CalibrationFailure.CGROUP_CLEANUP_FAILED)
        if inventory_after != inventory_before:
            failures.add(CalibrationFailure.BPF_INVENTORY_CHANGED)

        try:
            provenance = CalibrationProvenance(
                run_id=context.plan.run_id,
                captured_at_utc=clock(),
                cluster_name=configuration.cluster_name,
                node_name=host.node_name,
                boot_id=host.boot_id,
                kernel_release=host.kernel_release,
                kernel_btf_sha256=host.kernel_btf_sha256,
                collector_sha256=sha256_file(configuration.collector_executable),
                bpf_object_sha256=sha256_file(configuration.bpf_object),
                workload_sha256=sha256_file(configuration.workload_executable),
                target_cgroup_path=str(target_cgroup),
                target_cgroup_id=target_cgroup_id,
                workload_cgroup_path=str(workload_cgroup),
                workload_cgroup_id=workload_cgroup_id,
                requested_workload_cpu=context.cell.workload_cpu,
                requested_collector_cpu=context.cell.collector_cpu,
                actual_workload_affinity=workload_affinity,
                actual_collector_affinity=collector_affinity,
            )
        except ProcessSensorCalibrationValidationError:
            raise

        result = validator(
            run_id=context.plan.run_id,
            cell=context.cell,
            provenance=provenance,
            process_stream_path=context.process_stream_path,
            workload_record_path=context.workload_record_path,
            execution_failures=tuple(failures),
        )
        return CalibrationExecutionOutput(
            provenance=provenance,
            validation_result=result,
            collector_versions=(configuration.collector_version,),
            producer_versions=(configuration.validator_version,),
        )

    return execute
