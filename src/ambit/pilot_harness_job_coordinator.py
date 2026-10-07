"""Pilot harness coordination through sealed job verification only."""

from __future__ import annotations

import hashlib
import os
import stat
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol

from .pilot_barrier_wait import (
    PilotBarrierTimeoutError,
    wait_for_pilot_barrier_record,
)
from .pilot_harness_deployment_plan import (
    PilotHarnessArtifactRole,
    PilotHarnessDeploymentPlan,
    pilot_harness_deployment_plan_sha256,
)
from .pilot_harness_job_verification import PilotHarnessJobDisposition
from .pilot_harness_job_verification_linux import (
    DefaultPilotHarnessJobLinuxSystem,
    PilotHarnessJobLinuxObservationError,
    PilotHarnessLinuxJobVerificationCapture,
    PilotHarnessJobObservationFailureAttempt,
    _start_ticks,
    collect_pilot_harness_linux_job_verification,
)
from .schemas.pilot_barrier import BarrierRecordType, PilotBarrierRecord
from .schemas.pilot_harness import (
    PILOT_HARNESS_TRANSITION_SCHEMA_V01,
    PilotHarnessPhase,
    PilotHarnessTransition,
)
from .storage.json_pilot_harness import encode_pilot_harness_transition
from .storage.pilot_harness_job_verification_evidence_store import (
    PilotHarnessJobVerificationEvidenceStoreError,
    materialize_pilot_harness_job_verification_evidence,
    verify_pilot_harness_job_verification_evidence,
)
from .storage.pilot_harness_job_failure_evidence_store import (
    PilotHarnessJobFailureEvidenceStoreError,
    materialize_pilot_harness_job_failure_evidence,
    verify_pilot_harness_job_failure_evidence,
)
from .storage.pilot_harness_journal_store import (
    PilotHarnessJournalStoreError,
    append_pilot_harness_transition,
)
from .storage.pilot_harness_preflight_evidence_store import (
    PilotHarnessPreflightEvidenceStoreError,
    verify_pilot_harness_preflight_evidence,
)
from .pilot_harness_preflight import PilotHarnessPreflightDisposition


class PilotHarnessJobCoordinatorError(RuntimeError):
    """Raised when the coordinator cannot safely establish its journal."""


@dataclass(frozen=True)
class PilotHarnessRuntimeIdentity:
    node_name: str
    boot_id: str
    pid: int
    process_start_ticks: int

    def __post_init__(self) -> None:
        if not isinstance(self.node_name, str) or not self.node_name:
            raise PilotHarnessJobCoordinatorError("node_name must be non-empty")
        if not isinstance(self.boot_id, str) or not self.boot_id:
            raise PilotHarnessJobCoordinatorError("boot_id must be non-empty")
        for value, field in (
            (self.pid, "pid"),
            (self.process_start_ticks, "process_start_ticks"),
        ):
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise PilotHarnessJobCoordinatorError(
                    f"{field} must be a positive integer"
                )


class PilotHarnessJobCoordinatorOperations(Protocol):
    def verify_preflight(self, plan: PilotHarnessDeploymentPlan) -> None: ...

    def identity(self) -> PilotHarnessRuntimeIdentity: ...

    def clock(self) -> datetime: ...

    def wait_ready(self, plan: PilotHarnessDeploymentPlan) -> PilotBarrierRecord: ...

    def collect(
        self,
        plan: PilotHarnessDeploymentPlan,
        ready: PilotBarrierRecord,
    ) -> PilotHarnessLinuxJobVerificationCapture: ...

    def seal(
        self,
        plan: PilotHarnessDeploymentPlan,
        ready: PilotBarrierRecord,
        capture: PilotHarnessLinuxJobVerificationCapture,
    ) -> str: ...

    def seal_failure(
        self,
        plan: PilotHarnessDeploymentPlan,
        ready: PilotBarrierRecord,
        attempt: PilotHarnessJobObservationFailureAttempt,
    ) -> str: ...


class DefaultPilotHarnessJobCoordinatorOperations:
    def __init__(self) -> None:
        self._linux = DefaultPilotHarnessJobLinuxSystem()

    def verify_preflight(self, plan: PilotHarnessDeploymentPlan) -> None:
        verified = verify_pilot_harness_preflight_evidence(
            plan.evidence_root,
            pilot_harness_deployment_plan_sha256(plan),
        )
        if (
            verified.plan != plan
            or verified.result.disposition is not PilotHarnessPreflightDisposition.PASS
        ):
            raise PilotHarnessJobCoordinatorError(
                "sealed preflight did not qualify this deployment"
            )

    def identity(self) -> PilotHarnessRuntimeIdentity:
        pid = os.getpid()
        return PilotHarnessRuntimeIdentity(
            node_name=self._linux.hostname(),
            boot_id=self._linux.read_boot_id(),
            pid=pid,
            process_start_ticks=_start_ticks(self._linux.read_process_stat(pid)),
        )

    def clock(self) -> datetime:
        return datetime.now(timezone.utc)

    def wait_ready(self, plan: PilotHarnessDeploymentPlan) -> PilotBarrierRecord:
        return wait_for_pilot_barrier_record(
            plan.coordination_root,
            expected_type=BarrierRecordType.JOB_READY,
            expected_run_id=plan.run_id,
            expected_nonce=plan.nonce,
            timeout_seconds=plan.job_ready_timeout_seconds,
            poll_interval_seconds=plan.poll_interval_milliseconds / 1000.0,
        )

    def collect(
        self,
        plan: PilotHarnessDeploymentPlan,
        ready: PilotBarrierRecord,
    ) -> PilotHarnessLinuxJobVerificationCapture:
        scontrol = next(
            binding.path
            for binding in plan.artifacts
            if binding.role is PilotHarnessArtifactRole.SCONTROL
        )
        return collect_pilot_harness_linux_job_verification(
            ready=ready,
            expected_cluster_name=plan.cluster_name,
            expected_submitter_uid=plan.expected_submitter_uid,
            eligible_nodes=plan.eligible_nodes,
            scontrol_path=scontrol,
            command_timeout_seconds=10,
            system=self._linux,
        )

    def seal(
        self,
        plan: PilotHarnessDeploymentPlan,
        ready: PilotBarrierRecord,
        capture: PilotHarnessLinuxJobVerificationCapture,
    ) -> str:
        files = materialize_pilot_harness_job_verification_evidence(
            plan, ready, capture
        )
        verified = verify_pilot_harness_job_verification_evidence(plan, ready)
        if verified.capture != capture or files.manifest != (
            plan.evidence_root / "job-verification" / "job-verification-manifest.json"
        ):
            raise PilotHarnessJobCoordinatorError(
                "sealed job verification did not reload exactly"
            )
        return verified.manifest_sha256

    def seal_failure(
        self,
        plan: PilotHarnessDeploymentPlan,
        ready: PilotBarrierRecord,
        attempt: PilotHarnessJobObservationFailureAttempt,
    ) -> str:
        materialize_pilot_harness_job_failure_evidence(plan, ready, attempt)
        verified = verify_pilot_harness_job_failure_evidence(plan, ready)
        if verified.attempt != attempt:
            raise PilotHarnessJobCoordinatorError(
                "sealed failure attempt did not reload exactly"
            )
        return verified.manifest_sha256


def _sync_directory(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _journal_directory(plan: PilotHarnessDeploymentPlan) -> Path:
    root = plan.evidence_root
    try:
        metadata = root.lstat()
    except FileNotFoundError as exc:
        raise PilotHarnessJobCoordinatorError("evidence root is missing") from exc
    if (
        stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISDIR(metadata.st_mode)
        or metadata.st_uid != os.geteuid()
        or stat.S_IMODE(metadata.st_mode) != 0o700
    ):
        raise PilotHarnessJobCoordinatorError("evidence root is unsafe")
    journal = root / "journal"
    try:
        journal.lstat()
    except FileNotFoundError:
        pass
    else:
        raise PilotHarnessJobCoordinatorError("journal already exists")
    try:
        journal.mkdir(mode=0o700)
        os.chmod(journal, 0o700)
        _sync_directory(root)
    except OSError as exc:
        raise PilotHarnessJobCoordinatorError("cannot create journal") from exc
    return journal


def _next_transition(
    *,
    plan: PilotHarnessDeploymentPlan,
    identity: PilotHarnessRuntimeIdentity,
    previous: PilotHarnessTransition | None,
    phase: PilotHarnessPhase,
    created_at: datetime,
    job_id: int | None = None,
    verified_job_uid: int | None = None,
    job_verification_sha256: str | None = None,
    failure_code: str | None = None,
    failure_evidence_sha256: str | None = None,
    schema_version: str = PILOT_HARNESS_TRANSITION_SCHEMA_V01,
) -> PilotHarnessTransition:
    return PilotHarnessTransition(
        run_id=plan.run_id,
        nonce=plan.nonce,
        plan_sha256=pilot_harness_deployment_plan_sha256(plan),
        sequence_number=1 if previous is None else previous.sequence_number + 1,
        phase=phase,
        created_at_utc=created_at,
        node_name=identity.node_name,
        boot_id=identity.boot_id,
        harness_pid=identity.pid,
        process_start_ticks=identity.process_start_ticks,
        previous_record_sha256=(
            None
            if previous is None
            else hashlib.sha256(
                encode_pilot_harness_transition(previous)
            ).hexdigest()
        ),
        job_id=job_id,
        verified_job_uid=verified_job_uid,
        job_verification_sha256=job_verification_sha256,
        failure_code=failure_code,
        failure_evidence_sha256=failure_evidence_sha256,
        schema_version=(
            previous.schema_version if previous is not None else schema_version
        ),
    )


def run_pilot_harness_job_verification(
    plan: PilotHarnessDeploymentPlan,
    *,
    operations: PilotHarnessJobCoordinatorOperations | None = None,
    transition_schema_version: str = PILOT_HARNESS_TRANSITION_SCHEMA_V01,
) -> PilotHarnessPhase:
    """Run only through sealed job verification; never start the collector."""

    if not isinstance(plan, PilotHarnessDeploymentPlan):
        raise TypeError("plan must be a PilotHarnessDeploymentPlan")
    system = operations or DefaultPilotHarnessJobCoordinatorOperations()
    try:
        system.verify_preflight(plan)
    except PilotHarnessJobCoordinatorError:
        raise
    except PilotHarnessPreflightEvidenceStoreError as exc:
        raise PilotHarnessJobCoordinatorError(
            "sealed preflight verification failed"
        ) from exc
    identity = system.identity()
    if identity.node_name not in plan.eligible_nodes:
        raise PilotHarnessJobCoordinatorError("runtime node is not eligible")
    journal = _journal_directory(plan)
    started = _next_transition(
        plan=plan,
        identity=identity,
        previous=None,
        phase=PilotHarnessPhase.STARTED,
        created_at=system.clock(),
        schema_version=transition_schema_version,
    )
    try:
        append_pilot_harness_transition(journal, started)
    except PilotHarnessJournalStoreError as exc:
        raise PilotHarnessJobCoordinatorError(
            "cannot publish started transition"
        ) from exc

    try:
        ready = system.wait_ready(plan)
    except PilotBarrierTimeoutError:
        timed_out = _next_transition(
            plan=plan,
            identity=identity,
            previous=started,
            phase=PilotHarnessPhase.TIMED_OUT,
            created_at=system.clock(),
            failure_code="job-ready-timeout",
        )
        append_pilot_harness_transition(journal, timed_out)
        return timed_out.phase

    try:
        capture = system.collect(plan, ready)
    except PilotHarnessJobLinuxObservationError as exc:
        failure_evidence_sha256 = None
        if exc.attempt is not None:
            try:
                failure_evidence_sha256 = system.seal_failure(
                    plan, ready, exc.attempt
                )
            except PilotHarnessJobFailureEvidenceStoreError:
                failure_evidence_sha256 = None
        failed = _next_transition(
            plan=plan,
            identity=identity,
            previous=started,
            phase=PilotHarnessPhase.FAILED,
            created_at=system.clock(),
            job_id=ready.subject.job_id,
            failure_code="job-observation-failed",
            failure_evidence_sha256=failure_evidence_sha256,
        )
        append_pilot_harness_transition(journal, failed)
        return failed.phase

    try:
        evidence_sha256 = system.seal(plan, ready, capture)
    except PilotHarnessJobVerificationEvidenceStoreError:
        failed = _next_transition(
            plan=plan,
            identity=identity,
            previous=started,
            phase=PilotHarnessPhase.FAILED,
            created_at=system.clock(),
            job_id=ready.subject.job_id,
            failure_code="job-evidence-failed",
        )
        append_pilot_harness_transition(journal, failed)
        return failed.phase

    if capture.result.disposition is PilotHarnessJobDisposition.REJECTED:
        failed = _next_transition(
            plan=plan,
            identity=identity,
            previous=started,
            phase=PilotHarnessPhase.FAILED,
            created_at=system.clock(),
            job_id=ready.subject.job_id,
            job_verification_sha256=evidence_sha256,
            failure_code="job-verification-rejected",
        )
        append_pilot_harness_transition(journal, failed)
        return failed.phase
    if capture.result.disposition is PilotHarnessJobDisposition.NOT_ALLOCATED:
        final = _next_transition(
            plan=plan,
            identity=identity,
            previous=started,
            phase=PilotHarnessPhase.NOT_ALLOCATED,
            created_at=system.clock(),
            job_id=ready.subject.job_id,
            job_verification_sha256=evidence_sha256,
        )
    else:
        final = _next_transition(
            plan=plan,
            identity=identity,
            previous=started,
            phase=PilotHarnessPhase.JOB_VERIFIED,
            created_at=system.clock(),
            job_id=ready.subject.job_id,
            verified_job_uid=capture.result.verified_job_uid,
            job_verification_sha256=evidence_sha256,
        )
    append_pilot_harness_transition(journal, final)
    return final.phase
