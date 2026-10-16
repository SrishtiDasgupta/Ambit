from __future__ import annotations

import hashlib
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.production_workload_release_coordinator import (
    ProductionPreconditionVerificationContext,
    ProductionWorkloadReleaseCoordinatorError,
    coordinate_production_workload_release,
)
from src.ambit.schemas.compatibility_manifest import (
    ChannelCompatibility,
    CompatibilityManifest,
    NodePlatformIdentity,
)
from src.ambit.schemas.production_channel_precondition import (
    PRODUCTION_CHANNEL_PRECONDITION_KIND_BY_CHANNEL,
    ProductionChannelPreconditionArtifact,
    ProductionChannelPreconditionReceipt,
)
from src.ambit.schemas.production_runtime_subject import (
    ProductionRuntimeSubject,
    derive_process_lifetime_identity,
)
from src.ambit.schemas.production_workload_barrier import (
    ProductionWorkloadReady,
    derive_command_argv_sha256,
)
from src.ambit.schemas.run_artifacts import VersionedReference
from src.ambit.schemas.sensor_bundle import SensorChannel
from src.ambit.storage.json_compatibility_manifest import (
    encode_compatibility_manifest,
    write_compatibility_manifest,
)
from src.ambit.storage.json_production_runtime_subject import (
    production_runtime_subject_sha256,
)
from src.ambit.storage.json_production_workload_barrier import (
    read_production_workload_release,
    write_production_workload_ready,
)


NOW = datetime(2026, 10, 15, 13, 30, tzinfo=timezone.utc)
RUN_ID = "production-lifecycle-20261015-001"
COMMAND = ("/opt/ambit/workload", "--input", "/run/input.csv")


def manifest() -> CompatibilityManifest:
    return CompatibilityManifest(
        run_id="production-compatibility-20261014-001",
        created_at_utc=NOW,
        code_commit="a" * 40,
        cluster_name="white-lion",
        nodes=(
            NodePlatformIdentity(
                node_name="white-lion-node3",
                kernel_release="5.15.0-194-generic",
                boot_id="292742ba-1227-4ef5-972e-12856c2032cd",
                btf_sha256="b" * 64,
            ),
        ),
        slurm_version="25.05.3",
        apptainer_version="1.5.1",
        bundle=VersionedReference("ambit-common-hpc-sensor-bundle", "0.1"),
        sensor_bundle_plan_sha256="c" * 64,
        channels=tuple(
            ChannelCompatibility(
                channel=channel,
                producer=VersionedReference(f"producer-{channel.value}", "0.1"),
                implementation_sha256=f"{index + 1:x}" * 64,
                raw_schema=f"schema-{channel.value}/v0.1",
                configuration_sha256=f"{index + 8:x}" * 64,
                scope=VersionedReference(f"scope-{channel.value}", "0.1"),
                qualification_evidence_sha256=f"{index + 1:x}" * 64,
            )
            for index, channel in enumerate(SensorChannel)
        ),
        normalizers=(),
        graph_builder=VersionedReference("ambit-runtime-graph-builder", "0.1"),
        graph_builder_sha256="d" * 64,
        graph_schema="ambit.runtime-graph/v0.1",
        contract_evaluator=VersionedReference(
            "ambit-task-authority-evaluator", "0.1"
        ),
        contract_evaluator_sha256="e" * 64,
        contract_schema="ambit.task-authority-contract/v0.1",
    )


def subject() -> ProductionRuntimeSubject:
    boot_id = "292742ba-1227-4ef5-972e-12856c2032cd"
    return ProductionRuntimeSubject(
        run_id=RUN_ID,
        cluster_name="white-lion",
        job_id=14156,
        step_id="14156.0",
        node_name="white-lion-node3",
        boot_id=boot_id,
        pid=340001,
        tgid=340001,
        process_start_ticks=112600000,
        cgroup_path="/system.slice/slurmstepd.scope/job_14156/step_0/user/task_0",
        cgroup_id=115300,
        executable_sha256="f" * 64,
        process_lifetime_identity=derive_process_lifetime_identity(
            boot_id=boot_id,
            tgid=340001,
            process_start_ticks=112600000,
        ),
    )


def ready() -> ProductionWorkloadReady:
    return ProductionWorkloadReady(
        run_id=RUN_ID,
        nonce="1" * 64,
        created_at_utc=NOW,
        subject=subject(),
        sif_sha256="2" * 64,
        command_argv_sha256=derive_command_argv_sha256(COMMAND),
    )


class Verifier:
    def __init__(
        self,
        channel: SensorChannel,
        implementation_sha256: str,
        *,
        mutate: str | None = None,
    ) -> None:
        self.channel = channel
        self.implementation_sha256 = implementation_sha256
        self.mutate = mutate
        self.calls = 0

    def verify(
        self, context: ProductionPreconditionVerificationContext
    ) -> ProductionChannelPreconditionReceipt:
        self.calls += 1
        admitted = context.compatibility_manifest.channel_by_name[self.channel]
        artifact_path = (
            context.coordination_root
            / "live"
            / self.channel.value
            / "ready.json"
        )
        artifact_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        artifact_path.parent.chmod(0o700)
        payload = (
            b""
            if self.mutate == "empty"
            else (self.channel.value + "\n").encode("ascii")
        )
        artifact_path.write_bytes(payload)
        artifact_path.chmod(0o600)
        result = ProductionChannelPreconditionReceipt(
            run_id=context.ready.run_id,
            created_at_utc=NOW,
            channel=self.channel,
            kind=PRODUCTION_CHANNEL_PRECONDITION_KIND_BY_CHANNEL[self.channel],
            subject_sha256=context.subject_sha256,
            compatibility_epoch_id=(
                context.compatibility_manifest.compatibility_epoch_id
            ),
            compatibility_manifest_sha256=(
                context.compatibility_manifest_sha256
            ),
            channel_implementation_sha256=admitted.implementation_sha256,
            channel_configuration_sha256=admitted.configuration_sha256,
            qualification_evidence_sha256=(
                admitted.qualification_evidence_sha256
            ),
            verifier_implementation_sha256=self.implementation_sha256,
            artifacts=(
                ProductionChannelPreconditionArtifact(
                    artifact_id=f"{self.channel.value}-ready-evidence",
                    relative_path=f"live/{self.channel.value}/ready.json",
                    size_bytes=len(payload),
                    sha256=hashlib.sha256(payload).hexdigest(),
                ),
            ),
        )
        if self.mutate == "subject":
            return replace(result, subject_sha256="0" * 64)
        if self.mutate == "configuration":
            return replace(result, channel_configuration_sha256="0" * 64)
        if self.mutate == "artifact":
            return replace(
                result,
                artifacts=(replace(result.artifacts[0], sha256="0" * 64),),
            )
        return result


def verifiers(*, mutate_channel: SensorChannel | None = None, mutate: str | None = None):
    return tuple(
        Verifier(
            channel,
            f"{index + 1:x}" * 64,
            mutate=mutate if channel is mutate_channel else None,
        )
        for index, channel in enumerate(SensorChannel)
    )


def prepare(tmp_path: Path):
    root = tmp_path / "coordination"
    root.mkdir(mode=0o700)
    root.chmod(0o700)
    barrier = tmp_path / "barrier"
    barrier.mkdir(mode=0o700)
    barrier.chmod(0o700)
    write_production_workload_ready(root / "workload-ready.json", ready())
    compatibility = tmp_path / "compatibility-manifest.json"
    write_compatibility_manifest(compatibility, manifest())
    digest = hashlib.sha256(encode_compatibility_manifest(manifest())).hexdigest()
    return root, barrier, compatibility, digest


def test_coordinator_verifies_every_channel_then_publishes_exact_release(
    tmp_path: Path,
) -> None:
    root, barrier, compatibility, digest = prepare(tmp_path)
    channel_verifiers = verifiers()

    result = coordinate_production_workload_release(
        coordination_root=root,
        barrier_root=barrier,
        compatibility_manifest_path=compatibility,
        expected_compatibility_manifest_sha256=digest,
        command_argv=COMMAND,
        verifiers=channel_verifiers,
        expected_verifier_implementation_sha256=tuple(
            (item.channel, item.implementation_sha256)
            for item in channel_verifiers
        ),
        clock=lambda: NOW,
    )

    assert tuple(item.calls for item in channel_verifiers) == (1,) * 7
    assert result == read_production_workload_release(
        root / "workload-release.json"
    )
    assert (barrier / "workload-release.json").read_bytes() == (
        root / "workload-release.json"
    ).read_bytes()
    assert read_production_workload_release(
        barrier / "workload-release.json"
    ) == result
    assert tuple(item.channel for item in result.channel_preconditions) == tuple(
        SensorChannel
    )
    assert {path.name for path in (root / "preconditions").iterdir()} == {
        f"{channel.value}.json" for channel in SensorChannel
    }


def test_coordinator_rejects_missing_or_unpinned_verifier_before_release(
    tmp_path: Path,
) -> None:
    root, barrier, compatibility, digest = prepare(tmp_path)
    channel_verifiers = verifiers()

    with pytest.raises(
        ProductionWorkloadReleaseCoordinatorError,
        match="exactly one pinned verifier",
    ):
        coordinate_production_workload_release(
            coordination_root=root,
            barrier_root=barrier,
            compatibility_manifest_path=compatibility,
            expected_compatibility_manifest_sha256=digest,
            command_argv=COMMAND,
            verifiers=channel_verifiers[:-1],
            expected_verifier_implementation_sha256=tuple(
                (item.channel, item.implementation_sha256)
                for item in channel_verifiers
            ),
            clock=lambda: NOW,
        )
    assert not (root / "workload-release.json").exists()
    assert not (root / "preconditions").exists()


@pytest.mark.parametrize("mutation", ["subject", "configuration"])
def test_coordinator_rejects_a_receipt_outside_the_exact_runtime_and_epoch(
    tmp_path: Path,
    mutation: str,
) -> None:
    root, barrier, compatibility, digest = prepare(tmp_path)
    channel_verifiers = verifiers(
        mutate_channel=SensorChannel.NETWORK_SERVICE,
        mutate=mutation,
    )

    with pytest.raises(
        ProductionWorkloadReleaseCoordinatorError,
        match="network-service precondition disagrees",
    ):
        coordinate_production_workload_release(
            coordination_root=root,
            barrier_root=barrier,
            compatibility_manifest_path=compatibility,
            expected_compatibility_manifest_sha256=digest,
            command_argv=COMMAND,
            verifiers=channel_verifiers,
            expected_verifier_implementation_sha256=tuple(
                (item.channel, item.implementation_sha256)
                for item in channel_verifiers
            ),
            clock=lambda: NOW,
        )
    assert not (root / "workload-release.json").exists()
    assert not (root / "preconditions").exists()


def test_coordinator_rejects_manifest_or_command_substitution(tmp_path: Path) -> None:
    root, barrier, compatibility, digest = prepare(tmp_path)
    channel_verifiers = verifiers()
    common = dict(
        coordination_root=root,
        barrier_root=barrier,
        compatibility_manifest_path=compatibility,
        command_argv=COMMAND,
        verifiers=channel_verifiers,
        expected_verifier_implementation_sha256=tuple(
            (item.channel, item.implementation_sha256)
            for item in channel_verifiers
        ),
        clock=lambda: NOW,
    )

    with pytest.raises(
        ProductionWorkloadReleaseCoordinatorError,
        match="manifest digest disagrees",
    ):
        coordinate_production_workload_release(
            expected_compatibility_manifest_sha256="0" * 64,
            **common,
        )
    with pytest.raises(
        ProductionWorkloadReleaseCoordinatorError,
        match="command disagrees",
    ):
        coordinate_production_workload_release(
            expected_compatibility_manifest_sha256=digest,
            **{**common, "command_argv": ("/opt/ambit/other",)},
        )
    assert not (root / "workload-release.json").exists()


def test_coordinator_independently_rehashes_live_artifacts(tmp_path: Path) -> None:
    root, barrier, compatibility, digest = prepare(tmp_path)
    channel_verifiers = verifiers(
        mutate_channel=SensorChannel.NETWORK_SERVICE,
        mutate="artifact",
    )

    with pytest.raises(
        ProductionWorkloadReleaseCoordinatorError,
        match="network-service precondition artifact disagrees",
    ):
        coordinate_production_workload_release(
            coordination_root=root,
            barrier_root=barrier,
            compatibility_manifest_path=compatibility,
            expected_compatibility_manifest_sha256=digest,
            command_argv=COMMAND,
            verifiers=channel_verifiers,
            expected_verifier_implementation_sha256=tuple(
                (item.channel, item.implementation_sha256)
                for item in channel_verifiers
            ),
            clock=lambda: NOW,
        )
    assert not (root / "workload-release.json").exists()
    assert not (root / "preconditions").exists()


def test_coordinator_preserves_a_safe_verifier_failure_detail(tmp_path: Path) -> None:
    root, barrier, compatibility, digest = prepare(tmp_path)
    channel_verifiers = list(verifiers())

    class FailingVerifier(Verifier):
        def verify(
            self, context: ProductionPreconditionVerificationContext
        ) -> ProductionChannelPreconditionReceipt:
            raise ValueError("gate mount namespace is invalid")

    channel_verifiers[5] = FailingVerifier(
        SensorChannel.APPTAINER,
        "6" * 64,
    )
    pinned = tuple(channel_verifiers)

    with pytest.raises(
        ProductionWorkloadReleaseCoordinatorError,
        match=(
            "apptainer precondition verification failed: "
            "gate mount namespace is invalid"
        ),
    ):
        coordinate_production_workload_release(
            coordination_root=root,
            barrier_root=barrier,
            compatibility_manifest_path=compatibility,
            expected_compatibility_manifest_sha256=digest,
            command_argv=COMMAND,
            verifiers=pinned,
            expected_verifier_implementation_sha256=tuple(
                (item.channel, item.implementation_sha256) for item in pinned
            ),
            clock=lambda: NOW,
        )

    assert not (root / "workload-release.json").exists()
    assert not (root / "preconditions").exists()


def test_coordinator_rehashes_intentionally_empty_live_artifact(tmp_path: Path) -> None:
    root, barrier, compatibility, digest = prepare(tmp_path)
    channel_verifiers = verifiers(
        mutate_channel=SensorChannel.SLURM,
        mutate="empty",
    )

    result = coordinate_production_workload_release(
        coordination_root=root,
        barrier_root=barrier,
        compatibility_manifest_path=compatibility,
        expected_compatibility_manifest_sha256=digest,
        command_argv=COMMAND,
        verifiers=channel_verifiers,
        expected_verifier_implementation_sha256=tuple(
            (item.channel, item.implementation_sha256)
            for item in channel_verifiers
        ),
        clock=lambda: NOW,
    )

    assert result.channel_preconditions[4].channel is SensorChannel.SLURM


def test_coordinator_rejects_a_preexisting_exchange_release_before_verification(
    tmp_path: Path,
) -> None:
    root, barrier, compatibility, digest = prepare(tmp_path)
    channel_verifiers = verifiers()
    (barrier / "workload-release.json").write_bytes(b"substituted\n")
    (barrier / "workload-release.json").chmod(0o600)

    with pytest.raises(
        ProductionWorkloadReleaseCoordinatorError,
        match="exchange release already exists",
    ):
        coordinate_production_workload_release(
            coordination_root=root,
            barrier_root=barrier,
            compatibility_manifest_path=compatibility,
            expected_compatibility_manifest_sha256=digest,
            command_argv=COMMAND,
            verifiers=channel_verifiers,
            expected_verifier_implementation_sha256=tuple(
                (item.channel, item.implementation_sha256)
                for item in channel_verifiers
            ),
            clock=lambda: NOW,
        )

    assert tuple(item.calls for item in channel_verifiers) == (0,) * 7
    assert not (root / "workload-release.json").exists()

