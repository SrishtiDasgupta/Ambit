"""Independent semantic qualification of joint process and network collection."""

from __future__ import annotations

import enum
import json
from dataclasses import dataclass

from .network_channel_qualification import (
    NetworkChannelQualificationDisposition,
    NetworkChannelQualificationWorkload,
    validate_network_channel_qualification,
)
from .network_channel_runtime import NetworkChannelDnsSubject
from .schemas.network_sensor_records import (
    NetworkSensorContext,
    NetworkSensorRecord,
)
from .schemas.process_sensor_records import (
    ExecEvent,
    ExitEvent,
    ProcessEventKind,
    ProcessLifecycleEvent,
    ProcessSensorContext,
    ProcessSensorHealth,
    ProcessSensorStatus,
)
from .schemas.sensor_bundle import (
    SensorChannel,
    SensorChannelOutcome,
    SensorTerminalDisposition,
)
from .storage.jsonl_network_sensor_records import validate_network_sensor_stream
from .storage.jsonl_process_sensor_records import (
    ProcessSensorRecord,
    validate_process_sensor_stream,
)


PROCESS_NETWORK_CHANNEL_QUALIFICATION_RESULT_SCHEMA_V01 = (
    "ambit.process-network-channel-qualification-result/v0.1"
)


class ProcessNetworkChannelQualificationError(ValueError):
    """Raised when joint qualification inputs are structurally invalid."""


class ProcessNetworkChannelQualificationDisposition(str, enum.Enum):
    PASS = "pass"
    FAIL = "fail"


@dataclass(frozen=True)
class ProcessNetworkChannelQualificationResult:
    disposition: ProcessNetworkChannelQualificationDisposition
    failures: tuple[str, ...]
    process_events: int
    network_events: int
    subject_pid: int
    subject_tgid: int
    target_cgroup_id: int
    schema_version: str = PROCESS_NETWORK_CHANNEL_QUALIFICATION_RESULT_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != PROCESS_NETWORK_CHANNEL_QUALIFICATION_RESULT_SCHEMA_V01:
            raise ProcessNetworkChannelQualificationError(
                "joint qualification result schema is unsupported"
            )
        if not isinstance(
            self.disposition, ProcessNetworkChannelQualificationDisposition
        ):
            raise ProcessNetworkChannelQualificationError(
                "joint qualification disposition is invalid"
            )
        if (
            not isinstance(self.failures, tuple)
            or tuple(sorted(set(self.failures))) != self.failures
            or any(not isinstance(item, str) or not item for item in self.failures)
        ):
            raise ProcessNetworkChannelQualificationError(
                "joint qualification failures are invalid"
            )
        if (self.disposition is ProcessNetworkChannelQualificationDisposition.PASS) != (
            not self.failures
        ):
            raise ProcessNetworkChannelQualificationError(
                "joint qualification disposition and failures disagree"
            )
        for field_name in (
            "process_events",
            "network_events",
            "subject_pid",
            "subject_tgid",
            "target_cgroup_id",
        ):
            value = getattr(self, field_name)
            minimum = 0 if field_name.endswith("events") else 1
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or value < minimum
            ):
                raise ProcessNetworkChannelQualificationError(
                    f"{field_name} is invalid"
                )


def encode_process_network_channel_qualification_result(
    value: ProcessNetworkChannelQualificationResult,
) -> bytes:
    """Encode one canonical joint semantic qualification result."""

    if not isinstance(value, ProcessNetworkChannelQualificationResult):
        raise TypeError("value must be ProcessNetworkChannelQualificationResult")
    return (
        json.dumps(
            {
                "schema_version": value.schema_version,
                "disposition": value.disposition.value,
                "failures": list(value.failures),
                "process_events": value.process_events,
                "network_events": value.network_events,
                "subject_pid": value.subject_pid,
                "subject_tgid": value.subject_tgid,
                "target_cgroup_id": value.target_cgroup_id,
            },
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode()


def _channel_outcome_failures(
    outcome: SensorChannelOutcome,
    *,
    channel: SensorChannel,
    event_count: int,
) -> list[str]:
    if not isinstance(outcome, SensorChannelOutcome) or outcome.channel is not channel:
        raise ProcessNetworkChannelQualificationError(
            f"{channel.value} channel outcome is invalid"
        )
    failures: list[str] = []
    if outcome.disposition is not SensorTerminalDisposition.COLLECTED:
        failures.append(f"{channel.value}-channel-not-collected")
    if outcome.observed_records != event_count:
        failures.append(f"{channel.value}-outcome-count-mismatch")
    if outcome.lost_records != 0:
        failures.append(f"{channel.value}-outcome-loss")
    return failures


def validate_process_network_channel_qualification(
    process_records: tuple[ProcessSensorRecord, ...],
    network_records: tuple[NetworkSensorRecord, ...],
    workload: NetworkChannelQualificationWorkload,
    subject: NetworkChannelDnsSubject,
    process_outcome: SensorChannelOutcome,
    network_outcome: SensorChannelOutcome,
) -> ProcessNetworkChannelQualificationResult:
    """Require two clean channels to identify the same controlled workload."""

    try:
        process_stream = validate_process_sensor_stream(
            process_records, require_terminal=True
        )
        network_stream = validate_network_sensor_stream(
            network_records, require_terminal=True
        )
    except ValueError as exc:
        raise ProcessNetworkChannelQualificationError(
            "joint sensor stream is invalid"
        ) from exc
    if not isinstance(workload, NetworkChannelQualificationWorkload) or not isinstance(
        subject, NetworkChannelDnsSubject
    ):
        raise TypeError("joint workload identity is invalid")

    process_context = process_stream[0]
    process_terminal = process_stream[-1]
    network_context = network_stream[0]
    assert isinstance(process_context, ProcessSensorContext)
    assert isinstance(process_terminal, ProcessSensorHealth)
    assert isinstance(network_context, NetworkSensorContext)
    process_events = tuple(
        item for item in process_stream if isinstance(item, ProcessLifecycleEvent)
    )
    network_event_count = len(network_stream) - 3
    failures: list[str] = []

    network_result = validate_network_channel_qualification(
        network_stream, workload, subject
    )
    if network_result.disposition is not NetworkChannelQualificationDisposition.PASS:
        failures.extend(f"network-{item}" for item in network_result.failures)

    shared_context = (
        process_context.cluster_name,
        process_context.node_name,
        process_context.boot_id,
        process_context.kernel_release,
        process_context.target_cgroup_id,
        process_context.target_cgroup_path,
    )
    observed_network_context = (
        network_context.cluster_name,
        network_context.node_name,
        network_context.boot_id,
        network_context.kernel_release,
        network_context.target_cgroup_id,
        network_context.target_cgroup_path,
    )
    if shared_context != observed_network_context:
        failures.append("channel-context-mismatch")
    if (
        process_context.target_cgroup_id != workload.cgroup_id
        or workload.cgroup_id != network_context.target_cgroup_id
    ):
        failures.append("workload-cgroup-mismatch")
    if process_terminal.status is not ProcessSensorStatus.STOPPED:
        failures.append("process-terminal-not-clean")
    if process_terminal.kernel_events_observed != process_terminal.events_written:
        failures.append("process-loss-detected")

    matching = tuple(
        item
        for item in process_events
        if item.common.pid == workload.pid
        and item.common.tgid == workload.tgid
        and item.common.cgroup_id == workload.cgroup_id
        and item.common.uid == subject.uid
        and item.common.gid == subject.gid
    )
    exec_events = tuple(
        item
        for item in matching
        if item.event_kind is ProcessEventKind.EXEC
        and isinstance(item.event, ExecEvent)
        and item.event.pid == workload.pid
    )
    exit_events = tuple(
        item
        for item in matching
        if item.event_kind is ProcessEventKind.EXIT
        and isinstance(item.event, ExitEvent)
        and item.event.pid == workload.pid
    )
    if len(exec_events) != 1:
        failures.append("subject-exec-mismatch")
    if len(exit_events) != 1:
        failures.append("subject-exit-mismatch")
    if len(matching) != 2 or len(process_events) != 2:
        failures.append("process-event-set-mismatch")

    failures.extend(
        _channel_outcome_failures(
            process_outcome,
            channel=SensorChannel.PROCESS_LIFECYCLE,
            event_count=len(process_events),
        )
    )
    failures.extend(
        _channel_outcome_failures(
            network_outcome,
            channel=SensorChannel.NETWORK_SERVICE,
            event_count=network_event_count,
        )
    )
    ordered = tuple(sorted(set(failures)))
    return ProcessNetworkChannelQualificationResult(
        disposition=(
            ProcessNetworkChannelQualificationDisposition.FAIL
            if ordered
            else ProcessNetworkChannelQualificationDisposition.PASS
        ),
        failures=ordered,
        process_events=len(process_events),
        network_events=network_event_count,
        subject_pid=workload.pid,
        subject_tgid=workload.tgid,
        target_cgroup_id=workload.cgroup_id,
    )
