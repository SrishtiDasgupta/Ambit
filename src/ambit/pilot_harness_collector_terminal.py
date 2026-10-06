"""Pure qualification of the pilot process collector's terminal stream."""

from __future__ import annotations

import enum
import hashlib
from dataclasses import dataclass
from typing import Iterable

from .pilot_harness_collector_activation import PilotHarnessCollectorActiveCapture
from .pilot_harness_deployment_plan import (
    PilotHarnessDeploymentPlan,
    pilot_harness_deployment_plan_sha256,
)
from .schemas.pilot_harness import PilotHarnessPhase, PilotHarnessTransition
from .schemas.process_sensor_records import (
    ProcessLifecycleEvent,
    ProcessSensorHealth,
    ProcessSensorStatus,
)
from .storage.jsonl_process_sensor_records import (
    ProcessSensorRecord,
    encode_process_sensor_record,
    validate_process_sensor_stream,
)
from .storage.pilot_harness_collector_active_store import (
    pilot_harness_collector_active_sha256,
)


class PilotHarnessCollectorTerminalDisposition(str, enum.Enum):
    SEALED = "sealed"
    REJECTED = "rejected"


class PilotHarnessCollectorTerminalFailure(str, enum.Enum):
    IDENTITY_MISMATCH = "identity-mismatch"
    PROCESS_EXIT_INVALID = "process-exit-invalid"
    STREAM_STRUCTURE_INVALID = "stream-structure-invalid"
    STREAM_BYTES_INVALID = "stream-bytes-invalid"
    ACTIVE_PREFIX_MISMATCH = "active-prefix-mismatch"
    TERMINAL_STATUS_INVALID = "terminal-status-invalid"
    RING_RESERVATION_LOSS = "ring-reservation-loss"
    ABI_RECORD_REJECTION = "abi-record-rejection"
    USERSPACE_WRITE_FAILURE = "userspace-write-failure"


@dataclass(frozen=True)
class PilotHarnessCollectorTerminalResult:
    disposition: PilotHarnessCollectorTerminalDisposition
    failures: tuple[PilotHarnessCollectorTerminalFailure, ...]
    process_stream_sha256: str
    process_stream_size_bytes: int
    event_count: int | None
    terminal_health: ProcessSensorHealth | None

    def __post_init__(self) -> None:
        sealed = self.disposition is PilotHarnessCollectorTerminalDisposition.SEALED
        if sealed != (not self.failures):
            raise ValueError("collector terminal disposition conflicts with failures")


def evaluate_pilot_harness_collector_terminal(
    plan: PilotHarnessDeploymentPlan,
    active: PilotHarnessCollectorActiveCapture,
    workload_finished: PilotHarnessTransition,
    records: Iterable[ProcessSensorRecord],
    stream_bytes: bytes,
    *,
    collector_returncode: int,
) -> PilotHarnessCollectorTerminalResult:
    """Require an exact, clean terminal stream for the already-owned collector."""

    if not isinstance(plan, PilotHarnessDeploymentPlan):
        raise TypeError("plan must be a PilotHarnessDeploymentPlan")
    if not isinstance(active, PilotHarnessCollectorActiveCapture):
        raise TypeError("active must be a PilotHarnessCollectorActiveCapture")
    if not isinstance(workload_finished, PilotHarnessTransition):
        raise TypeError("workload_finished must be a PilotHarnessTransition")
    if not isinstance(stream_bytes, bytes):
        raise TypeError("stream_bytes must be bytes")
    if isinstance(collector_returncode, bool) or not isinstance(
        collector_returncode, int
    ):
        raise TypeError("collector_returncode must be an integer")

    failures: list[PilotHarnessCollectorTerminalFailure] = []
    if (
        workload_finished.phase is not PilotHarnessPhase.WORKLOAD_FINISHED
        or workload_finished.plan_sha256
        != pilot_harness_deployment_plan_sha256(plan)
        or not (plan.run_id == active.run_id == workload_finished.run_id)
        or not (plan.nonce == active.nonce == workload_finished.nonce)
        or active.plan_sha256 != workload_finished.plan_sha256
        or active.job_id != workload_finished.job_id
        or active.node_name != workload_finished.node_name
        or workload_finished.verified_job_uid != plan.expected_submitter_uid
        or workload_finished.collector_context_sha256
        != pilot_harness_collector_active_sha256(active)
        or workload_finished.workload_completion_sha256 is None
    ):
        failures.append(PilotHarnessCollectorTerminalFailure.IDENTITY_MISMATCH)
    if collector_returncode != 0:
        failures.append(PilotHarnessCollectorTerminalFailure.PROCESS_EXIT_INVALID)

    materialized = tuple(records)
    valid_records: tuple[ProcessSensorRecord, ...] | None
    try:
        valid_records = validate_process_sensor_stream(materialized)
    except (TypeError, ValueError):
        valid_records = None
        failures.append(
            PilotHarnessCollectorTerminalFailure.STREAM_STRUCTURE_INVALID
        )

    canonical: bytes | None = None
    try:
        canonical = b"".join(
            encode_process_sensor_record(record) for record in materialized
        )
    except (TypeError, ValueError):
        pass
    if canonical != stream_bytes:
        failures.append(PilotHarnessCollectorTerminalFailure.STREAM_BYTES_INVALID)

    terminal: ProcessSensorHealth | None = None
    event_count: int | None = None
    if valid_records is not None:
        event_count = sum(
            isinstance(record, ProcessLifecycleEvent) for record in valid_records
        )
        candidate = valid_records[-1]
        if isinstance(candidate, ProcessSensorHealth):
            terminal = candidate
        if (
            valid_records[0] != active.context_record
            or valid_records[1] != active.started_record
            or not stream_bytes.startswith(
                active.context_record_bytes + active.started_record_bytes
            )
        ):
            failures.append(
                PilotHarnessCollectorTerminalFailure.ACTIVE_PREFIX_MISMATCH
            )
    if terminal is None or terminal.status is not ProcessSensorStatus.STOPPED:
        failures.append(
            PilotHarnessCollectorTerminalFailure.TERMINAL_STATUS_INVALID
        )
    if terminal is not None:
        if terminal.ring_reservation_failures != 0:
            failures.append(
                PilotHarnessCollectorTerminalFailure.RING_RESERVATION_LOSS
            )
        if terminal.abi_records_rejected != 0:
            failures.append(
                PilotHarnessCollectorTerminalFailure.ABI_RECORD_REJECTION
            )
        if terminal.userspace_write_failures != 0:
            failures.append(
                PilotHarnessCollectorTerminalFailure.USERSPACE_WRITE_FAILURE
            )

    return PilotHarnessCollectorTerminalResult(
        PilotHarnessCollectorTerminalDisposition.SEALED
        if not failures
        else PilotHarnessCollectorTerminalDisposition.REJECTED,
        tuple(failures),
        hashlib.sha256(stream_bytes).hexdigest(),
        len(stream_bytes),
        event_count,
        terminal,
    )
