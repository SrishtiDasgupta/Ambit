"""Semantic qualification of joint process, network, and filesystem collection."""

from __future__ import annotations

import base64
import enum
import json
from dataclasses import dataclass

from .network_channel_qualification import NetworkChannelQualificationWorkload
from .network_channel_runtime import NetworkChannelDnsSubject
from .process_network_channel_qualification import (
    ProcessNetworkChannelQualificationDisposition,
    ProcessNetworkChannelQualificationError,
    validate_process_network_channel_qualification,
)
from .schemas.filesystem_sensor_records import (
    FilesystemAccessMode,
    FilesystemOperation,
    FilesystemOperationEvent,
    FilesystemOperationOutcome,
    FilesystemReferenceRole,
    FilesystemSensorContext,
    FilesystemSensorHealth,
    FilesystemSensorRecord,
    FilesystemSensorStatus,
)
from .schemas.network_sensor_records import NetworkSensorRecord
from .schemas.sensor_bundle import (
    SensorChannel,
    SensorChannelOutcome,
    SensorTerminalDisposition,
)
from .storage.jsonl_filesystem_sensor_records import validate_filesystem_sensor_stream
from .storage.jsonl_process_sensor_records import ProcessSensorRecord


PROCESS_NETWORK_FILESYSTEM_CHANNEL_QUALIFICATION_RESULT_SCHEMA_V01 = (
    "ambit.process-network-filesystem-channel-qualification-result/v0.1"
)


class ProcessNetworkFilesystemChannelQualificationError(ValueError):
    """Raised when three-channel qualification inputs are structurally invalid."""


class ProcessNetworkFilesystemChannelQualificationDisposition(str, enum.Enum):
    PASS = "pass"
    FAIL = "fail"


@dataclass(frozen=True)
class ProcessNetworkFilesystemChannelQualificationResult:
    disposition: ProcessNetworkFilesystemChannelQualificationDisposition
    failures: tuple[str, ...]
    process_events: int
    network_events: int
    filesystem_events: int
    subject_pid: int
    subject_tgid: int
    target_cgroup_id: int
    filesystem_truth_path: bytes
    schema_version: str = (
        PROCESS_NETWORK_FILESYSTEM_CHANNEL_QUALIFICATION_RESULT_SCHEMA_V01
    )

    def __post_init__(self) -> None:
        if (
            self.schema_version
            != PROCESS_NETWORK_FILESYSTEM_CHANNEL_QUALIFICATION_RESULT_SCHEMA_V01
        ):
            raise ProcessNetworkFilesystemChannelQualificationError(
                "three-channel result schema is unsupported"
            )
        if not isinstance(
            self.disposition,
            ProcessNetworkFilesystemChannelQualificationDisposition,
        ):
            raise ProcessNetworkFilesystemChannelQualificationError(
                "three-channel disposition is invalid"
            )
        if (
            not isinstance(self.failures, tuple)
            or tuple(sorted(set(self.failures))) != self.failures
            or any(not isinstance(item, str) or not item for item in self.failures)
        ):
            raise ProcessNetworkFilesystemChannelQualificationError(
                "three-channel failures are invalid"
            )
        if (
            self.disposition
            is ProcessNetworkFilesystemChannelQualificationDisposition.PASS
        ) != (not self.failures):
            raise ProcessNetworkFilesystemChannelQualificationError(
                "three-channel disposition and failures disagree"
            )
        for field_name in (
            "process_events",
            "network_events",
            "filesystem_events",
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
                raise ProcessNetworkFilesystemChannelQualificationError(
                    f"{field_name} is invalid"
                )
        _validate_truth_path(self.filesystem_truth_path)


def _validate_truth_path(value: bytes) -> None:
    if (
        not isinstance(value, bytes)
        or not value.startswith(b"/")
        or value == b"/"
        or value.endswith(b"/")
        or b"\x00" in value
        or b"//" in value
        or len(value) > 4_096
        or any(part in (b".", b"..") for part in value.split(b"/"))
    ):
        raise ProcessNetworkFilesystemChannelQualificationError(
            "filesystem truth path is invalid"
        )


def encode_process_network_filesystem_channel_qualification_result(
    value: ProcessNetworkFilesystemChannelQualificationResult,
) -> bytes:
    """Encode one canonical three-channel qualification result."""

    if not isinstance(value, ProcessNetworkFilesystemChannelQualificationResult):
        raise TypeError(
            "value must be ProcessNetworkFilesystemChannelQualificationResult"
        )
    return (
        json.dumps(
            {
                "schema_version": value.schema_version,
                "disposition": value.disposition.value,
                "failures": list(value.failures),
                "process_events": value.process_events,
                "network_events": value.network_events,
                "filesystem_events": value.filesystem_events,
                "subject_pid": value.subject_pid,
                "subject_tgid": value.subject_tgid,
                "target_cgroup_id": value.target_cgroup_id,
                "filesystem_truth_path": {
                    "encoding": "base64",
                    "data": base64.b64encode(value.filesystem_truth_path).decode(
                        "ascii"
                    ),
                },
            },
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode()


def _filesystem_outcome_failures(
    outcome: SensorChannelOutcome, event_count: int
) -> list[str]:
    if (
        not isinstance(outcome, SensorChannelOutcome)
        or outcome.channel is not SensorChannel.FILESYSTEM
    ):
        raise ProcessNetworkFilesystemChannelQualificationError(
            "filesystem channel outcome is invalid"
        )
    failures: list[str] = []
    if outcome.disposition is not SensorTerminalDisposition.COLLECTED:
        failures.append("filesystem-channel-not-collected")
    if outcome.observed_records != event_count:
        failures.append("filesystem-outcome-count-mismatch")
    if outcome.lost_records != 0:
        failures.append("filesystem-outcome-loss")
    return failures


def validate_process_network_filesystem_channel_qualification(
    process_records: tuple[ProcessSensorRecord, ...],
    network_records: tuple[NetworkSensorRecord, ...],
    filesystem_records: tuple[FilesystemSensorRecord, ...],
    workload: NetworkChannelQualificationWorkload,
    subject: NetworkChannelDnsSubject,
    filesystem_truth_path: bytes,
    process_outcome: SensorChannelOutcome,
    network_outcome: SensorChannelOutcome,
    filesystem_outcome: SensorChannelOutcome,
) -> ProcessNetworkFilesystemChannelQualificationResult:
    """Require three loss-free channels to identify one controlled workload."""

    _validate_truth_path(filesystem_truth_path)
    try:
        process_network = validate_process_network_channel_qualification(
            process_records,
            network_records,
            workload,
            subject,
            process_outcome,
            network_outcome,
        )
        filesystem_stream = validate_filesystem_sensor_stream(
            filesystem_records, require_terminal=True
        )
    except (ValueError, ProcessNetworkChannelQualificationError) as exc:
        raise ProcessNetworkFilesystemChannelQualificationError(
            "three-channel sensor stream is invalid"
        ) from exc

    filesystem_context = filesystem_stream[0]
    filesystem_terminal = filesystem_stream[-1]
    assert isinstance(filesystem_context, FilesystemSensorContext)
    assert isinstance(filesystem_terminal, FilesystemSensorHealth)
    filesystem_events = tuple(
        item
        for item in filesystem_stream
        if isinstance(item, FilesystemOperationEvent)
    )
    failures = [
        f"process-network-{item}" for item in process_network.failures
    ]
    if (
        process_network.disposition
        is not ProcessNetworkChannelQualificationDisposition.PASS
        and not process_network.failures
    ):
        failures.append("process-network-qualification-failed")

    network_context = network_records[0]
    expected_context = (
        network_context.cluster_name,
        network_context.node_name,
        network_context.boot_id,
        network_context.kernel_release,
        network_context.target_cgroup_id,
        network_context.target_cgroup_path,
    )
    observed_context = (
        filesystem_context.cluster_name,
        filesystem_context.node_name,
        filesystem_context.boot_id,
        filesystem_context.kernel_release,
        filesystem_context.target_cgroup_id,
        filesystem_context.target_cgroup_path,
    )
    if observed_context != expected_context:
        failures.append("filesystem-context-mismatch")
    if filesystem_context.target_cgroup_id != workload.cgroup_id:
        failures.append("filesystem-workload-cgroup-mismatch")
    if filesystem_terminal.status is not FilesystemSensorStatus.STOPPED:
        failures.append("filesystem-terminal-not-clean")
    if (
        filesystem_terminal.kernel_operations_observed
        != filesystem_terminal.events_written
    ):
        failures.append("filesystem-loss-detected")

    required_modes = {
        FilesystemAccessMode.WRITE,
        FilesystemAccessMode.CREATE,
        FilesystemAccessMode.EXCLUSIVE,
        FilesystemAccessMode.NOFOLLOW,
    }
    matching_truth_opens = tuple(
        event
        for event in filesystem_events
        if event.common.pid == workload.pid
        and event.common.tgid == workload.tgid
        and event.common.cgroup_id == workload.cgroup_id
        and event.common.uid == subject.uid
        and event.common.gid == subject.gid
        and event.operation is FilesystemOperation.OPEN
        and event.outcome is FilesystemOperationOutcome.SUCCEEDED
        and len(event.references) == 1
        and event.references[0].role is FilesystemReferenceRole.TARGET
        and event.references[0].path.path == filesystem_truth_path
        and required_modes.issubset(event.access_modes)
    )
    if len(matching_truth_opens) != 1:
        failures.append("filesystem-truth-open-mismatch")
    failures.extend(
        _filesystem_outcome_failures(filesystem_outcome, len(filesystem_events))
    )
    ordered = tuple(sorted(set(failures)))
    return ProcessNetworkFilesystemChannelQualificationResult(
        disposition=(
            ProcessNetworkFilesystemChannelQualificationDisposition.FAIL
            if ordered
            else ProcessNetworkFilesystemChannelQualificationDisposition.PASS
        ),
        failures=ordered,
        process_events=process_network.process_events,
        network_events=process_network.network_events,
        filesystem_events=len(filesystem_events),
        subject_pid=process_network.subject_pid,
        subject_tgid=process_network.subject_tgid,
        target_cgroup_id=process_network.target_cgroup_id,
        filesystem_truth_path=filesystem_truth_path,
    )
