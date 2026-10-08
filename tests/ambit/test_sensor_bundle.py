from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone

import pytest

from src.ambit.schemas.run_artifacts import VersionedReference
from src.ambit.schemas.sensor_bundle import (
    SensorApplicability,
    SensorBundleOutcome,
    SensorBundlePlan,
    SensorBundleValidationError,
    SensorChannel,
    SensorChannelOutcome,
    SensorChannelPlan,
    SensorCollectionMode,
    SensorTerminalDisposition,
    qualify_sensor_bundle_outcome,
)


SHA = "a" * 64
PLAN_SHA = "b" * 64
OUTCOME_SHA = "c" * 64
NOW = datetime(2026, 10, 8, tzinfo=timezone.utc)


def channel_plan(channel: SensorChannel) -> SensorChannelPlan:
    streaming = channel in {
        SensorChannel.PROCESS_LIFECYCLE,
        SensorChannel.FILESYSTEM,
        SensorChannel.NETWORK_SERVICE,
        SensorChannel.DEVICE_ACCELERATOR,
    }
    return SensorChannelPlan(
        channel=channel,
        producer=VersionedReference(f"ambit-{channel.value}", "0.1"),
        configuration_sha256=SHA,
        scope=VersionedReference("slurm-job-graph-scope", "0.1"),
        collection_mode=(
            SensorCollectionMode.EVENT_STREAM
            if streaming
            else SensorCollectionMode.SNAPSHOT_SEQUENCE
        ),
        applicability=(
            SensorApplicability.RESOURCE_CONDITIONAL
            if channel is SensorChannel.DEVICE_ACCELERATOR
            else SensorApplicability.ALWAYS
        ),
        evidence_artifact_ids=(f"{channel.value}-evidence",),
    )


def plan() -> SensorBundlePlan:
    return SensorBundlePlan(
        bundle=VersionedReference("ambit-common-hpc-sensor-bundle", "0.1"),
        created_at_utc=NOW,
        channels=tuple(channel_plan(channel) for channel in SensorChannel),
    )


def channel_outcome(
    channel: SensorChannel,
    disposition: SensorTerminalDisposition = SensorTerminalDisposition.COLLECTED,
) -> SensorChannelOutcome:
    if disposition is SensorTerminalDisposition.COLLECTED:
        observed, lost, reason = 1, 0, None
    elif disposition is SensorTerminalDisposition.COLLECTED_EMPTY:
        observed, lost, reason = 0, 0, None
    elif disposition is SensorTerminalDisposition.NOT_APPLICABLE:
        observed, lost, reason = 0, 0, "no-allocated-device"
    else:
        observed, lost, reason = None, None, "collector-unavailable"
    return SensorChannelOutcome(
        channel=channel,
        disposition=disposition,
        evidence_artifact_ids=(f"{channel.value}-evidence",),
        observed_records=observed,
        lost_records=lost,
        reason_code=reason,
    )


def outcome(*, gpu_not_applicable: bool = True) -> SensorBundleOutcome:
    values = []
    for channel in SensorChannel:
        disposition = (
            SensorTerminalDisposition.NOT_APPLICABLE
            if gpu_not_applicable
            and channel is SensorChannel.DEVICE_ACCELERATOR
            else SensorTerminalDisposition.COLLECTED
        )
        values.append(channel_outcome(channel, disposition))
    return SensorBundleOutcome(
        run_id="run-001",
        sensor_bundle_plan_sha256=PLAN_SHA,
        finished_at_utc=NOW,
        channels=tuple(values),
    )


def test_plan_requires_exactly_the_seven_fixed_channels() -> None:
    value = plan()

    assert {item.channel for item in value.channels} == set(SensorChannel)
    assert {item.channel.value for item in value.channels} == {
        "process-lifecycle",
        "filesystem",
        "network-service",
        "credential-context",
        "slurm",
        "apptainer",
        "device-accelerator",
    }


def test_missing_duplicate_or_extra_channel_is_impossible() -> None:
    value = plan()
    with pytest.raises(SensorBundleValidationError, match="exactly once"):
        replace(value, channels=value.channels[:-1])
    with pytest.raises(SensorBundleValidationError, match="exactly once"):
        replace(value, channels=(*value.channels, value.channels[0]))


def test_only_device_channel_is_resource_conditional_in_common_v01() -> None:
    value = plan()
    conditional = {
        item.channel
        for item in value.channels
        if item.applicability is SensorApplicability.RESOURCE_CONDITIONAL
    }
    assert conditional == {SensorChannel.DEVICE_ACCELERATOR}


def test_every_channel_requires_predeclared_evidence_and_configuration() -> None:
    item = channel_plan(SensorChannel.FILESYSTEM)
    with pytest.raises(SensorBundleValidationError, match="evidence"):
        replace(item, evidence_artifact_ids=())
    with pytest.raises(SensorBundleValidationError, match="SHA-256"):
        replace(item, configuration_sha256="not-a-digest")


def test_outcome_requires_one_terminal_record_for_every_channel() -> None:
    value = outcome()
    with pytest.raises(SensorBundleValidationError, match="exactly once"):
        replace(value, channels=value.channels[:-1])
    with pytest.raises(SensorBundleValidationError, match="exactly once"):
        replace(value, channels=(*value.channels, value.channels[0]))


def test_collected_and_collected_empty_are_distinct() -> None:
    collected = channel_outcome(SensorChannel.FILESYSTEM)
    empty = channel_outcome(
        SensorChannel.FILESYSTEM,
        SensorTerminalDisposition.COLLECTED_EMPTY,
    )
    assert collected.observed_records == 1
    assert empty.observed_records == 0
    assert collected.disposition is not empty.disposition


def test_successful_collection_requires_zero_reported_loss() -> None:
    value = channel_outcome(SensorChannel.PROCESS_LIFECYCLE)
    with pytest.raises(SensorBundleValidationError, match="zero lost"):
        replace(value, lost_records=1)
    with pytest.raises(SensorBundleValidationError, match="loss count"):
        replace(value, lost_records=None)


def test_not_applicable_requires_evidence_zero_events_and_reason() -> None:
    value = channel_outcome(
        SensorChannel.DEVICE_ACCELERATOR,
        SensorTerminalDisposition.NOT_APPLICABLE,
    )
    with pytest.raises(SensorBundleValidationError, match="reason"):
        replace(value, reason_code=None)
    with pytest.raises(SensorBundleValidationError, match="zero observed"):
        replace(value, observed_records=1)
    with pytest.raises(SensorBundleValidationError, match="evidence"):
        replace(value, evidence_artifact_ids=())


def test_failure_and_unavailable_are_not_missing_records() -> None:
    for disposition in (
        SensorTerminalDisposition.UNAVAILABLE,
        SensorTerminalDisposition.FAILED,
    ):
        value = channel_outcome(SensorChannel.FILESYSTEM, disposition)
        assert value.evidence_artifact_ids
        assert value.reason_code
        with pytest.raises(SensorBundleValidationError, match="reason"):
            replace(value, reason_code=None)


def test_cpu_run_with_evidence_backed_gpu_not_applicable_qualifies() -> None:
    result = qualify_sensor_bundle_outcome(
        plan(), PLAN_SHA, outcome(gpu_not_applicable=True), OUTCOME_SHA
    )
    assert result.qualified
    assert result.failure_codes == ()
    assert result.run_id == "run-001"
    assert result.sensor_bundle_plan_sha256 == PLAN_SHA
    assert result.sensor_bundle_outcome_sha256 == OUTCOME_SHA


def test_not_applicable_is_rejected_for_an_always_channel() -> None:
    value = outcome()
    changed = tuple(
        channel_outcome(item.channel, SensorTerminalDisposition.NOT_APPLICABLE)
        if item.channel is SensorChannel.FILESYSTEM
        else item
        for item in value.channels
    )
    result = qualify_sensor_bundle_outcome(
        plan(), PLAN_SHA, replace(value, channels=changed), OUTCOME_SHA
    )
    assert not result.qualified
    assert result.failure_codes == ("filesystem-not-applicable-for-always-channel",)


@pytest.mark.parametrize(
    "disposition",
    [SensorTerminalDisposition.UNAVAILABLE, SensorTerminalDisposition.FAILED],
)
def test_unavailable_or_failed_channel_rejects_the_run(
    disposition: SensorTerminalDisposition,
) -> None:
    value = outcome()
    changed = tuple(
        channel_outcome(item.channel, disposition)
        if item.channel is SensorChannel.NETWORK_SERVICE
        else item
        for item in value.channels
    )
    result = qualify_sensor_bundle_outcome(
        plan(), PLAN_SHA, replace(value, channels=changed), OUTCOME_SHA
    )
    assert not result.qualified
    assert result.failure_codes == (
        f"network-service-{disposition.value}",
    )


def test_outcome_must_bind_the_exact_pre_run_plan_digest() -> None:
    with pytest.raises(SensorBundleValidationError, match="plan digest"):
        qualify_sensor_bundle_outcome(plan(), "d" * 64, outcome(), OUTCOME_SHA)


def test_outcome_artifacts_must_match_the_predeclared_channel_artifacts() -> None:
    value = outcome()
    changed = tuple(
        replace(item, evidence_artifact_ids=("substituted",))
        if item.channel is SensorChannel.SLURM
        else item
        for item in value.channels
    )
    with pytest.raises(SensorBundleValidationError, match="artifact"):
        qualify_sensor_bundle_outcome(
            plan(), PLAN_SHA, replace(value, channels=changed), OUTCOME_SHA
        )
