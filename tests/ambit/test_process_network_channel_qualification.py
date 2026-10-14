from __future__ import annotations

from dataclasses import replace

from src.ambit.network_channel_qualification import (
    NetworkChannelQualificationWorkload,
)
from src.ambit.process_network_channel_qualification import (
    ProcessNetworkChannelQualificationDisposition,
    encode_process_network_channel_qualification_result,
    validate_process_network_channel_qualification,
)
from src.ambit.schemas.process_sensor_records import (
    ExecEvent,
    ExitEvent,
    ProcessEventCommon,
    ProcessEventKind,
    ProcessLifecycleEvent,
    ProcessSensorScopeMatch,
)
from src.ambit.schemas.sensor_bundle import (
    SensorChannel,
    SensorChannelOutcome,
    SensorTerminalDisposition,
)
from tests.ambit.test_jsonl_process_sensor_records import (
    context as process_context,
    health,
)
from tests.ambit.test_network_channel_qualification import (
    stream as network_stream,
    subject,
    workload,
)
from tests.ambit.test_network_sensor_records import context as network_context
from src.ambit.schemas.process_sensor_records import ProcessSensorStatus


def _process_stream() -> tuple[object, ...]:
    network = network_context()
    source_context = replace(
        process_context(),
        node_name=network.node_name,
        boot_id=network.boot_id,
        target_cgroup_id=42,
        target_cgroup_path=network.target_cgroup_path,
        scope_match=ProcessSensorScopeMatch.TARGET_AND_DESCENDANTS,
        ring_buffer_capacity_bytes=262_144,
        drain_interval_microseconds=100_000,
    )
    common = ProcessEventCommon(
        source_context.sensor_instance_id,
        1,
        110,
        0,
        42,
        1001,
        1001,
        39200065,
        39200065,
        b"worker",
    )
    executed = ProcessLifecycleEvent(
        common,
        ProcessEventKind.EXEC,
        ExecEvent(1001, 1001, b"/opt/worker", False),
    )
    exited = ProcessLifecycleEvent(
        replace(common, sequence=2, boot_ns=130),
        ProcessEventKind.EXIT,
        ExitEvent(1001, b"worker", 120),
    )
    started = health(
        ProcessSensorStatus.STARTED,
        boot_ns=100,
        observed=0,
        submitted=0,
        reserve_failures=0,
        received=0,
        rejected=0,
        written=0,
        write_failures=0,
    )
    terminal = health(
        ProcessSensorStatus.STOPPED,
        boot_ns=140,
        observed=2,
        submitted=2,
        reserve_failures=0,
        received=2,
        rejected=0,
        written=2,
        write_failures=0,
    )
    return source_context, started, executed, exited, terminal


def _outcome(channel: SensorChannel, events: int) -> SensorChannelOutcome:
    return SensorChannelOutcome(
        channel,
        SensorTerminalDisposition.COLLECTED,
        (
            ("process-collector-stderr", "process-lifecycle-stream")
            if channel is SensorChannel.PROCESS_LIFECYCLE
            else (
                "network-context",
                "network-dns-raw",
                "network-dns-terminal",
                "network-jsonl",
                "network-native-collector-diagnostics",
                "network-runtime-provenance",
                "network-socket-connect-shutdown-raw",
                "network-socket-connect-shutdown-terminal",
                "network-socket-lifecycle-transfer-raw",
                "network-socket-lifecycle-transfer-terminal",
                "network-terminal-outcome",
            )
        ),
        events,
        0,
        None,
    )


def test_joint_qualification_binds_both_channels_to_one_subject() -> None:
    result = validate_process_network_channel_qualification(
        _process_stream(),
        network_stream(),
        workload(),
        subject(),
        _outcome(SensorChannel.PROCESS_LIFECYCLE, 2),
        _outcome(SensorChannel.NETWORK_SERVICE, 5),
    )

    assert result.disposition is ProcessNetworkChannelQualificationDisposition.PASS
    assert result.failures == ()
    assert result.process_events == 2
    assert result.network_events == 5
    assert b'"disposition":"pass"' in (
        encode_process_network_channel_qualification_result(result)
    )


def test_joint_qualification_rejects_cross_channel_pid_disagreement() -> None:
    records = list(_process_stream())
    records[2] = replace(
        records[2],
        common=replace(records[2].common, pid=1002, tgid=1002),
        event=replace(records[2].event, pid=1002, old_pid=1002),
    )

    result = validate_process_network_channel_qualification(
        tuple(records),
        network_stream(),
        workload(),
        subject(),
        _outcome(SensorChannel.PROCESS_LIFECYCLE, 2),
        _outcome(SensorChannel.NETWORK_SERVICE, 5),
    )

    assert result.disposition is ProcessNetworkChannelQualificationDisposition.FAIL
    assert "subject-exec-mismatch" in result.failures
    assert "process-event-set-mismatch" in result.failures


def test_joint_qualification_rejects_loss_or_wrong_cgroup() -> None:
    records = list(_process_stream())
    records[0] = replace(records[0], target_cgroup_id=43)
    process_outcome = SensorChannelOutcome(
        SensorChannel.PROCESS_LIFECYCLE,
        SensorTerminalDisposition.FAILED,
        ("process-collector-stderr", "process-lifecycle-stream"),
        2,
        1,
        "process-loss-detected",
    )

    result = validate_process_network_channel_qualification(
        tuple(records),
        network_stream(),
        workload(),
        subject(),
        process_outcome,
        _outcome(SensorChannel.NETWORK_SERVICE, 5),
    )

    assert result.disposition is ProcessNetworkChannelQualificationDisposition.FAIL
    assert "channel-context-mismatch" in result.failures
    assert "workload-cgroup-mismatch" in result.failures
    assert "process-lifecycle-channel-not-collected" in result.failures
    assert "process-lifecycle-outcome-loss" in result.failures
