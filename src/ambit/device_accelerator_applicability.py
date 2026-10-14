"""Fail-closed accelerator allocation and live-visibility reconciliation."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime

from .schemas.device_accelerator import (
    DeviceAcceleratorApplicability,
    DeviceAcceleratorSnapshot,
    VisibleAcceleratorDevice,
)
from .schemas.run_artifacts import VersionedReference
from .schemas.sensor_bundle import (
    SensorApplicability,
    SensorChannel,
    SensorChannelOutcome,
    SensorChannelPlan,
    SensorCollectionMode,
    SensorTerminalDisposition,
)


DEVICE_ACCELERATOR_EVIDENCE_ARTIFACT_IDS_V01 = (
    "device-accelerator-applicability",
    "device-accelerator-channel-outcome",
    "device-accelerator-slurm-job-source",
)
DEVICE_ACCELERATOR_PRODUCER_V01 = VersionedReference(
    "ambit-device-accelerator-applicability-observer", "0.1"
)
DEVICE_ACCELERATOR_SCOPE_V01 = VersionedReference(
    "ambit-slurm-gres-gpu-and-live-device-namespace", "0.1"
)
_GPU_TOKEN = re.compile(r"(?:^|/)gpu(?:[:=]|$)", re.IGNORECASE)


class DeviceAcceleratorApplicabilityError(ValueError):
    """Raised when allocation or visibility evidence cannot be trusted."""


def _text(value: object, field: str) -> str:
    if not isinstance(value, str):
        raise DeviceAcceleratorApplicabilityError(f"{field} must be text")
    return value


def _gpu_allocations(
    tres_alloc: str, tres_per_node: str, gres_detail: tuple[str, ...]
) -> tuple[str, ...]:
    observed: list[str] = []
    for source, text in (
        ("tres-alloc", tres_alloc),
        ("tres-per-node", tres_per_node),
    ):
        for token in text.split(","):
            normalized = token.strip()
            if normalized and _GPU_TOKEN.search(normalized):
                observed.append(f"{source}:{normalized}")
    for detail in gres_detail:
        if _GPU_TOKEN.search(detail) or detail.lower().startswith("gpu:"):
            observed.append(f"gres-detail:{detail}")
    return tuple(sorted(set(observed)))


def derive_device_accelerator_snapshot(
    *,
    raw_slurm_job: bytes,
    run_id: str,
    expected_cluster_name: str,
    expected_node_name: str,
    expected_job_id: int,
    target_cgroup_id: int,
    target_cgroup_path: str,
    boot_id: str,
    visible_devices: tuple[VisibleAcceleratorDevice, ...],
    captured_at_utc: datetime,
    captured_monotonic_ns: int,
) -> DeviceAcceleratorSnapshot:
    """Bind trusted Slurm GRES allocation to live device namespace visibility."""

    if not isinstance(raw_slurm_job, bytes) or not raw_slurm_job:
        raise DeviceAcceleratorApplicabilityError(
            "raw Slurm job evidence must be non-empty bytes"
        )
    if (
        not isinstance(target_cgroup_path, str)
        or not target_cgroup_path.startswith("/")
        or f"job_{expected_job_id}" not in target_cgroup_path.split("/")
    ):
        raise DeviceAcceleratorApplicabilityError(
            "capture process is not bound to the expected Slurm job cgroup"
        )
    try:
        root = json.loads(raw_slurm_job)
        if not isinstance(root, dict):
            raise ValueError("root")
        jobs = root.get("jobs")
        errors = root.get("errors")
        warnings = root.get("warnings")
        meta = root.get("meta")
        if (
            not isinstance(jobs, list)
            or any(not isinstance(item, dict) for item in jobs)
            or not isinstance(errors, list)
            or errors
            or not isinstance(warnings, list)
            or not isinstance(meta, dict)
        ):
            raise ValueError("source envelope")
        slurm = meta.get("slurm")
        plugin = meta.get("plugin")
        if not isinstance(slurm, dict) or not isinstance(plugin, dict):
            raise ValueError("source metadata")
        release = _text(slurm.get("release"), "Slurm release")
        data_parser = _text(plugin.get("data_parser"), "Slurm data parser")
        if slurm.get("cluster") != expected_cluster_name:
            raise ValueError("metadata cluster")
        matches = [
            item
            for item in jobs
            if item.get("cluster") == expected_cluster_name
            and item.get("job_id") == expected_job_id
        ]
        if len(matches) != 1:
            raise ValueError("job match")
        job = matches[0]
        states = job.get("job_state")
        if not isinstance(states, list) or "RUNNING" not in states:
            raise ValueError("job state")
        if (
            job.get("batch_host") != expected_node_name
            or job.get("nodes") != expected_node_name
        ):
            raise ValueError("single-node placement")
        tres_alloc = _text(job["tres_alloc_str"], "tres_alloc_str")
        tres_per_node = _text(job["tres_per_node"], "tres_per_node")
        raw_gres = job["gres_detail"]
        if not isinstance(raw_gres, list) or any(
            not isinstance(item, str) or not item for item in raw_gres
        ):
            raise ValueError("gres_detail")
        gres_detail = tuple(sorted(set(raw_gres)))
    except (
        KeyError,
        TypeError,
        ValueError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        DeviceAcceleratorApplicabilityError,
    ) as exc:
        raise DeviceAcceleratorApplicabilityError(
            "Slurm accelerator allocation evidence is invalid"
        ) from exc
    devices = tuple(sorted(set(visible_devices)))
    allocations = _gpu_allocations(tres_alloc, tres_per_node, gres_detail)
    allocated = bool(allocations)
    visible = bool(devices)
    applicability = (
        DeviceAcceleratorApplicability.REQUIRED
        if allocated and visible
        else DeviceAcceleratorApplicability.NOT_APPLICABLE
        if not allocated and not visible
        else DeviceAcceleratorApplicability.INCONSISTENT
    )
    reason = (
        None
        if applicability is DeviceAcceleratorApplicability.REQUIRED
        else "no-allocated-or-visible-accelerator"
        if applicability is DeviceAcceleratorApplicability.NOT_APPLICABLE
        else "allocated-accelerator-not-visible"
        if allocated
        else "unallocated-accelerator-visible"
    )
    return DeviceAcceleratorSnapshot(
        run_id=run_id,
        cluster_name=expected_cluster_name,
        node_name=expected_node_name,
        job_id=expected_job_id,
        target_cgroup_id=target_cgroup_id,
        target_cgroup_path=target_cgroup_path,
        boot_id=boot_id,
        captured_at_utc=captured_at_utc,
        captured_monotonic_ns=captured_monotonic_ns,
        slurm_job_sha256=hashlib.sha256(raw_slurm_job).hexdigest(),
        slurm_release=release,
        slurm_data_parser=data_parser,
        scheduler_tres_alloc=tres_alloc,
        scheduler_tres_per_node=tres_per_node,
        scheduler_gres_detail=gres_detail,
        scheduler_gpu_allocations=allocations,
        visible_devices=devices,
        applicability=applicability,
        reason_code=reason,
    )


def device_accelerator_channel_plan(
    configuration_sha256: str,
) -> SensorChannelPlan:
    """Build the resource-conditional accelerator applicability plan."""

    return SensorChannelPlan(
        channel=SensorChannel.DEVICE_ACCELERATOR,
        producer=DEVICE_ACCELERATOR_PRODUCER_V01,
        configuration_sha256=configuration_sha256,
        scope=DEVICE_ACCELERATOR_SCOPE_V01,
        collection_mode=SensorCollectionMode.SNAPSHOT_SEQUENCE,
        applicability=SensorApplicability.RESOURCE_CONDITIONAL,
        evidence_artifact_ids=DEVICE_ACCELERATOR_EVIDENCE_ARTIFACT_IDS_V01,
    )


def build_device_accelerator_channel_outcome(
    snapshot: DeviceAcceleratorSnapshot,
) -> SensorChannelOutcome:
    """Map applicability without turning allocation or visibility into device use."""

    if not isinstance(snapshot, DeviceAcceleratorSnapshot):
        raise TypeError("snapshot must be DeviceAcceleratorSnapshot")
    if snapshot.applicability is DeviceAcceleratorApplicability.NOT_APPLICABLE:
        disposition = SensorTerminalDisposition.NOT_APPLICABLE
        observed = 0
    elif snapshot.applicability is DeviceAcceleratorApplicability.REQUIRED:
        disposition = SensorTerminalDisposition.COLLECTED
        observed = 1
    else:
        disposition = SensorTerminalDisposition.FAILED
        observed = 1
    return SensorChannelOutcome(
        channel=SensorChannel.DEVICE_ACCELERATOR,
        disposition=disposition,
        evidence_artifact_ids=DEVICE_ACCELERATOR_EVIDENCE_ARTIFACT_IDS_V01,
        observed_records=observed,
        lost_records=0,
        reason_code=snapshot.reason_code,
    )
