from __future__ import annotations

import hashlib
import json
import os
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.production_event_stream_precondition import (
    ProductionEventStreamActivation,
    ProductionEventStreamCollector,
    ProductionEventStreamPreconditionError,
    ProductionEventStreamPreconditionVerifier,
    observe_linux_collector_process,
)
from src.ambit.production_workload_release_coordinator import (
    ProductionPreconditionVerificationContext,
)
from src.ambit.schemas.production_channel_precondition import (
    ProductionChannelPreconditionKind,
)
from src.ambit.schemas.sensor_bundle import SensorChannel
from src.ambit.storage.json_compatibility_manifest import (
    encode_compatibility_manifest,
)
from src.ambit.storage.json_production_runtime_subject import (
    production_runtime_subject_sha256,
)
from tests.ambit.test_production_workload_release_coordinator import (
    NOW,
    manifest,
    ready,
)


@pytest.mark.skipif(sys.platform != "linux", reason="requires Linux procfs")
def test_observes_live_collector_when_proc_stat_declares_zero_size() -> None:
    start_ticks, executable_sha256 = observe_linux_collector_process(os.getpid())

    assert start_ticks > 0
    assert len(executable_sha256) == 64


def canonical(value: object) -> bytes:
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode("utf-8")


def provenance(channel: SensorChannel, collector_sha256: str) -> bytes:
    roles = {
        SensorChannel.PROCESS_LIFECYCLE: ("collector",),
        SensorChannel.FILESYSTEM: ("collector",),
        SensorChannel.NETWORK_SERVICE: (
            "socket-lifecycle-transfer-collector",
            "socket-connect-shutdown-collector",
            "dns-collector",
        ),
    }[channel]
    document: dict[str, object] = {
        "schema_version": {
            SensorChannel.PROCESS_LIFECYCLE: (
                "ambit.process-channel-runtime-provenance/v0.1"
            ),
            SensorChannel.FILESYSTEM: (
                "ambit.filesystem-channel-runtime-provenance/v0.1"
            ),
            SensorChannel.NETWORK_SERVICE: (
                "ambit.network-channel-runtime-provenance/v0.1"
            ),
        }[channel],
        "run_id": ready().run_id,
        "scope": {
            "match": (
                "exact"
                if channel is SensorChannel.NETWORK_SERVICE
                else "target_and_descendants"
            ),
            "target_cgroup_id": ready().subject.cgroup_id,
            "target_cgroup_path": "/sys/fs/cgroup"
            + ready().subject.cgroup_path,
        },
        "inputs": [
            {
                "role": role,
                "path": f"/opt/ambit/{role}",
                "sha256": collector_sha256,
            }
            for role in roles
        ],
    }
    if channel is not SensorChannel.NETWORK_SERVICE:
        document["configuration"] = {}
    else:
        document["dns_subject"] = {}
    return canonical(document)


def implementation(
    channel: SensorChannel,
    collector_sha256: str,
) -> bytes:
    roles = {
        SensorChannel.PROCESS_LIFECYCLE: ("collector",),
        SensorChannel.FILESYSTEM: ("collector",),
        SensorChannel.NETWORK_SERVICE: (
            "lifecycle-collector",
            "connect-collector",
            "dns-collector",
        ),
    }[channel]
    return canonical(
        {
            "schema_version": f"test.{channel.value}-implementation/v0.1",
            "identity": {"identifier": channel.value, "version": "0.1"},
            "components": [
                {"role": role, "sha256": collector_sha256}
                for role in roles
            ],
        }
    )


def context(
    tmp_path: Path,
    channel: SensorChannel,
    implementation_payload: bytes,
) -> ProductionPreconditionVerificationContext:
    compatibility = manifest()
    compatibility = replace(
        compatibility,
        channels=tuple(
            replace(
                item,
                implementation_sha256=hashlib.sha256(
                    implementation_payload
                ).hexdigest(),
            )
            if item.channel is channel
            else item
            for item in compatibility.channels
        ),
    )
    return ProductionPreconditionVerificationContext(
        coordination_root=tmp_path,
        ready=ready(),
        subject_sha256=production_runtime_subject_sha256(ready().subject),
        compatibility_manifest=compatibility,
        compatibility_manifest_sha256=hashlib.sha256(
            encode_compatibility_manifest(compatibility)
        ).hexdigest(),
    )


@pytest.mark.parametrize(
    ("channel", "roles"),
    (
        (SensorChannel.PROCESS_LIFECYCLE, ("collector",)),
        (SensorChannel.FILESYSTEM, ("collector",)),
        (
            SensorChannel.NETWORK_SERVICE,
            (
                "socket-lifecycle-transfer-collector",
                "socket-connect-shutdown-collector",
                "dns-collector",
            ),
        ),
    ),
)
def test_event_stream_verifier_publishes_live_bound_receipt(
    tmp_path: Path,
    channel: SensorChannel,
    roles: tuple[str, ...],
) -> None:
    collector_sha256 = "a" * 64
    source = tmp_path / "runtime" / channel.value
    source.mkdir(parents=True)
    provenance_path = source / "runtime-provenance.json"
    provenance_path.write_bytes(provenance(channel, collector_sha256))
    implementation_payload = implementation(channel, collector_sha256)
    implementation_path = source / "implementation.json"
    implementation_path.write_bytes(implementation_payload)
    collectors = tuple(
        ProductionEventStreamCollector(
            role=role,
            pid=4000 + index,
            process_start_ticks=8000 + index,
            executable_sha256=collector_sha256,
        )
        for index, role in enumerate(roles)
    )
    observations = {
        item.pid: (item.process_start_ticks, item.executable_sha256)
        for item in collectors
    }
    activation = ProductionEventStreamActivation(
        run_id=ready().run_id,
        channel=channel,
        target_cgroup_path=Path("/sys/fs/cgroup")
        / ready().subject.cgroup_path.lstrip("/"),
        target_cgroup_id=ready().subject.cgroup_id,
        runtime_provenance_relative_path=(
            f"runtime/{channel.value}/runtime-provenance.json"
        ),
        implementation_manifest_relative_path=(
            f"runtime/{channel.value}/implementation.json"
        ),
        collectors=collectors,
    )
    verifier = ProductionEventStreamPreconditionVerifier(
        activation=activation,
        implementation_sha256="f" * 64,
        process_observer=lambda pid: observations[pid],
        cgroup_observer=lambda path: ready().subject.cgroup_id,
        clock=lambda: NOW,
    )

    receipt = verifier.verify(context(tmp_path, channel, implementation_payload))

    assert receipt.channel is channel
    assert receipt.kind is ProductionChannelPreconditionKind.EVENT_STREAM_READY
    assert receipt.verifier_implementation_sha256 == "f" * 64
    assert tuple(item.artifact_id for item in receipt.artifacts) == (
        f"{channel.value}-active",
        f"{channel.value}-implementation",
        f"{channel.value}-runtime-provenance",
    )
    assert (tmp_path / f"live/{channel.value}/active.json").is_file()


def test_event_stream_verifier_rejects_dead_or_reused_collector(
    tmp_path: Path,
) -> None:
    channel = SensorChannel.PROCESS_LIFECYCLE
    source = tmp_path / "runtime" / channel.value
    source.mkdir(parents=True)
    source.joinpath("runtime-provenance.json").write_bytes(
        provenance(channel, "a" * 64)
    )
    implementation_payload = implementation(channel, "a" * 64)
    source.joinpath("implementation.json").write_bytes(implementation_payload)
    activation = ProductionEventStreamActivation(
        run_id=ready().run_id,
        channel=channel,
        target_cgroup_path=Path("/sys/fs/cgroup")
        / ready().subject.cgroup_path.lstrip("/"),
        target_cgroup_id=ready().subject.cgroup_id,
        runtime_provenance_relative_path=(
            "runtime/process-lifecycle/runtime-provenance.json"
        ),
        implementation_manifest_relative_path=(
            "runtime/process-lifecycle/implementation.json"
        ),
        collectors=(
            ProductionEventStreamCollector(
                role="collector",
                pid=4000,
                process_start_ticks=8000,
                executable_sha256="a" * 64,
            ),
        ),
    )
    verifier = ProductionEventStreamPreconditionVerifier(
        activation=activation,
        implementation_sha256="f" * 64,
        process_observer=lambda pid: (8001, "a" * 64),
        cgroup_observer=lambda path: ready().subject.cgroup_id,
        clock=lambda: NOW,
    )

    with pytest.raises(
        ProductionEventStreamPreconditionError,
        match="collector identity disagrees",
    ):
        verifier.verify(context(tmp_path, channel, implementation_payload))
    assert not (tmp_path / "live").exists()


def test_event_stream_verifier_rejects_scope_or_provenance_substitution(
    tmp_path: Path,
) -> None:
    channel = SensorChannel.FILESYSTEM
    source = tmp_path / "runtime" / channel.value
    source.mkdir(parents=True)
    source.joinpath("runtime-provenance.json").write_bytes(
        provenance(channel, "b" * 64)
    )
    implementation_payload = implementation(channel, "a" * 64)
    source.joinpath("implementation.json").write_bytes(implementation_payload)
    activation = ProductionEventStreamActivation(
        run_id=ready().run_id,
        channel=channel,
        target_cgroup_path=Path("/sys/fs/cgroup")
        / ready().subject.cgroup_path.lstrip("/"),
        target_cgroup_id=ready().subject.cgroup_id,
        runtime_provenance_relative_path=(
            "runtime/filesystem/runtime-provenance.json"
        ),
        implementation_manifest_relative_path=(
            "runtime/filesystem/implementation.json"
        ),
        collectors=(
            ProductionEventStreamCollector(
                role="collector",
                pid=4000,
                process_start_ticks=8000,
                executable_sha256="a" * 64,
            ),
        ),
    )
    verifier = ProductionEventStreamPreconditionVerifier(
        activation=activation,
        implementation_sha256="f" * 64,
        process_observer=lambda pid: (8000, "a" * 64),
        cgroup_observer=lambda path: ready().subject.cgroup_id + 1,
        clock=lambda: NOW,
    )

    with pytest.raises(ProductionEventStreamPreconditionError):
        verifier.verify(context(tmp_path, channel, implementation_payload))
    assert not (tmp_path / "live").exists()


def test_event_stream_verifier_rejects_implementation_substitution(
    tmp_path: Path,
) -> None:
    channel = SensorChannel.PROCESS_LIFECYCLE
    source = tmp_path / "runtime" / channel.value
    source.mkdir(parents=True)
    source.joinpath("runtime-provenance.json").write_bytes(
        provenance(channel, "a" * 64)
    )
    admitted_implementation = implementation(channel, "a" * 64)
    source.joinpath("implementation.json").write_bytes(
        implementation(channel, "b" * 64)
    )
    activation = ProductionEventStreamActivation(
        run_id=ready().run_id,
        channel=channel,
        target_cgroup_path=Path("/sys/fs/cgroup")
        / ready().subject.cgroup_path.lstrip("/"),
        target_cgroup_id=ready().subject.cgroup_id,
        runtime_provenance_relative_path=(
            "runtime/process-lifecycle/runtime-provenance.json"
        ),
        implementation_manifest_relative_path=(
            "runtime/process-lifecycle/implementation.json"
        ),
        collectors=(
            ProductionEventStreamCollector(
                role="collector",
                pid=4000,
                process_start_ticks=8000,
                executable_sha256="a" * 64,
            ),
        ),
    )
    verifier = ProductionEventStreamPreconditionVerifier(
        activation=activation,
        implementation_sha256="f" * 64,
        process_observer=lambda pid: (8000, "a" * 64),
        cgroup_observer=lambda path: ready().subject.cgroup_id,
        clock=lambda: NOW,
    )

    with pytest.raises(
        ProductionEventStreamPreconditionError,
        match="implementation manifest disagrees with compatibility epoch",
    ):
        verifier.verify(context(tmp_path, channel, admitted_implementation))
    assert not (tmp_path / "live").exists()
