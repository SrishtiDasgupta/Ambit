"""Resource-conditional accelerator applicability evidence."""

from __future__ import annotations

import enum
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone


DEVICE_ACCELERATOR_SNAPSHOT_SCHEMA_V02 = (
    "ambit.device-accelerator-applicability-snapshot/v0.2"
)
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_SIMPLE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


class DeviceAcceleratorValidationError(ValueError):
    """Raised when accelerator applicability evidence is inconsistent."""


class VisibleAcceleratorInterface(str, enum.Enum):
    NVIDIA_CHARACTER = "nvidia-character"
    DRM_RENDER = "drm-render"
    AMD_KFD = "amd-kfd"


class DeviceAcceleratorApplicability(str, enum.Enum):
    NOT_APPLICABLE = "not-applicable"
    REQUIRED = "required"
    INCONSISTENT = "inconsistent"


def _text(value: object, field: str) -> None:
    if not isinstance(value, str) or _SIMPLE.fullmatch(value) is None:
        raise DeviceAcceleratorValidationError(f"{field} is invalid")


def _positive(value: object, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise DeviceAcceleratorValidationError(f"{field} must be positive")


@dataclass(frozen=True, order=True)
class VisibleAcceleratorDevice:
    """One accelerator interface visible in the measured device namespace."""

    interface: VisibleAcceleratorInterface
    major: int
    minor: int

    def __post_init__(self) -> None:
        if not isinstance(self.interface, VisibleAcceleratorInterface):
            raise DeviceAcceleratorValidationError("device interface is invalid")
        for field in ("major", "minor"):
            value = getattr(self, field)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise DeviceAcceleratorValidationError(
                    f"device {field} must be non-negative"
                )


@dataclass(frozen=True)
class DeviceAcceleratorSnapshot:
    """Scheduler-bound allocation and live device-visibility observation."""

    run_id: str
    cluster_name: str
    node_name: str
    job_id: int
    target_cgroup_id: int
    target_cgroup_path: str
    boot_id: str
    captured_at_utc: datetime
    captured_monotonic_ns: int
    slurm_job_sha256: str
    slurm_release: str
    slurm_data_parser: str
    scheduler_tres_alloc: str
    scheduler_tres_per_node: str
    scheduler_gres_detail: tuple[str, ...]
    scheduler_gpu_allocations: tuple[str, ...]
    visible_devices: tuple[VisibleAcceleratorDevice, ...]
    applicability: DeviceAcceleratorApplicability
    reason_code: str | None
    schema_version: str = DEVICE_ACCELERATOR_SNAPSHOT_SCHEMA_V02

    def __post_init__(self) -> None:
        if self.schema_version != DEVICE_ACCELERATOR_SNAPSHOT_SCHEMA_V02:
            raise DeviceAcceleratorValidationError("unsupported snapshot schema")
        for field in ("run_id", "cluster_name", "node_name"):
            _text(getattr(self, field), field)
        _positive(self.job_id, "job_id")
        _positive(self.target_cgroup_id, "target_cgroup_id")
        if (
            not isinstance(self.target_cgroup_path, str)
            or not self.target_cgroup_path.startswith("/")
            or any(
                part in {"", ".", ".."}
                for part in self.target_cgroup_path.split("/")[1:]
            )
            or f"job_{self.job_id}" not in self.target_cgroup_path.split("/")
        ):
            raise DeviceAcceleratorValidationError(
                "target_cgroup_path must identify the Slurm job"
            )
        try:
            parsed_boot = uuid.UUID(self.boot_id)
        except (TypeError, ValueError) as exc:
            raise DeviceAcceleratorValidationError("boot_id is invalid") from exc
        if str(parsed_boot) != self.boot_id:
            raise DeviceAcceleratorValidationError("boot_id is invalid")
        if (
            not isinstance(self.captured_at_utc, datetime)
            or self.captured_at_utc.tzinfo is None
            or self.captured_at_utc.utcoffset()
            != timezone.utc.utcoffset(self.captured_at_utc)
        ):
            raise DeviceAcceleratorValidationError("captured_at_utc must use UTC")
        if (
            isinstance(self.captured_monotonic_ns, bool)
            or not isinstance(self.captured_monotonic_ns, int)
            or self.captured_monotonic_ns < 0
        ):
            raise DeviceAcceleratorValidationError(
                "captured_monotonic_ns must be non-negative"
            )
        if (
            not isinstance(self.slurm_job_sha256, str)
            or _SHA256.fullmatch(self.slurm_job_sha256) is None
        ):
            raise DeviceAcceleratorValidationError("slurm_job_sha256 is invalid")
        for field in (
            "slurm_release",
            "slurm_data_parser",
            "scheduler_tres_alloc",
            "scheduler_tres_per_node",
        ):
            value = getattr(self, field)
            if not isinstance(value, str):
                raise DeviceAcceleratorValidationError(f"{field} must be text")
        for field in ("scheduler_gres_detail", "scheduler_gpu_allocations"):
            value = getattr(self, field)
            if (
                not isinstance(value, tuple)
                or any(not isinstance(item, str) or not item for item in value)
                or value != tuple(sorted(set(value)))
            ):
                raise DeviceAcceleratorValidationError(
                    f"{field} must be ordered unique text"
                )
        if (
            not isinstance(self.visible_devices, tuple)
            or any(
                not isinstance(item, VisibleAcceleratorDevice)
                for item in self.visible_devices
            )
            or self.visible_devices != tuple(sorted(set(self.visible_devices)))
        ):
            raise DeviceAcceleratorValidationError(
                "visible_devices must be ordered and unique"
            )
        if not isinstance(self.applicability, DeviceAcceleratorApplicability):
            raise DeviceAcceleratorValidationError("applicability is invalid")
        allocated = bool(self.scheduler_gpu_allocations)
        visible = bool(self.visible_devices)
        expected = (
            DeviceAcceleratorApplicability.REQUIRED
            if allocated and visible
            else DeviceAcceleratorApplicability.NOT_APPLICABLE
            if not allocated and not visible
            else DeviceAcceleratorApplicability.INCONSISTENT
        )
        expected_reason = (
            None
            if expected is DeviceAcceleratorApplicability.REQUIRED
            else "no-allocated-or-visible-accelerator"
            if expected is DeviceAcceleratorApplicability.NOT_APPLICABLE
            else "allocated-accelerator-not-visible"
            if allocated
            else "unallocated-accelerator-visible"
        )
        if self.applicability is not expected or self.reason_code != expected_reason:
            raise DeviceAcceleratorValidationError(
                "applicability disagrees with allocation and visibility evidence"
            )
