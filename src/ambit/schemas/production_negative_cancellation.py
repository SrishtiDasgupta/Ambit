"""Canonical N05 pre-release cancellation evidence contract."""

from __future__ import annotations

import re
from dataclasses import dataclass


PRODUCTION_NEGATIVE_CANCELLATION_EVIDENCE_SCHEMA_V01 = (
    "ambit.production-negative-cancellation-evidence/v0.1"
)
PRODUCTION_NEGATIVE_CANCELLATION_OWNER_ORDER_V01 = (
    "network",
    "filesystem",
    "process",
    "apptainer",
)
_CANCELLATION_REASON = "seven-channel-pre-release-cancelled"
_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_IDENTIFIER = re.compile(r"^[A-Za-z0-9._:-]+$")


class ProductionNegativeCancellationValidationError(ValueError):
    """Raised when N05 evidence does not prove the frozen cancellation cell."""


def _digest(value: object, field: str) -> None:
    if not isinstance(value, str) or _DIGEST.fullmatch(value) is None:
        raise ProductionNegativeCancellationValidationError(
            f"{field} must be SHA-256"
        )


def _owners(value: object, field: str) -> tuple[str, ...]:
    if (
        not isinstance(value, tuple)
        or any(not isinstance(item, str) for item in value)
        or len(value) != len(set(value))
        or any(
            item not in PRODUCTION_NEGATIVE_CANCELLATION_OWNER_ORDER_V01
            for item in value
        )
    ):
        raise ProductionNegativeCancellationValidationError(
            f"{field} is invalid"
        )
    return value


@dataclass(frozen=True)
class ProductionNegativeCancellationEvidence:
    """Proof that one owned allocation was cancelled before release."""

    run_id: str
    job_id: int
    step_id: str
    workload_ready_sha256: str
    cleanup_reason: str
    owner_order: tuple[str, ...]
    stopped_owners: tuple[str, ...]
    already_inactive_owners: tuple[str, ...]
    failed_owners: tuple[str, ...]
    trusted_release_absent: bool
    barrier_release_absent: bool
    scancel_path: str
    scancel_sha256: str
    scancel_argv: tuple[str, ...]
    scancel_exit_code: int
    scancel_stdout_sha256: str
    scancel_stdout_size_bytes: int
    scancel_stderr_sha256: str
    scancel_stderr_size_bytes: int
    terminal_accounting_sha256: str
    terminal_native_states: tuple[str, ...]
    schema_version: str = PRODUCTION_NEGATIVE_CANCELLATION_EVIDENCE_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != PRODUCTION_NEGATIVE_CANCELLATION_EVIDENCE_SCHEMA_V01:
            raise ProductionNegativeCancellationValidationError(
                "unsupported cancellation evidence schema"
            )
        if (
            not isinstance(self.run_id, str)
            or _IDENTIFIER.fullmatch(self.run_id) is None
            or not isinstance(self.step_id, str)
            or _IDENTIFIER.fullmatch(self.step_id) is None
            or not isinstance(self.job_id, int)
            or isinstance(self.job_id, bool)
            or self.job_id < 1
        ):
            raise ProductionNegativeCancellationValidationError(
                "cancellation identity is invalid"
            )
        for value, field in (
            (self.workload_ready_sha256, "workload_ready_sha256"),
            (self.scancel_sha256, "scancel_sha256"),
            (self.scancel_stdout_sha256, "scancel_stdout_sha256"),
            (self.scancel_stderr_sha256, "scancel_stderr_sha256"),
            (self.terminal_accounting_sha256, "terminal_accounting_sha256"),
        ):
            _digest(value, field)
        if (
            self.cleanup_reason != _CANCELLATION_REASON
            or self.owner_order
            != PRODUCTION_NEGATIVE_CANCELLATION_OWNER_ORDER_V01
        ):
            raise ProductionNegativeCancellationValidationError(
                "cleanup declaration is invalid"
            )
        stopped = _owners(self.stopped_owners, "stopped_owners")
        inactive = _owners(
            self.already_inactive_owners, "already_inactive_owners"
        )
        failed = _owners(self.failed_owners, "failed_owners")
        if (
            failed
            or set(stopped) & set(inactive)
            or set(stopped) | set(inactive) != set(self.owner_order)
            or tuple(item for item in self.owner_order if item in stopped)
            != stopped
            or tuple(item for item in self.owner_order if item in inactive)
            != inactive
        ):
            raise ProductionNegativeCancellationValidationError(
                "owned cleanup is incomplete or failed"
            )
        if (
            self.trusted_release_absent is not True
            or self.barrier_release_absent is not True
        ):
            raise ProductionNegativeCancellationValidationError(
                "workload release absence is unproved"
            )
        if (
            not isinstance(self.scancel_path, str)
            or not self.scancel_path.startswith("/")
            or self.scancel_argv != (self.scancel_path, str(self.job_id))
            or self.scancel_exit_code != 0
        ):
            raise ProductionNegativeCancellationValidationError(
                "scancel execution is invalid"
            )
        for value, field in (
            (self.scancel_stdout_size_bytes, "scancel_stdout_size_bytes"),
            (self.scancel_stderr_size_bytes, "scancel_stderr_size_bytes"),
        ):
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                raise ProductionNegativeCancellationValidationError(
                    f"{field} must be non-negative"
                )
        if self.terminal_native_states != ("CANCELLED",):
            raise ProductionNegativeCancellationValidationError(
                "terminal accounting does not prove cancellation"
            )
