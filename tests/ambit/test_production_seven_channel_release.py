from __future__ import annotations

from pathlib import Path

import pytest

from src.ambit.production_apptainer_precondition import (
    ProductionApptainerPreconditionActivation,
)
from src.ambit.production_event_stream_precondition import (
    ProductionEventStreamActivation,
    ProductionEventStreamCollector,
)
from src.ambit.production_seven_channel_release import (
    ProductionSevenChannelPreconditionSet,
    ProductionSevenChannelReleaseError,
    build_production_channel_precondition_verifiers,
)
from src.ambit.production_slurm_precondition import (
    ProductionSlurmPreconditionActivation,
)
from src.ambit.production_snapshot_precondition import (
    ProductionSnapshotPreconditionActivation,
)
from src.ambit.schemas.sensor_bundle import SensorChannel


def event(channel: SensorChannel) -> ProductionEventStreamActivation:
    roles = {
        SensorChannel.PROCESS_LIFECYCLE: ("collector",),
        SensorChannel.FILESYSTEM: ("collector",),
        SensorChannel.NETWORK_SERVICE: (
            "socket-lifecycle-transfer-collector",
            "socket-connect-shutdown-collector",
            "dns-collector",
        ),
    }[channel]
    return ProductionEventStreamActivation(
        run_id="production-lifecycle-20261015-001",
        channel=channel,
        target_cgroup_path=Path("/sys/fs/cgroup/job_1/step_0"),
        target_cgroup_id=100,
        runtime_provenance_relative_path=f"controls/{channel.value}/runtime.json",
        implementation_manifest_relative_path=f"controls/{channel.value}/implementation.json",
        collectors=tuple(
            ProductionEventStreamCollector(role, index + 10, index + 20, "a" * 64)
            for index, role in enumerate(roles)
        ),
    )


def configuration(tmp_path: Path) -> ProductionSevenChannelPreconditionSet:
    apptainer = tmp_path / "apptainer"
    sif = tmp_path / "image.sif"
    return ProductionSevenChannelPreconditionSet(
        process=event(SensorChannel.PROCESS_LIFECYCLE),
        filesystem=event(SensorChannel.FILESYSTEM),
        network=event(SensorChannel.NETWORK_SERVICE),
        credential=ProductionSnapshotPreconditionActivation(
            channel=SensorChannel.CREDENTIAL_CONTEXT,
            capture_relative_path="captures/credential",
            configuration_relative_path="controls/credential/configuration.json",
            implementation_manifest_relative_path="controls/credential/implementation.json",
        ),
        slurm=ProductionSlurmPreconditionActivation(
            live_relative_path="live/slurm",
            configuration_relative_path="controls/slurm/configuration.json",
            implementation_manifest_relative_path="controls/slurm/implementation.json",
            scontrol_path=tmp_path / "scontrol",
            scontrol_sha256="b" * 64,
            collector_host="white-lion-node3",
            timeout_seconds=10,
        ),
        apptainer=ProductionApptainerPreconditionActivation(
            live_relative_path="live/apptainer",
            configuration_relative_path="controls/apptainer/configuration.json",
            implementation_manifest_relative_path="controls/apptainer/implementation.json",
            apptainer_path=apptainer,
            apptainer_sha256="c" * 64,
            sif_path=sif,
            sif_sha256="d" * 64,
            barrier_root=tmp_path / "barrier",
            gate_path=Path("/opt/ambit/bin/ambit-production-gate-v01"),
            gate_sha256="e" * 64,
            launcher_pid=30,
            launcher_process_start_ticks=40,
            launch_argv=(
                str(apptainer),
                "exec",
                str(sif),
                "/opt/ambit/bin/ambit-production-gate-v01",
                "--",
                "/opt/ambit/workload",
            ),
        ),
        device=ProductionSnapshotPreconditionActivation(
            channel=SensorChannel.DEVICE_ACCELERATOR,
            capture_relative_path="captures/device",
            configuration_relative_path="controls/device/configuration.json",
            implementation_manifest_relative_path="controls/device/implementation.json",
        ),
        verifier_implementation_sha256=tuple(
            (channel, f"{index + 1:x}" * 64)
            for index, channel in enumerate(SensorChannel)
        ),
    )


def test_builder_constructs_exact_frozen_channel_order(tmp_path: Path) -> None:
    configured = configuration(tmp_path)

    verifiers = build_production_channel_precondition_verifiers(configured)

    assert tuple(item.channel for item in verifiers) == tuple(SensorChannel)
    assert tuple(item.implementation_sha256 for item in verifiers) == tuple(
        digest for _, digest in configured.verifier_implementation_sha256
    )


def test_configuration_rejects_swapped_snapshot_channels(tmp_path: Path) -> None:
    configured = configuration(tmp_path)

    with pytest.raises(ProductionSevenChannelReleaseError, match="credential"):
        ProductionSevenChannelPreconditionSet(
            **{
                **configured.__dict__,
                "credential": configured.device,
            }
        )


def test_configuration_rejects_missing_or_reordered_pins(tmp_path: Path) -> None:
    configured = configuration(tmp_path)

    with pytest.raises(ProductionSevenChannelReleaseError, match="pins"):
        ProductionSevenChannelPreconditionSet(
            **{
                **configured.__dict__,
                "verifier_implementation_sha256": tuple(
                    reversed(configured.verifier_implementation_sha256)
                ),
            }
        )
