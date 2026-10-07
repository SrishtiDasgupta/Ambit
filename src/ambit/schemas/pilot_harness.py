"""Typed transition records for the pilot administrator harness."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass
from datetime import datetime, timezone


PILOT_HARNESS_TRANSITION_SCHEMA_V01 = "ambit.pilot-harness-transition/v0.1"
PILOT_HARNESS_TRANSITION_SCHEMA_V02 = "ambit.pilot-harness-transition/v0.2"
_RUN_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_BOOT_ID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
)


class PilotHarnessTransitionValidationError(ValueError):
    """Raised when a harness transition violates the frozen schema."""


class PilotHarnessPhase(str, enum.Enum):
    STARTED = "started"
    NOT_ALLOCATED = "not-allocated"
    JOB_VERIFIED = "job-verified"
    COLLECTOR_ACTIVE = "collector-active"
    JOB_RELEASED = "job-released"
    STEP_VERIFIED = "step-verified"
    WORKLOAD_RELEASED = "workload-released"
    INVOCATION_QUALIFIED = "invocation-qualified"
    WORKLOAD_FINISHED = "workload-finished"
    COLLECTOR_SEALED = "collector-sealed"
    COMPLETED = "completed"
    FAILED = "failed"
    TIMED_OUT = "timed-out"


def _positive(value: object, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise PilotHarnessTransitionValidationError(
            f"{field} must be a positive integer"
        )


def _optional_positive(value: object, field: str) -> None:
    if value is not None:
        _positive(value, field)


def _digest(value: object, field: str) -> None:
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
        raise PilotHarnessTransitionValidationError(
            f"{field} must be a lowercase SHA-256 digest"
        )


@dataclass(frozen=True)
class PilotHarnessTransition:
    run_id: str
    nonce: str
    plan_sha256: str
    sequence_number: int
    phase: PilotHarnessPhase
    created_at_utc: datetime
    node_name: str
    boot_id: str
    harness_pid: int
    process_start_ticks: int
    previous_record_sha256: str | None
    job_id: int | None = None
    step_id: str | None = None
    verified_job_uid: int | None = None
    publication_fs_uid: int | None = None
    collector_context_sha256: str | None = None
    job_verification_sha256: str | None = None
    step_verification_sha256: str | None = None
    invocation_evidence_sha256: str | None = None
    workload_completion_sha256: str | None = None
    collector_terminal_sha256: str | None = None
    run_outcome_sha256: str | None = None
    failure_evidence_sha256: str | None = None
    failure_code: str | None = None
    schema_version: str = PILOT_HARNESS_TRANSITION_SCHEMA_V01

    def __post_init__(self) -> None:
        if not isinstance(self.run_id, str) or not _RUN_ID_RE.fullmatch(self.run_id):
            raise PilotHarnessTransitionValidationError("run_id is not canonical")
        _digest(self.nonce, "nonce")
        _digest(self.plan_sha256, "plan_sha256")
        _positive(self.sequence_number, "sequence_number")
        if not isinstance(self.phase, PilotHarnessPhase):
            raise PilotHarnessTransitionValidationError("phase is invalid")
        if self.schema_version not in (
            PILOT_HARNESS_TRANSITION_SCHEMA_V01,
            PILOT_HARNESS_TRANSITION_SCHEMA_V02,
        ):
            raise PilotHarnessTransitionValidationError("schema_version is invalid")
        if (
            self.schema_version == PILOT_HARNESS_TRANSITION_SCHEMA_V01
            and (
                self.phase is PilotHarnessPhase.INVOCATION_QUALIFIED
                or self.invocation_evidence_sha256 is not None
            )
        ):
            raise PilotHarnessTransitionValidationError(
                "v0.1 cannot claim invocation qualification"
            )
        if (
            not isinstance(self.created_at_utc, datetime)
            or self.created_at_utc.tzinfo is None
            or self.created_at_utc.utcoffset() != timezone.utc.utcoffset(None)
        ):
            raise PilotHarnessTransitionValidationError("created_at_utc must be UTC")
        if not isinstance(self.node_name, str) or not self.node_name:
            raise PilotHarnessTransitionValidationError("node_name must be non-empty")
        if not isinstance(self.boot_id, str) or not _BOOT_ID_RE.fullmatch(self.boot_id):
            raise PilotHarnessTransitionValidationError("boot_id is invalid")
        _positive(self.harness_pid, "harness_pid")
        _positive(self.process_start_ticks, "process_start_ticks")
        _optional_positive(self.job_id, "job_id")
        _optional_positive(self.verified_job_uid, "verified_job_uid")
        _optional_positive(self.publication_fs_uid, "publication_fs_uid")
        if self.previous_record_sha256 is not None:
            _digest(self.previous_record_sha256, "previous_record_sha256")
        if self.collector_context_sha256 is not None:
            _digest(self.collector_context_sha256, "collector_context_sha256")
        if self.job_verification_sha256 is not None:
            _digest(self.job_verification_sha256, "job_verification_sha256")
        if self.step_verification_sha256 is not None:
            _digest(self.step_verification_sha256, "step_verification_sha256")
        if self.invocation_evidence_sha256 is not None:
            _digest(self.invocation_evidence_sha256, "invocation_evidence_sha256")
        if self.workload_completion_sha256 is not None:
            _digest(
                self.workload_completion_sha256,
                "workload_completion_sha256",
            )
        if self.collector_terminal_sha256 is not None:
            _digest(
                self.collector_terminal_sha256,
                "collector_terminal_sha256",
            )
        if self.run_outcome_sha256 is not None:
            _digest(self.run_outcome_sha256, "run_outcome_sha256")
        if self.failure_evidence_sha256 is not None:
            _digest(self.failure_evidence_sha256, "failure_evidence_sha256")
        if self.step_id is not None:
            if (
                not isinstance(self.step_id, str)
                or self.job_id is None
                or not self.step_id.startswith(f"{self.job_id}.")
            ):
                raise PilotHarnessTransitionValidationError(
                    "step_id must belong to job_id"
                )
        if self.publication_fs_uid is not None and (
            self.verified_job_uid is None
            or self.publication_fs_uid != self.verified_job_uid
        ):
            raise PilotHarnessTransitionValidationError(
                "publication_fs_uid must equal verified_job_uid"
            )
        self._validate_phase_shape()

    def _validate_phase_shape(self) -> None:
        if self.phase is PilotHarnessPhase.STARTED:
            if self.sequence_number != 1 or self.previous_record_sha256 is not None:
                raise PilotHarnessTransitionValidationError(
                    "started must be the unchained first record"
                )
        elif self.sequence_number < 2 or self.previous_record_sha256 is None:
            raise PilotHarnessTransitionValidationError(
                "non-start records require a previous-record digest"
            )

        failing = self.phase in (
            PilotHarnessPhase.FAILED,
            PilotHarnessPhase.TIMED_OUT,
        )
        if failing != (self.failure_code is not None):
            raise PilotHarnessTransitionValidationError(
                "failure_code belongs only to failed or timed-out records"
            )
        if not failing and self.failure_evidence_sha256 is not None:
            raise PilotHarnessTransitionValidationError(
                "failure_evidence_sha256 belongs only to failed or timed-out records"
            )
        if self.failure_code is not None and (
            not isinstance(self.failure_code, str) or not self.failure_code
        ):
            raise PilotHarnessTransitionValidationError("failure_code must be text")

        if self.phase in (PilotHarnessPhase.FAILED, PilotHarnessPhase.TIMED_OUT):
            return
        requires_job_evidence = self.phase is not PilotHarnessPhase.STARTED
        if requires_job_evidence != (self.job_verification_sha256 is not None):
            raise PilotHarnessTransitionValidationError(
                "phase has invalid job-verification evidence binding"
            )
        requires_job = self.phase is not PilotHarnessPhase.STARTED
        requires_verified_uid = self.phase not in (
            PilotHarnessPhase.STARTED,
            PilotHarnessPhase.NOT_ALLOCATED,
        )
        requires_step = self.phase in (
            PilotHarnessPhase.STEP_VERIFIED,
            PilotHarnessPhase.WORKLOAD_RELEASED,
            PilotHarnessPhase.INVOCATION_QUALIFIED,
            PilotHarnessPhase.WORKLOAD_FINISHED,
            PilotHarnessPhase.COLLECTOR_SEALED,
            PilotHarnessPhase.COMPLETED,
        )
        if requires_job != (self.job_id is not None):
            raise PilotHarnessTransitionValidationError("phase has invalid job identity")
        if requires_verified_uid != (self.verified_job_uid is not None):
            raise PilotHarnessTransitionValidationError("phase has invalid verified UID")
        if requires_step != (self.step_id is not None):
            raise PilotHarnessTransitionValidationError("phase has invalid step identity")

        release_phase = self.phase in (
            PilotHarnessPhase.JOB_RELEASED,
            PilotHarnessPhase.WORKLOAD_RELEASED,
        )
        if release_phase != (self.publication_fs_uid is not None):
            raise PilotHarnessTransitionValidationError(
                "release transitions require the publication filesystem UID"
            )
        context_phase = self.phase in (
            PilotHarnessPhase.COLLECTOR_ACTIVE,
            PilotHarnessPhase.JOB_RELEASED,
            PilotHarnessPhase.STEP_VERIFIED,
            PilotHarnessPhase.WORKLOAD_RELEASED,
            PilotHarnessPhase.INVOCATION_QUALIFIED,
            PilotHarnessPhase.WORKLOAD_FINISHED,
            PilotHarnessPhase.COLLECTOR_SEALED,
            PilotHarnessPhase.COMPLETED,
        )
        if context_phase != (self.collector_context_sha256 is not None):
            raise PilotHarnessTransitionValidationError(
                "phase has invalid collector context binding"
            )
        step_evidence_phase = self.phase in (
            PilotHarnessPhase.STEP_VERIFIED,
            PilotHarnessPhase.WORKLOAD_RELEASED,
            PilotHarnessPhase.INVOCATION_QUALIFIED,
            PilotHarnessPhase.WORKLOAD_FINISHED,
            PilotHarnessPhase.COLLECTOR_SEALED,
            PilotHarnessPhase.COMPLETED,
        )
        if step_evidence_phase != (self.step_verification_sha256 is not None):
            raise PilotHarnessTransitionValidationError(
                "phase has invalid step-verification evidence binding"
            )
        invocation_evidence_phase = (
            self.schema_version == PILOT_HARNESS_TRANSITION_SCHEMA_V02
            and self.phase
            in (
                PilotHarnessPhase.INVOCATION_QUALIFIED,
                PilotHarnessPhase.WORKLOAD_FINISHED,
                PilotHarnessPhase.COLLECTOR_SEALED,
                PilotHarnessPhase.COMPLETED,
            )
        )
        if invocation_evidence_phase != (
            self.invocation_evidence_sha256 is not None
        ):
            raise PilotHarnessTransitionValidationError(
                "phase has invalid invocation evidence binding"
            )
        workload_evidence_phase = self.phase in (
            PilotHarnessPhase.WORKLOAD_FINISHED,
            PilotHarnessPhase.COLLECTOR_SEALED,
            PilotHarnessPhase.COMPLETED,
        )
        if workload_evidence_phase != (
            self.workload_completion_sha256 is not None
        ):
            raise PilotHarnessTransitionValidationError(
                "phase has invalid workload-completion evidence binding"
            )
        terminal_evidence_phase = self.phase in (
            PilotHarnessPhase.COLLECTOR_SEALED,
            PilotHarnessPhase.COMPLETED,
        )
        if terminal_evidence_phase != (
            self.collector_terminal_sha256 is not None
        ):
            raise PilotHarnessTransitionValidationError(
                "phase has invalid collector-terminal evidence binding"
            )
        if (self.phase is PilotHarnessPhase.COMPLETED) != (
            self.run_outcome_sha256 is not None
        ):
            raise PilotHarnessTransitionValidationError(
                "only completed requires run-outcome evidence"
            )
