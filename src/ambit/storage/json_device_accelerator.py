"""Canonical JSON storage for accelerator applicability snapshots."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from ..schemas.device_accelerator import (
    DEVICE_ACCELERATOR_SNAPSHOT_SCHEMA_V02,
    DeviceAcceleratorApplicability,
    DeviceAcceleratorSnapshot,
    DeviceAcceleratorValidationError,
    VisibleAcceleratorDevice,
    VisibleAcceleratorInterface,
)


class DeviceAcceleratorDecodeError(ValueError):
    """Raised when accelerator evidence is invalid or noncanonical."""


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def _time(value: datetime) -> str:
    return value.isoformat(timespec="microseconds").replace("+00:00", "Z")


def encode_device_accelerator_snapshot(value: DeviceAcceleratorSnapshot) -> bytes:
    if not isinstance(value, DeviceAcceleratorSnapshot):
        raise TypeError("value must be DeviceAcceleratorSnapshot")
    return _canonical(
        {
            "schema_version": value.schema_version,
            "run_id": value.run_id,
            "cluster_name": value.cluster_name,
            "node_name": value.node_name,
            "job_id": value.job_id,
            "target_cgroup_id": value.target_cgroup_id,
            "target_cgroup_path": value.target_cgroup_path,
            "boot_id": value.boot_id,
            "captured_at_utc": _time(value.captured_at_utc),
            "captured_monotonic_ns": value.captured_monotonic_ns,
            "slurm_job_sha256": value.slurm_job_sha256,
            "slurm_release": value.slurm_release,
            "slurm_data_parser": value.slurm_data_parser,
            "scheduler_tres_alloc": value.scheduler_tres_alloc,
            "scheduler_tres_per_node": value.scheduler_tres_per_node,
            "scheduler_gres_detail": list(value.scheduler_gres_detail),
            "scheduler_gpu_allocations": list(value.scheduler_gpu_allocations),
            "visible_devices": [
                {
                    "interface": item.interface.value,
                    "major": item.major,
                    "minor": item.minor,
                }
                for item in value.visible_devices
            ],
            "applicability": value.applicability.value,
            "reason_code": value.reason_code,
        }
    )


def decode_device_accelerator_snapshot(payload: bytes) -> DeviceAcceleratorSnapshot:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    fields = {
        "schema_version",
        "run_id",
        "cluster_name",
        "node_name",
        "job_id",
        "target_cgroup_id",
        "target_cgroup_path",
        "boot_id",
        "captured_at_utc",
        "captured_monotonic_ns",
        "slurm_job_sha256",
        "slurm_release",
        "slurm_data_parser",
        "scheduler_tres_alloc",
        "scheduler_tres_per_node",
        "scheduler_gres_detail",
        "scheduler_gpu_allocations",
        "visible_devices",
        "applicability",
        "reason_code",
    }
    try:
        root = json.loads(payload)
        if not isinstance(root, dict) or set(root) != fields:
            raise ValueError("fields")
        if root["schema_version"] != DEVICE_ACCELERATOR_SNAPSHOT_SCHEMA_V02:
            raise ValueError("schema")
        captured = root["captured_at_utc"]
        if not isinstance(captured, str) or not captured.endswith("Z"):
            raise ValueError("time")
        captured_at = datetime.fromisoformat(captured[:-1] + "+00:00")
        if captured_at.utcoffset() != timezone.utc.utcoffset(captured_at):
            raise ValueError("time")
        raw_devices = root["visible_devices"]
        if not isinstance(raw_devices, list):
            raise ValueError("devices")
        devices = []
        for raw in raw_devices:
            if (
                not isinstance(raw, dict)
                or set(raw) != {"interface", "major", "minor"}
            ):
                raise ValueError("device")
            devices.append(
                VisibleAcceleratorDevice(
                    interface=VisibleAcceleratorInterface(raw["interface"]),
                    major=raw["major"],
                    minor=raw["minor"],
                )
            )
        if not isinstance(root["scheduler_gres_detail"], list) or not isinstance(
            root["scheduler_gpu_allocations"], list
        ):
            raise ValueError("scheduler allocation")
        result = DeviceAcceleratorSnapshot(
            run_id=root["run_id"],
            cluster_name=root["cluster_name"],
            node_name=root["node_name"],
            job_id=root["job_id"],
            target_cgroup_id=root["target_cgroup_id"],
            target_cgroup_path=root["target_cgroup_path"],
            boot_id=root["boot_id"],
            captured_at_utc=captured_at,
            captured_monotonic_ns=root["captured_monotonic_ns"],
            slurm_job_sha256=root["slurm_job_sha256"],
            slurm_release=root["slurm_release"],
            slurm_data_parser=root["slurm_data_parser"],
            scheduler_tres_alloc=root["scheduler_tres_alloc"],
            scheduler_tres_per_node=root["scheduler_tres_per_node"],
            scheduler_gres_detail=tuple(root["scheduler_gres_detail"]),
            scheduler_gpu_allocations=tuple(root["scheduler_gpu_allocations"]),
            visible_devices=tuple(devices),
            applicability=DeviceAcceleratorApplicability(root["applicability"]),
            reason_code=root["reason_code"],
        )
    except (
        KeyError,
        TypeError,
        ValueError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        DeviceAcceleratorValidationError,
    ) as exc:
        raise DeviceAcceleratorDecodeError(
            "device accelerator snapshot is invalid"
        ) from exc
    if encode_device_accelerator_snapshot(result) != payload:
        raise DeviceAcceleratorDecodeError(
            "device accelerator snapshot is noncanonical"
        )
    return result
