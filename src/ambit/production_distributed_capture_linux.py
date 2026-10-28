"""Trusted Linux identity boundary for one distributed capture node."""

from __future__ import annotations

import hashlib
import os
import stat
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .schemas.production_distributed_capture import (
    ProductionDistributedCapturePlan,
    ProductionNodeCaptureReady,
)
from .schemas.sensor_bundle import SensorChannel


_MAX_INPUT_BYTES = 64 * 1024 * 1024


class ProductionDistributedCaptureLinuxError(RuntimeError):
    """Raised when a node cannot prove its trusted allocation identity."""


@dataclass(frozen=True)
class ProductionDistributedNodeIdentity:
    """Scheduler and kernel identity established before collector activation."""

    node_name: str
    boot_id: str
    job_cgroup_path: Path
    job_cgroup_id: int
    activation_implementation_sha256: str


def _stable_bytes(
    path: Path,
    label: str,
    *,
    allow_zero_sized_virtual_file: bool = False,
) -> bytes:
    descriptor = -1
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
            or before.st_size > _MAX_INPUT_BYTES
            or (
                before.st_size < 1
                and not allow_zero_sized_virtual_file
            )
        ):
            raise OSError("unsafe")
        chunks = []
        length = 0
        while True:
            chunk = os.read(
                descriptor,
                min(1024 * 1024, _MAX_INPUT_BYTES - length + 1),
            )
            if not chunk:
                break
            chunks.append(chunk)
            length += len(chunk)
            if length > _MAX_INPUT_BYTES:
                raise OSError("unsafe")
        payload = b"".join(chunks)
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ProductionDistributedCaptureLinuxError(
            f"{label} is unavailable or unsafe"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda item: (
        item.st_dev,
        item.st_ino,
        item.st_mode,
        item.st_size,
        item.st_mtime_ns,
        item.st_ctime_ns,
    )
    if (
        identity(before) != identity(after)
        or not payload
        or (before.st_size != 0 and len(payload) != before.st_size)
    ):
        raise ProductionDistributedCaptureLinuxError(f"{label} changed while read")
    return payload


def observe_production_distributed_node_identity(
    *,
    plan: ProductionDistributedCapturePlan,
    node_name: str,
    scheduler_job_id: int,
    job_cgroup_path: Path,
    activation_implementation: Path,
    boot_id_path: Path = Path("/proc/sys/kernel/random/boot_id"),
    effective_uid: int | None = None,
    observed_host_name: str | None = None,
) -> ProductionDistributedNodeIdentity:
    """Verify root, host, job, cgroup, boot, and implementation before activation."""

    if not isinstance(plan, ProductionDistributedCapturePlan):
        raise ProductionDistributedCaptureLinuxError("plan is invalid")
    uid = os.geteuid() if effective_uid is None else effective_uid
    if isinstance(uid, bool) or not isinstance(uid, int) or uid != 0:
        raise ProductionDistributedCaptureLinuxError(
            "node readiness must cross a root-owned boundary"
        )
    host = os.uname().nodename if observed_host_name is None else observed_host_name
    if (
        not isinstance(node_name, str)
        or node_name not in plan.expected_nodes
        or host != node_name
    ):
        raise ProductionDistributedCaptureLinuxError(
            "node host identity disagrees with frozen allocation"
        )
    if (
        isinstance(scheduler_job_id, bool)
        or not isinstance(scheduler_job_id, int)
        or scheduler_job_id != plan.job_id
    ):
        raise ProductionDistributedCaptureLinuxError(
            "scheduler job identity disagrees with frozen allocation"
        )
    if (
        not isinstance(job_cgroup_path, Path)
        or not job_cgroup_path.is_absolute()
        or job_cgroup_path == Path("/")
        or ".." in job_cgroup_path.parts
        or job_cgroup_path.parts.count(f"job_{plan.job_id}") != 1
    ):
        raise ProductionDistributedCaptureLinuxError(
            "job cgroup does not identify the frozen allocation"
        )
    try:
        metadata = job_cgroup_path.lstat()
    except OSError as exc:
        raise ProductionDistributedCaptureLinuxError(
            "job cgroup is unavailable"
        ) from exc
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
        raise ProductionDistributedCaptureLinuxError("job cgroup is unsafe")
    if (
        not isinstance(activation_implementation, Path)
        or not activation_implementation.is_absolute()
    ):
        raise ProductionDistributedCaptureLinuxError(
            "activation implementation path is invalid"
        )
    try:
        boot_id = _stable_bytes(
            boot_id_path,
            "boot identity",
            allow_zero_sized_virtual_file=True,
        ).decode("ascii").strip()
    except UnicodeDecodeError as exc:
        raise ProductionDistributedCaptureLinuxError(
            "boot identity encoding is invalid"
        ) from exc
    return ProductionDistributedNodeIdentity(
        node_name=node_name,
        boot_id=boot_id,
        job_cgroup_path=job_cgroup_path,
        job_cgroup_id=metadata.st_ino,
        activation_implementation_sha256=hashlib.sha256(
            _stable_bytes(activation_implementation, "activation implementation")
        ).hexdigest(),
    )


def observe_production_node_capture_ready(
    *,
    plan: ProductionDistributedCapturePlan,
    node_name: str,
    scheduler_job_id: int,
    job_cgroup_path: Path,
    activation_implementation: Path,
    channel_preconditions: tuple[tuple[SensorChannel, Path], ...],
    ready_at_utc: datetime,
    boot_id_path: Path = Path("/proc/sys/kernel/random/boot_id"),
    effective_uid: int | None = None,
    observed_host_name: str | None = None,
) -> ProductionNodeCaptureReady:
    """Bind completed channel activation to scheduler and kernel node facts."""

    identity = observe_production_distributed_node_identity(
        plan=plan,
        node_name=node_name,
        scheduler_job_id=scheduler_job_id,
        job_cgroup_path=job_cgroup_path,
        activation_implementation=activation_implementation,
        boot_id_path=boot_id_path,
        effective_uid=effective_uid,
        observed_host_name=observed_host_name,
    )
    if (
        not isinstance(channel_preconditions, tuple)
        or tuple(
            item[0]
            for item in channel_preconditions
            if isinstance(item, tuple) and len(item) == 2
        )
        != tuple(SensorChannel)
    ):
        raise ProductionDistributedCaptureLinuxError(
            "channel preconditions are incomplete or reordered"
        )
    precondition_digests: list[tuple[SensorChannel, str]] = []
    for item in channel_preconditions:
        if (
            not isinstance(item, tuple)
            or len(item) != 2
            or not isinstance(item[0], SensorChannel)
            or not isinstance(item[1], Path)
            or not item[1].is_absolute()
        ):
            raise ProductionDistributedCaptureLinuxError(
                "channel preconditions are invalid"
            )
        precondition_digests.append(
            (item[0], hashlib.sha256(_stable_bytes(item[1], item[0].value)).hexdigest())
        )
    if (
        not isinstance(ready_at_utc, datetime)
        or ready_at_utc.tzinfo is None
        or ready_at_utc.utcoffset() != timezone.utc.utcoffset(ready_at_utc)
    ):
        raise ProductionDistributedCaptureLinuxError("ready time must use UTC")
    return ProductionNodeCaptureReady(
        run_id=plan.run_id,
        nonce=plan.nonce,
        cluster_name=plan.cluster_name,
        job_id=plan.job_id,
        node_name=identity.node_name,
        boot_id=identity.boot_id,
        job_cgroup_path=identity.job_cgroup_path.as_posix(),
        job_cgroup_id=identity.job_cgroup_id,
        activation_implementation_sha256=(
            identity.activation_implementation_sha256
        ),
        channel_precondition_sha256=tuple(precondition_digests),
        ready_at_utc=ready_at_utc,
    )
