"""Build and publish workload release only after durable step verification."""

from __future__ import annotations

import os
import stat
from datetime import datetime
from pathlib import Path
from typing import Callable, Protocol

from .pilot_harness_deployment_plan import (
    PilotHarnessDeploymentPlan,
    pilot_harness_deployment_plan_sha256,
)
from .schemas.pilot_barrier import (
    BarrierRecordType,
    BarrierWorkloadBinding,
    BarrierWriterIdentity,
    BarrierWriterRole,
    PilotBarrierRecord,
)
from .schemas.pilot_harness import PilotHarnessPhase, PilotHarnessTransition
from .storage.pilot_barrier_store import publish_pilot_barrier_record


class PilotHarnessWorkloadReleaseError(RuntimeError):
    """Raised when a verified step cannot safely release its frozen workload."""


def build_pilot_harness_workload_release(
    plan: PilotHarnessDeploymentPlan,
    step_ready: PilotBarrierRecord,
    verified: PilotHarnessTransition,
    *,
    workload: BarrierWorkloadBinding,
    created_at_utc: datetime,
) -> PilotBarrierRecord:
    if not isinstance(plan, PilotHarnessDeploymentPlan):
        raise TypeError("plan must be a PilotHarnessDeploymentPlan")
    if (
        not isinstance(step_ready, PilotBarrierRecord)
        or step_ready.record_type is not BarrierRecordType.STEP_READY
        or step_ready.run_id != plan.run_id
        or step_ready.nonce != plan.nonce
    ):
        raise PilotHarnessWorkloadReleaseError(
            "step-ready record is not bound to the deployment plan"
        )
    if (
        not isinstance(verified, PilotHarnessTransition)
        or verified.phase is not PilotHarnessPhase.STEP_VERIFIED
        or verified.plan_sha256 != pilot_harness_deployment_plan_sha256(plan)
        or verified.run_id != plan.run_id
        or verified.nonce != plan.nonce
        or verified.job_id != step_ready.subject.job_id
        or verified.step_id != step_ready.subject.step_id
        or verified.node_name != step_ready.subject.node_name
        or verified.verified_job_uid != plan.expected_submitter_uid
        or verified.step_verification_sha256 is None
        or verified.collector_context_sha256 is None
    ):
        raise PilotHarnessWorkloadReleaseError(
            "step-verified transition is not bound to the step and collector"
        )
    if not isinstance(workload, BarrierWorkloadBinding):
        raise TypeError("workload must be a BarrierWorkloadBinding")
    return PilotBarrierRecord(
        run_id=plan.run_id,
        nonce=plan.nonce,
        record_type=BarrierRecordType.WORKLOAD_RELEASE,
        created_at_utc=created_at_utc,
        writer=BarrierWriterIdentity(
            BarrierWriterRole.ADMIN_HARNESS,
            verified.node_name,
            verified.boot_id,
            verified.harness_pid,
            verified.process_start_ticks,
        ),
        subject=step_ready.subject,
        workload_binding=workload,
    )


class PilotWorkloadReleaseUidSystem(Protocol):
    def geteuid(self) -> int: ...
    def seteuid(self, value: int) -> None: ...
    def lstat(self, path: Path): ...


class DefaultPilotWorkloadReleaseUidSystem:
    def geteuid(self) -> int:
        return os.geteuid()

    def seteuid(self, value: int) -> None:
        os.seteuid(value)

    def lstat(self, path: Path):
        return path.lstat()


Publisher = Callable[[Path, PilotBarrierRecord], Path]


def publish_pilot_harness_workload_release_as_uid(
    coordination_root: Path,
    record: PilotBarrierRecord,
    verified_uid: int,
    *,
    system: PilotWorkloadReleaseUidSystem | None = None,
    publisher: Publisher = publish_pilot_barrier_record,
) -> Path:
    if (
        not isinstance(record, PilotBarrierRecord)
        or record.record_type is not BarrierRecordType.WORKLOAD_RELEASE
    ):
        raise PilotHarnessWorkloadReleaseError(
            "record must be a workload release"
        )
    if (
        isinstance(verified_uid, bool)
        or not isinstance(verified_uid, int)
        or verified_uid <= 0
        or verified_uid > 4_294_967_294
    ):
        raise PilotHarnessWorkloadReleaseError("verified_uid is invalid")
    uid_system = system or DefaultPilotWorkloadReleaseUidSystem()
    if uid_system.geteuid() != 0:
        raise PilotHarnessWorkloadReleaseError(
            "workload release publisher must begin as root"
        )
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
            raise PilotHarnessWorkloadReleaseError(
                "failed to restore root after workload release publication"
            ) from exc
    if failure is not None:
        raise PilotHarnessWorkloadReleaseError(
            "workload release publication failed"
        ) from failure
    assert published is not None
    try:
        metadata = uid_system.lstat(published)
    except OSError as exc:
        raise PilotHarnessWorkloadReleaseError(
            "published workload release cannot be inspected"
        ) from exc
    if (
        stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISREG(metadata.st_mode)
        or stat.S_IMODE(metadata.st_mode) != 0o600
        or metadata.st_uid != verified_uid
    ):
        raise PilotHarnessWorkloadReleaseError(
            "published workload release has unsafe ownership or mode"
        )
    return published
