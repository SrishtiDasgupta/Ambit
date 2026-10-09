"""Build and publish the pilot job release using only the verified user's UID."""

from __future__ import annotations

import os
import re
import stat
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Callable, Protocol

from .pilot_harness_deployment_plan import PilotHarnessDeploymentPlan
from .schemas.pilot_barrier import (
    PILOT_BARRIER_SCHEMA_V02,
    BarrierCollectorBinding,
    BarrierRecordType,
    BarrierSensorBinding,
    BarrierWriterIdentity,
    BarrierWriterRole,
    PilotBarrierRecord,
)
from .schemas.pilot_harness import PilotHarnessPhase, PilotHarnessTransition
from .storage.pilot_barrier_store import publish_pilot_barrier_record


_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class PilotHarnessJobReleaseError(RuntimeError):
    """Raised when a verified collector cannot safely release the pilot job."""


def build_pilot_harness_job_release(
    plan: PilotHarnessDeploymentPlan,
    ready: PilotBarrierRecord,
    active: PilotHarnessTransition,
    *,
    sensor_instance_id: str,
    durable_context_sha256: str,
    created_at_utc: datetime,
) -> PilotBarrierRecord:
    if not isinstance(plan, PilotHarnessDeploymentPlan):
        raise TypeError("plan must be a PilotHarnessDeploymentPlan")
    if (
        not isinstance(ready, PilotBarrierRecord)
        or ready.record_type is not BarrierRecordType.JOB_READY
        or ready.run_id != plan.run_id
        or ready.nonce != plan.nonce
    ):
        raise PilotHarnessJobReleaseError("job-ready record is not bound to plan")
    if (
        not isinstance(active, PilotHarnessTransition)
        or active.phase is not PilotHarnessPhase.COLLECTOR_ACTIVE
        or active.run_id != plan.run_id
        or active.nonce != plan.nonce
        or active.job_id != ready.subject.job_id
        or active.node_name != ready.subject.node_name
        or active.verified_job_uid != plan.expected_submitter_uid
        or active.collector_context_sha256 != durable_context_sha256
    ):
        raise PilotHarnessJobReleaseError(
            "collector-active transition is not bound to the verified job"
        )
    if (
        not isinstance(sensor_instance_id, str)
        or not sensor_instance_id
        or not isinstance(durable_context_sha256, str)
        or not _SHA256_RE.fullmatch(durable_context_sha256)
    ):
        raise PilotHarnessJobReleaseError("collector binding is invalid")
    return PilotBarrierRecord(
        run_id=plan.run_id,
        nonce=plan.nonce,
        record_type=BarrierRecordType.JOB_RELEASE,
        created_at_utc=created_at_utc,
        writer=BarrierWriterIdentity(
            role=BarrierWriterRole.ADMIN_HARNESS,
            host_name=active.node_name,
            boot_id=active.boot_id,
            pid=active.harness_pid,
            process_start_ticks=active.process_start_ticks,
        ),
        subject=ready.subject,
        collector_binding=BarrierCollectorBinding(
            sensor_instance_id=sensor_instance_id,
            durable_context_sha256=durable_context_sha256,
        ),
    )


def build_pilot_harness_dual_sensor_job_release(
    plan: PilotHarnessDeploymentPlan,
    ready: PilotBarrierRecord,
    active: PilotHarnessTransition,
    *,
    process_sensor_instance_id: str,
    process_context_sha256: str,
    filesystem_sensor_instance_id: str,
    filesystem_context_sha256: str,
    created_at_utc: datetime,
) -> PilotBarrierRecord:
    """Build the v0.2 release only after both required contexts are durable."""

    process_release = build_pilot_harness_job_release(
        plan,
        ready,
        active,
        sensor_instance_id=process_sensor_instance_id,
        durable_context_sha256=process_context_sha256,
        created_at_utc=created_at_utc,
    )
    filesystem = BarrierSensorBinding(
        channel="filesystem",
        sensor_instance_id=filesystem_sensor_instance_id,
        durable_context_sha256=filesystem_context_sha256,
    )
    process = BarrierSensorBinding(
        channel="process-lifecycle",
        sensor_instance_id=process_sensor_instance_id,
        durable_context_sha256=process_context_sha256,
    )
    return replace(
        process_release,
        schema_version=PILOT_BARRIER_SCHEMA_V02,
        sensor_bindings=(filesystem, process),
    )


class PilotReleaseUidSystem(Protocol):
    def geteuid(self) -> int: ...
    def seteuid(self, value: int) -> None: ...
    def lstat(self, path: Path): ...


class DefaultPilotReleaseUidSystem:
    def geteuid(self) -> int:
        return os.geteuid()

    def seteuid(self, value: int) -> None:
        os.seteuid(value)

    def lstat(self, path: Path):
        return path.lstat()


Publisher = Callable[[Path, PilotBarrierRecord], Path]


def publish_pilot_harness_job_release_as_uid(
    coordination_root: Path,
    record: PilotBarrierRecord,
    verified_uid: int,
    *,
    system: PilotReleaseUidSystem | None = None,
    publisher: Publisher = publish_pilot_barrier_record,
) -> Path:
    """Publish mode-0600 release bytes as the independently verified job UID."""

    if (
        not isinstance(record, PilotBarrierRecord)
        or record.record_type is not BarrierRecordType.JOB_RELEASE
    ):
        raise PilotHarnessJobReleaseError("record must be a job release")
    if (
        isinstance(verified_uid, bool)
        or not isinstance(verified_uid, int)
        or verified_uid <= 0
        or verified_uid > 4_294_967_294
    ):
        raise PilotHarnessJobReleaseError("verified_uid is invalid")
    uid_system = system or DefaultPilotReleaseUidSystem()
    if uid_system.geteuid() != 0:
        raise PilotHarnessJobReleaseError("job release publisher must begin as root")
    published: Path | None = None
    failure: BaseException | None = None
    try:
        uid_system.seteuid(verified_uid)
        published = publisher(Path(coordination_root), record)
    except BaseException as exc:
        failure = exc
    finally:
        try:
            uid_system.seteuid(0)
        except BaseException as exc:
            raise PilotHarnessJobReleaseError(
                "failed to restore root after release publication"
            ) from exc
    if failure is not None:
        raise PilotHarnessJobReleaseError("job release publication failed") from failure
    assert published is not None
    try:
        metadata = uid_system.lstat(published)
    except OSError as exc:
        raise PilotHarnessJobReleaseError(
            "published job release cannot be inspected"
        ) from exc
    if (
        stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISREG(metadata.st_mode)
        or stat.S_IMODE(metadata.st_mode) != 0o600
        or metadata.st_uid != verified_uid
    ):
        raise PilotHarnessJobReleaseError(
            "published job release has unsafe ownership or mode"
        )
    return published
