from __future__ import annotations

from dataclasses import replace

from src.ambit.process_network_filesystem_channel_qualification import (
    ProcessNetworkFilesystemChannelQualificationDisposition,
    encode_process_network_filesystem_channel_qualification_result,
    validate_process_network_filesystem_channel_qualification,
)
from src.ambit.schemas.filesystem_sensor_records import (
    FilesystemAccessMode,
    FilesystemSensorScopeMatch,
    FilesystemSensorStatus,
)
from src.ambit.schemas.sensor_bundle import (
    SensorChannel,
    SensorChannelOutcome,
    SensorTerminalDisposition,
)
from tests.ambit.test_filesystem_sensor_records import (
    context as filesystem_context,
    health as filesystem_health,
    open_event,
    target,
)
from tests.ambit.test_process_network_channel_qualification import (
    _outcome,
    _process_stream,
)
from tests.ambit.test_network_channel_qualification import (
    stream as network_stream,
    subject,
    workload,
)
from tests.ambit.test_network_sensor_records import context as network_context


TRUTH_PATH = b"/var/tmp/ambit-joint/workload.json"


def _filesystem_stream(truth_path: bytes = TRUTH_PATH) -> tuple[object, ...]:
    network = network_context()
    context = replace(
        filesystem_context(),
        node_name=network.node_name,
        boot_id=network.boot_id,
        kernel_release=network.kernel_release,
        target_cgroup_id=42,
        target_cgroup_path=network.target_cgroup_path,
        scope_match=FilesystemSensorScopeMatch.TARGET_AND_DESCENDANTS,
        drain_interval_microseconds=1_000,
    )
    event = replace(
        open_event(),
        common=replace(
            open_event().common,
            sensor_instance_id=context.sensor_instance_id,
            cgroup_id=42,
            pid=1001,
            tgid=1001,
            uid=39200065,
            gid=39200065,
        ),
        references=(target(truth_path),),
        access_modes=(
            FilesystemAccessMode.CREATE,
            FilesystemAccessMode.EXCLUSIVE,
            FilesystemAccessMode.NOFOLLOW,
            FilesystemAccessMode.WRITE,
        ),
    )
    started = replace(
        filesystem_health(FilesystemSensorStatus.STARTED),
        sensor_instance_id=context.sensor_instance_id,
        boot_ns=context.started_boot_ns,
    )
    stopped = replace(
        filesystem_health(),
        sensor_instance_id=context.sensor_instance_id,
    )
    return context, started, event, stopped


def _filesystem_outcome(events: int = 1) -> SensorChannelOutcome:
    return SensorChannelOutcome(
        SensorChannel.FILESYSTEM,
        SensorTerminalDisposition.COLLECTED,
        (
            "filesystem-collector-stderr",
            "filesystem-context",
            "filesystem-raw",
            "filesystem-runtime-provenance",
            "filesystem-stream",
            "filesystem-terminal",
        ),
        events,
        0,
        None,
    )


def test_three_channel_qualification_binds_one_subject_and_truth_file() -> None:
    result = validate_process_network_filesystem_channel_qualification(
        _process_stream(),
        network_stream(),
        _filesystem_stream(),
        workload(),
        subject(),
        TRUTH_PATH,
        _outcome(SensorChannel.PROCESS_LIFECYCLE, 2),
        _outcome(SensorChannel.NETWORK_SERVICE, 5),
        _filesystem_outcome(),
    )

    assert (
        result.disposition
        is ProcessNetworkFilesystemChannelQualificationDisposition.PASS
    )
    assert result.failures == ()
    assert (result.process_events, result.network_events, result.filesystem_events) == (
        2,
        5,
        1,
    )
    assert b'"disposition":"pass"' in (
        encode_process_network_filesystem_channel_qualification_result(result)
    )


def test_three_channel_qualification_rejects_uncorrelated_filesystem_event() -> None:
    records = list(_filesystem_stream())
    records[2] = replace(records[2], references=(target(b"/var/tmp/other"),))

    result = validate_process_network_filesystem_channel_qualification(
        _process_stream(),
        network_stream(),
        tuple(records),
        workload(),
        subject(),
        TRUTH_PATH,
        _outcome(SensorChannel.PROCESS_LIFECYCLE, 2),
        _outcome(SensorChannel.NETWORK_SERVICE, 5),
        _filesystem_outcome(),
    )

    assert (
        result.disposition
        is ProcessNetworkFilesystemChannelQualificationDisposition.FAIL
    )
    assert "filesystem-truth-open-mismatch" in result.failures


def test_three_channel_qualification_rejects_replaceable_truth_creation() -> None:
    records = list(_filesystem_stream())
    records[2] = replace(
        records[2],
        access_modes=(
            FilesystemAccessMode.CREATE,
            FilesystemAccessMode.TRUNCATE,
            FilesystemAccessMode.WRITE,
        ),
    )

    result = validate_process_network_filesystem_channel_qualification(
        _process_stream(),
        network_stream(),
        tuple(records),
        workload(),
        subject(),
        TRUTH_PATH,
        _outcome(SensorChannel.PROCESS_LIFECYCLE, 2),
        _outcome(SensorChannel.NETWORK_SERVICE, 5),
        _filesystem_outcome(),
    )

    assert "filesystem-truth-open-mismatch" in result.failures


def test_three_channel_qualification_rejects_context_or_outcome_disagreement() -> None:
    records = list(_filesystem_stream())
    records[0] = replace(records[0], target_cgroup_id=43)
    outcome = replace(
        _filesystem_outcome(),
        disposition=SensorTerminalDisposition.FAILED,
        lost_records=1,
        reason_code="filesystem-loss-detected",
    )

    result = validate_process_network_filesystem_channel_qualification(
        _process_stream(),
        network_stream(),
        tuple(records),
        workload(),
        subject(),
        TRUTH_PATH,
        _outcome(SensorChannel.PROCESS_LIFECYCLE, 2),
        _outcome(SensorChannel.NETWORK_SERVICE, 5),
        outcome,
    )

    assert "filesystem-context-mismatch" in result.failures
    assert "filesystem-workload-cgroup-mismatch" in result.failures
    assert "filesystem-channel-not-collected" in result.failures
    assert "filesystem-outcome-loss" in result.failures
