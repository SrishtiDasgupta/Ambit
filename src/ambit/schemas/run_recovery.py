"""Read-only recovery classification for immutable AMBIT run directories."""

from __future__ import annotations

import enum
from dataclasses import dataclass
from pathlib import PurePosixPath


RUN_RECOVERY_INSPECTION_SCHEMA_V01 = "ambit.run-recovery-inspection/v0.1"


class RunRecoveryValidationError(ValueError):
    """Raised when a recovery inspection is internally inconsistent."""


class RecoveryPhase(str, enum.Enum):
    EMPTY = "empty"
    PREPARING = "preparing"
    PREPARED = "prepared"
    EVIDENCE_SEALED = "evidence-sealed"
    OUTCOME_SEALED = "outcome-sealed"
    VERIFIED = "verified"
    REJECTED = "rejected"
    INTERRUPTED = "interrupted"
    INCONSISTENT = "inconsistent"


class RecoveryAction(str, enum.Enum):
    PREPARE = "prepare"
    COMPLETE_PREPARATION = "complete-preparation"
    COLLECT = "collect"
    FINALIZE_OUTCOME = "finalize-outcome"
    VERIFY = "verify"
    # Retained for decoding historical v0.1 records only. New inspections must
    # never direct a caller to mutate an interrupted evidence tree in place.
    PRESERVE_AND_RESUME = "preserve-and-resume"
    PRESERVE_AND_REDISPATCH = "preserve-and-redispatch"
    INVESTIGATE = "investigate"
    NONE = "none"


@dataclass(frozen=True)
class RunRecoveryInspection:
    run_id: str | None
    phase: RecoveryPhase
    next_action: RecoveryAction
    present_milestones: tuple[str, ...]
    partial_paths: tuple[str, ...]
    issue_codes: tuple[str, ...]
    schema_version: str = RUN_RECOVERY_INSPECTION_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.run_id is not None and (
            not isinstance(self.run_id, str) or not self.run_id.strip()
        ):
            raise RunRecoveryValidationError("run_id must be non-empty or null")
        if not isinstance(self.phase, RecoveryPhase):
            raise RunRecoveryValidationError("phase is invalid")
        if not isinstance(self.next_action, RecoveryAction):
            raise RunRecoveryValidationError("next_action is invalid")
        for field in ("present_milestones", "partial_paths", "issue_codes"):
            values = getattr(self, field)
            if (
                not isinstance(values, tuple)
                or any(not isinstance(item, str) or not item.strip() for item in values)
                or len(values) != len(set(values))
            ):
                raise RunRecoveryValidationError(f"{field} is invalid")
        for path in self.partial_paths:
            parsed = PurePosixPath(path)
            if parsed.is_absolute() or ".." in parsed.parts or parsed.as_posix() != path:
                raise RunRecoveryValidationError("partial_paths must be relative")
        if self.phase is RecoveryPhase.INCONSISTENT and not self.issue_codes:
            raise RunRecoveryValidationError(
                "inconsistent phase requires issue codes"
            )
        if self.phase is RecoveryPhase.INTERRUPTED and not self.partial_paths:
            raise RunRecoveryValidationError(
                "interrupted phase requires retained partial paths"
            )
        if self.schema_version != RUN_RECOVERY_INSPECTION_SCHEMA_V01:
            raise RunRecoveryValidationError("unsupported recovery schema")
        object.__setattr__(
            self, "present_milestones", tuple(sorted(self.present_milestones))
        )
        object.__setattr__(self, "partial_paths", tuple(sorted(self.partial_paths)))
        object.__setattr__(self, "issue_codes", tuple(sorted(self.issue_codes)))
