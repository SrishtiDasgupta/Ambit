"""Raw controller-side observations of scheduler operation attempts."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass
from pathlib import PurePosixPath

from ..host_clock import HostClockDomain, HostClockSource
from .operation_records import DecisionSourceType


CONTROLLER_SCHEDULER_OPERATION_SCHEMA_V01 = (
    "ambit.controller-scheduler-operation/v0.1"
)
CONTROLLER_SCHEDULER_OPERATION_SCHEMA_V02 = (
    "ambit.controller-scheduler-operation/v0.2"
)
_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_BOOT_ID = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
)
_SIMPLE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,255}$")


class ControllerSchedulerOperationError(ValueError):
    """Raised when controller scheduler evidence is incomplete or contradictory."""


class ControllerSchedulerOperationKind(str, enum.Enum):
    SUBMIT = "submit"
    QUERY = "query"
    CANCEL = "cancel"


class ControllerSchedulerOperationOutcome(str, enum.Enum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    UNKNOWN = "unknown"


def _text(value: object, field: str) -> None:
    if (
        not isinstance(value, str)
        or not value
        or value != value.strip()
        or "\x00" in value
    ):
        raise ControllerSchedulerOperationError(f"{field} must be canonical text")


def _positive(value: object, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ControllerSchedulerOperationError(f"{field} must be positive")


def _nonnegative(value: object, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ControllerSchedulerOperationError(f"{field} must be non-negative")


def _integer(value: object, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ControllerSchedulerOperationError(f"{field} must be an integer")


def _digest(value: object, field: str) -> None:
    if not isinstance(value, str) or _DIGEST.fullmatch(value) is None:
        raise ControllerSchedulerOperationError(f"{field} is invalid")


@dataclass(frozen=True)
class ControllerSchedulerOperation:
    """One command attempt observed at the controller's scheduler boundary.

    The controller, target, and returned job identities remain claims until a
    separate binding agrees with process and scheduler-origin evidence.
    """

    run_id: str
    operation_id: str
    source_sequence: int
    source_host: str
    boot_id: str
    clock_domain_id: str
    controller_pid: int
    controller_process_start_ticks: int
    controller_observed_identity: str
    gateway_pid: int
    gateway_process_start_ticks: int
    gateway_observed_identity: str
    decision_source_type: DecisionSourceType
    decision_source_identity: str
    operation: ControllerSchedulerOperationKind
    scheduler_cluster: str
    target_job_id: int | None
    command_path: str
    command_sha256: str
    argv: tuple[str, ...]
    started_monotonic_ns: int
    finished_monotonic_ns: int | None
    outcome: ControllerSchedulerOperationOutcome
    exit_code: int | None
    stdout_size_bytes: int | None
    stdout_sha256: str | None
    stderr_size_bytes: int | None
    stderr_sha256: str | None
    claimed_submitted_job_id: int | None
    schema_version: str = CONTROLLER_SCHEDULER_OPERATION_SCHEMA_V02
    clock_source: str | None = HostClockSource.BOOTTIME.value

    def __post_init__(self) -> None:
        if self.schema_version not in {CONTROLLER_SCHEDULER_OPERATION_SCHEMA_V01, CONTROLLER_SCHEDULER_OPERATION_SCHEMA_V02}:
            raise ControllerSchedulerOperationError("unsupported schema_version")
        for field in (
            "run_id",
            "operation_id",
            "source_host",
            "decision_source_identity",
            "scheduler_cluster",
        ):
            _text(getattr(self, field), field)
        if _SIMPLE.fullmatch(self.operation_id) is None:
            raise ControllerSchedulerOperationError("operation_id is invalid")
        if not isinstance(self.boot_id, str) or _BOOT_ID.fullmatch(self.boot_id) is None:
            raise ControllerSchedulerOperationError("boot_id is invalid")
        if self.schema_version == CONTROLLER_SCHEDULER_OPERATION_SCHEMA_V01:
            if self.clock_source is not None or self.clock_domain_id != f"linux-boot:{self.boot_id}":
                raise ControllerSchedulerOperationError("legacy clock provenance cannot be synthesized")
        else:
            try:
                clock = HostClockDomain.from_domain_id(self.source_host, self.clock_domain_id, self.clock_source)
                if clock.source is not HostClockSource.BOOTTIME or clock.boot_id != self.boot_id:
                    raise ValueError("primitive or boot")
            except ValueError as exc:
                raise ControllerSchedulerOperationError("scheduler clock provenance disagrees") from exc
        _positive(self.source_sequence, "source_sequence")
        _positive(self.controller_pid, "controller_pid")
        _positive(
            self.controller_process_start_ticks,
            "controller_process_start_ticks",
        )
        expected_controller = (
            f"linux-process:{self.boot_id}:{self.controller_pid}:"
            f"{self.controller_process_start_ticks}"
        )
        if self.controller_observed_identity != expected_controller:
            raise ControllerSchedulerOperationError(
                "controller_observed_identity disagrees"
            )
        _positive(self.gateway_pid, "gateway_pid")
        _positive(
            self.gateway_process_start_ticks,
            "gateway_process_start_ticks",
        )
        expected_gateway = (
            f"linux-process:{self.boot_id}:{self.gateway_pid}:"
            f"{self.gateway_process_start_ticks}"
        )
        if self.gateway_observed_identity != expected_gateway:
            raise ControllerSchedulerOperationError(
                "gateway_observed_identity disagrees"
            )
        if not isinstance(self.decision_source_type, DecisionSourceType):
            raise ControllerSchedulerOperationError(
                "decision_source_type is invalid"
            )
        if not isinstance(self.operation, ControllerSchedulerOperationKind):
            raise ControllerSchedulerOperationError("operation is invalid")
        if not isinstance(self.outcome, ControllerSchedulerOperationOutcome):
            raise ControllerSchedulerOperationError("outcome is invalid")
        command = PurePosixPath(self.command_path)
        if (
            not command.is_absolute()
            or command.as_posix() != self.command_path
            or ".." in command.parts
        ):
            raise ControllerSchedulerOperationError("command_path is invalid")
        _digest(self.command_sha256, "command_sha256")
        if (
            not isinstance(self.argv, tuple)
            or not self.argv
            or self.argv[0] != self.command_path
        ):
            raise ControllerSchedulerOperationError(
                "argv must begin with command_path"
            )
        for index, argument in enumerate(self.argv):
            _text(argument, f"argv[{index}]")
        _nonnegative(self.started_monotonic_ns, "started_monotonic_ns")

        if self.operation is ControllerSchedulerOperationKind.SUBMIT:
            if self.target_job_id is not None:
                raise ControllerSchedulerOperationError(
                    "submit operation forbids target_job_id"
                )
        else:
            _positive(self.target_job_id, "target_job_id")
            if self.claimed_submitted_job_id is not None:
                raise ControllerSchedulerOperationError(
                    "query operation forbids a submitted job claim"
                )

        completion = (
            self.finished_monotonic_ns,
            self.exit_code,
            self.stdout_size_bytes,
            self.stdout_sha256,
            self.stderr_size_bytes,
            self.stderr_sha256,
        )
        if self.outcome is ControllerSchedulerOperationOutcome.UNKNOWN:
            if any(value is not None for value in completion):
                raise ControllerSchedulerOperationError(
                    "unknown operation forbids completion facts"
                )
            if self.claimed_submitted_job_id is not None:
                raise ControllerSchedulerOperationError(
                    "unknown operation forbids a submitted job claim"
                )
            return

        if any(value is None for value in completion):
            raise ControllerSchedulerOperationError(
                "completed operation requires all completion facts"
            )
        assert self.finished_monotonic_ns is not None
        assert self.exit_code is not None
        assert self.stdout_size_bytes is not None
        assert self.stdout_sha256 is not None
        assert self.stderr_size_bytes is not None
        assert self.stderr_sha256 is not None
        _nonnegative(self.finished_monotonic_ns, "finished_monotonic_ns")
        _integer(self.exit_code, "exit_code")
        if self.finished_monotonic_ns < self.started_monotonic_ns:
            raise ControllerSchedulerOperationError(
                "operation completion predates its start"
            )
        _nonnegative(self.stdout_size_bytes, "stdout_size_bytes")
        _nonnegative(self.stderr_size_bytes, "stderr_size_bytes")
        _digest(self.stdout_sha256, "stdout_sha256")
        _digest(self.stderr_sha256, "stderr_sha256")
        if self.outcome is ControllerSchedulerOperationOutcome.SUCCEEDED:
            if self.exit_code != 0:
                raise ControllerSchedulerOperationError(
                    "successful operation requires exit code zero"
                )
            if self.operation is ControllerSchedulerOperationKind.SUBMIT:
                _positive(
                    self.claimed_submitted_job_id,
                    "claimed_submitted_job_id",
                )
        else:
            if self.exit_code == 0:
                raise ControllerSchedulerOperationError(
                    "failed operation requires nonzero exit code"
                )
            if self.claimed_submitted_job_id is not None:
                raise ControllerSchedulerOperationError(
                    "failed operation forbids a submitted job claim"
                )
