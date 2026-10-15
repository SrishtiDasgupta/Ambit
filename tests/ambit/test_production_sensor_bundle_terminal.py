from __future__ import annotations

import hashlib
from dataclasses import replace
from datetime import datetime, timezone

import pytest

from src.ambit.production_sensor_bundle_terminal import (
    ProductionSensorBundleTerminalError,
    assemble_production_sensor_bundle_terminal,
)
from src.ambit.schemas.compatibility_manifest import (
    ChannelCompatibility,
    CompatibilityManifest,
    NodePlatformIdentity,
)
from src.ambit.schemas.production_runtime_subject import (
    ProductionRuntimeSubject,
    derive_process_lifetime_identity,
)
from src.ambit.schemas.production_workload_barrier import (
    ProductionChannelPrecondition,
    ProductionWorkloadReady,
    ProductionWorkloadRelease,
    derive_command_argv_sha256,
)
from src.ambit.schemas.run_artifacts import VersionedReference
from src.ambit.schemas.sensor_bundle import (
    SensorApplicability,
    SensorBundlePlan,
    SensorChannel,
    SensorChannelOutcome,
    SensorChannelPlan,
    SensorCollectionMode,
    SensorTerminalDisposition,
)
from src.ambit.storage.json_compatibility_manifest import (
    encode_compatibility_manifest,
)
from src.ambit.storage.json_production_runtime_subject import (
    production_runtime_subject_sha256,
)
from src.ambit.storage.json_sensor_bundle import sensor_bundle_plan_sha256


NOW = datetime(2026, 10, 15, 16, 0, tzinfo=timezone.utc)
RUN_ID = "production-seven-channel-qualification-20261015-003"
BOOT_ID = "292742ba-1227-4ef5-972e-12856c2032cd"
COMMAND = ("/opt/ambit/production-workload",)


def _plan() -> SensorBundlePlan:
    return SensorBundlePlan(
        bundle=VersionedReference("ambit-common-hpc-sensor-bundle", "0.1"),
        created_at_utc=NOW,
        channels=tuple(
            SensorChannelPlan(
                channel=channel,
                producer=VersionedReference(f"ambit-{channel.value}", "0.1"),
                configuration_sha256=f"{index + 1:x}" * 64,
                scope=VersionedReference(f"ambit-{channel.value}-scope", "0.1"),
                collection_mode=(
                    SensorCollectionMode.EVENT_STREAM
                    if channel
                    in {
                        SensorChannel.PROCESS_LIFECYCLE,
                        SensorChannel.FILESYSTEM,
                        SensorChannel.NETWORK_SERVICE,
                    }
                    else SensorCollectionMode.SNAPSHOT_SEQUENCE
                ),
                applicability=(
                    SensorApplicability.RESOURCE_CONDITIONAL
                    if channel is SensorChannel.DEVICE_ACCELERATOR
                    else SensorApplicability.ALWAYS
                ),
                evidence_artifact_ids=(f"{channel.value}-evidence",),
            )
            for index, channel in enumerate(SensorChannel)
        ),
    )


def _manifest(plan: SensorBundlePlan) -> CompatibilityManifest:
    by_channel = {item.channel: item for item in plan.channels}
    return CompatibilityManifest(
        run_id="production-compatibility-20261014-001",
        created_at_utc=NOW,
        code_commit="a" * 40,
        cluster_name="white-lion",
        nodes=(
            NodePlatformIdentity(
                node_name="white-lion-node3",
                kernel_release="5.15.0-194-generic",
                boot_id=BOOT_ID,
                btf_sha256="b" * 64,
            ),
        ),
        slurm_version="slurm 25.05.3",
        apptainer_version="1.5.1",
        bundle=plan.bundle,
        sensor_bundle_plan_sha256=sensor_bundle_plan_sha256(plan),
        channels=tuple(
            ChannelCompatibility(
                channel=channel,
                producer=by_channel[channel].producer,
                implementation_sha256=f"{index + 8:x}" * 64,
                raw_schema=f"ambit.{channel.value}/v0.1",
                configuration_sha256=by_channel[channel].configuration_sha256,
                scope=by_channel[channel].scope,
                qualification_evidence_sha256=f"{index + 1:x}" * 64,
            )
            for index, channel in enumerate(SensorChannel)
        ),
        normalizers=(),
        graph_builder=VersionedReference("ambit-runtime-graph-builder", "0.1"),
        graph_builder_sha256="c" * 64,
        graph_schema="ambit.runtime-graph/v0.1",
        contract_evaluator=VersionedReference(
            "ambit-task-authority-evaluator", "0.1"
        ),
        contract_evaluator_sha256="d" * 64,
        contract_schema="ambit.task-authority-contract/v0.1",
    )


def _subject() -> ProductionRuntimeSubject:
    return ProductionRuntimeSubject(
        run_id=RUN_ID,
        cluster_name="white-lion",
        job_id=14159,
        step_id="14159.0",
        node_name="white-lion-node3",
        boot_id=BOOT_ID,
        pid=350001,
        tgid=350001,
        process_start_ticks=112700000,
        cgroup_path="/system.slice/slurmstepd.scope/job_14159/step_0/user/task_0",
        cgroup_id=116000,
        executable_sha256="e" * 64,
        process_lifetime_identity=derive_process_lifetime_identity(
            boot_id=BOOT_ID,
            tgid=350001,
            process_start_ticks=112700000,
        ),
    )


def _ready() -> ProductionWorkloadReady:
    return ProductionWorkloadReady(
        run_id=RUN_ID,
        nonce="1" * 64,
        created_at_utc=NOW,
        subject=_subject(),
        sif_sha256="2" * 64,
        command_argv_sha256=derive_command_argv_sha256(COMMAND),
    )


def _release(
    ready: ProductionWorkloadReady,
    manifest: CompatibilityManifest,
) -> ProductionWorkloadRelease:
    manifest_sha256 = hashlib.sha256(
        encode_compatibility_manifest(manifest)
    ).hexdigest()
    return ProductionWorkloadRelease(
        run_id=ready.run_id,
        nonce=ready.nonce,
        created_at_utc=NOW,
        subject_sha256=production_runtime_subject_sha256(ready.subject),
        compatibility_epoch_id=manifest.compatibility_epoch_id,
        compatibility_manifest_sha256=manifest_sha256,
        sif_sha256=ready.sif_sha256,
        command_argv=COMMAND,
        command_argv_sha256=ready.command_argv_sha256,
        channel_preconditions=tuple(
            ProductionChannelPrecondition(channel, f"{index + 1:x}" * 64)
            for index, channel in enumerate(SensorChannel)
        ),
    )


def _outcomes() -> tuple[SensorChannelOutcome, ...]:
    return tuple(
        SensorChannelOutcome(
            channel=channel,
            disposition=(
                SensorTerminalDisposition.NOT_APPLICABLE
                if channel is SensorChannel.DEVICE_ACCELERATOR
                else SensorTerminalDisposition.COLLECTED
            ),
            evidence_artifact_ids=(f"{channel.value}-evidence",),
            observed_records=(0 if channel is SensorChannel.DEVICE_ACCELERATOR else 1),
            lost_records=0,
            reason_code=(
                "no-allocated-accelerator"
                if channel is SensorChannel.DEVICE_ACCELERATOR
                else None
            ),
        )
        for channel in SensorChannel
    )


def _assemble(**changes: object):
    plan = changes.pop("plan", _plan())
    manifest = changes.pop("compatibility_manifest", _manifest(plan))
    ready = changes.pop("ready", _ready())
    release = changes.pop("release", _release(ready, manifest))
    channel_outcomes = changes.pop("channel_outcomes", _outcomes())
    return assemble_production_sensor_bundle_terminal(
        run_id=RUN_ID,
        plan=plan,
        compatibility_manifest=manifest,
        compatibility_manifest_sha256=hashlib.sha256(
            encode_compatibility_manifest(manifest)
        ).hexdigest(),
        ready=ready,
        release=release,
        channel_outcomes=channel_outcomes,
        finished_at_utc=NOW,
        **changes,
    )


def test_assembler_produces_one_qualified_seven_channel_terminal() -> None:
    result = _assemble()

    assert result.outcome.run_id == RUN_ID
    assert tuple(item.channel for item in result.outcome.channels) == tuple(
        sorted(SensorChannel, key=lambda item: item.value)
    )
    assert result.qualification.qualified is True
    assert result.qualification.failure_codes == ()


def test_assembler_rejects_a_release_from_another_ready_record() -> None:
    ready = _ready()
    manifest = _manifest(_plan())
    release = replace(_release(ready, manifest), nonce="9" * 64)

    with pytest.raises(ProductionSensorBundleTerminalError, match="ready/release"):
        _assemble(ready=ready, release=release, compatibility_manifest=manifest)


def test_assembler_rejects_manifest_plan_or_platform_substitution() -> None:
    plan = _plan()
    manifest = _manifest(plan)

    with pytest.raises(ProductionSensorBundleTerminalError, match="plan"):
        _assemble(
            plan=plan,
            compatibility_manifest=replace(
                manifest, sensor_bundle_plan_sha256="f" * 64
            ),
        )

    with pytest.raises(ProductionSensorBundleTerminalError, match="node identity"):
        _assemble(
            plan=plan,
            compatibility_manifest=replace(
                manifest,
                nodes=(replace(manifest.nodes[0], boot_id="11111111-2222-4333-8444-555555555555"),),
            ),
        )


def test_assembler_rejects_channel_configuration_substitution() -> None:
    plan = _plan()
    manifest = _manifest(plan)
    changed = replace(
        manifest.channels[0], configuration_sha256="f" * 64
    )

    with pytest.raises(ProductionSensorBundleTerminalError, match="channel plan"):
        _assemble(
            plan=plan,
            compatibility_manifest=replace(
                manifest, channels=(changed, *manifest.channels[1:])
            ),
        )


def test_assembler_rejects_terminal_artifact_accounting_substitution() -> None:
    changed = replace(
        _outcomes()[0], evidence_artifact_ids=("substituted-evidence",)
    )

    with pytest.raises(ProductionSensorBundleTerminalError, match="artifact accounting"):
        _assemble(channel_outcomes=(changed, *_outcomes()[1:]))
