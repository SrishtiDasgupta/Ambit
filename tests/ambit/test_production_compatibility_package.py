from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path

import pytest

import src.ambit.production_compatibility_package_cli as compatibility_cli
from src.ambit.compatibility_manifest_materializer import (
    ChannelMaterializationSource,
    ChannelQualificationBinding,
    NormalizerMaterializationSource,
    write_channel_qualification_binding,
)
from src.ambit.production_compatibility_package import (
    ProductionCompatibilityContext,
    ProductionCompatibilityPackageError,
    materialize_production_compatibility_package,
    verify_production_compatibility_package,
)
from src.ambit.production_compatibility_package_cli import _parser
from src.ambit.production_sensor_bundle_admission import (
    AdmittedProductionChannel,
    assemble_production_sensor_bundle,
)
from src.ambit.schemas.compatibility_manifest import NodePlatformIdentity
from src.ambit.schemas.run_artifacts import VersionedReference
from src.ambit.schemas.sensor_bundle import (
    SensorApplicability,
    SensorChannel,
    SensorChannelPlan,
    SensorCollectionMode,
)
from src.ambit.storage.json_compatibility_manifest import (
    read_compatibility_manifest,
)
from src.ambit.storage.json_sensor_bundle import read_sensor_bundle_plan


NOW = datetime(2026, 10, 14, 15, tzinfo=timezone.utc)


def _digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _reference(identifier: str, version: str = "0.1") -> VersionedReference:
    return VersionedReference(identifier, version)


def _admitted(root: Path):
    channels = []
    for channel in SensorChannel:
        implementation = root / f"{channel.value}.implementation"
        validator = root / f"{channel.value}.validator"
        source_evidence = root / f"{channel.value}.source"
        binding = root / f"{channel.value}.binding.json"
        implementation.write_bytes(f"implementation:{channel.value}".encode())
        validator.write_bytes(f"validator:{channel.value}".encode())
        source_evidence.write_bytes(f"source:{channel.value}".encode())
        plan = SensorChannelPlan(
            channel=channel,
            producer=_reference(f"{channel.value}-producer"),
            configuration_sha256=_digest(f"configuration:{channel.value}".encode()),
            scope=_reference(f"{channel.value}-scope"),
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
        run_id = f"qualify-{channel.value}-001"
        write_channel_qualification_binding(
            binding,
            ChannelQualificationBinding(
                channel=channel,
                producer=plan.producer,
                implementation_sha256=_digest(implementation.read_bytes()),
                raw_schema=f"ambit.{channel.value}/v0.1",
                configuration_sha256=plan.configuration_sha256,
                scope=plan.scope,
                qualification_run_id=run_id,
                validator=_reference(f"{channel.value}-validator"),
                validator_implementation_sha256=_digest(validator.read_bytes()),
                source_evidence_sha256=_digest(source_evidence.read_bytes()),
                qualified=True,
                failure_codes=(),
            ),
        )
        channels.append(
            AdmittedProductionChannel(
                plan=plan,
                materialization_source=ChannelMaterializationSource(
                    channel=channel,
                    implementation_path=implementation,
                    qualification_binding_path=binding,
                    qualification_validator_path=validator,
                    qualification_source_path=source_evidence,
                ),
                qualification_run_id=run_id,
            )
        )
    return assemble_production_sensor_bundle(
        channels=tuple(channels),
        created_at_utc=NOW,
    )


def _context(root: Path) -> ProductionCompatibilityContext:
    normalizer = root / "normalizer.py"
    graph_builder = root / "graph-builder.py"
    normalizer.write_text("normalizer\n", encoding="utf-8")
    graph_builder.write_text("graph builder\n", encoding="utf-8")
    return ProductionCompatibilityContext(
        run_id="production-run-001",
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
        slurm_version="slurm 25.05.3",
        apptainer_version="1.5.1",
        normalizers=(
            NormalizerMaterializationSource(
                normalizer=_reference("ambit-operation-normalizer"),
                implementation_path=normalizer,
                source_schema="ambit.raw/v0.1",
                target_schema="ambit.operation/v0.2",
            ),
        ),
        graph_builder=_reference("ambit-job-graph-builder", "0.2"),
        graph_builder_path=graph_builder,
        graph_schema="ambit.job-graph/v0.2",
    )


def test_materializes_and_independently_replays_atomic_package(
    tmp_path: Path,
) -> None:
    admitted = _admitted(tmp_path)
    context = _context(tmp_path)
    destination = tmp_path / "compatibility-package"

    created = materialize_production_compatibility_package(
        admitted=admitted,
        context=context,
        destination=destination,
    )
    replayed = verify_production_compatibility_package(
        directory=destination,
        admitted=admitted,
        context=context,
    )

    assert created == replayed
    assert read_sensor_bundle_plan(destination / "sensor-bundle-plan.json") == (
        admitted.plan
    )
    assert read_compatibility_manifest(
        destination / "compatibility-manifest.json"
    ) == created.compatibility_manifest
    compatibility_digest = _digest(
        (destination / "compatibility-manifest.json").read_bytes()
    )
    plan_digest = _digest((destination / "sensor-bundle-plan.json").read_bytes())
    assert (destination / "SHA256SUMS").read_text().splitlines() == [
        f"{compatibility_digest}  compatibility-manifest.json",
        f"{plan_digest}  sensor-bundle-plan.json",
    ]


def test_refuses_existing_final_or_partial_destination(tmp_path: Path) -> None:
    admitted = _admitted(tmp_path)
    context = _context(tmp_path)
    destination = tmp_path / "compatibility-package"
    destination.mkdir()

    with pytest.raises(FileExistsError):
        materialize_production_compatibility_package(
            admitted=admitted,
            context=context,
            destination=destination,
        )

    destination.rmdir()
    destination.with_name(f"{destination.name}.partial").mkdir()
    with pytest.raises(FileExistsError):
        materialize_production_compatibility_package(
            admitted=admitted,
            context=context,
            destination=destination,
        )


def test_replay_rejects_manifest_consistent_control_tampering(tmp_path: Path) -> None:
    admitted = _admitted(tmp_path)
    context = _context(tmp_path)
    destination = tmp_path / "compatibility-package"
    materialize_production_compatibility_package(
        admitted=admitted,
        context=context,
        destination=destination,
    )
    plan_path = destination / "sensor-bundle-plan.json"
    plan_path.write_bytes(plan_path.read_bytes().replace(b"0.1", b"9.9", 1))
    compatibility_path = destination / "compatibility-manifest.json"
    (destination / "SHA256SUMS").write_text(
        f"{_digest(compatibility_path.read_bytes())}  compatibility-manifest.json\n"
        f"{_digest(plan_path.read_bytes())}  sensor-bundle-plan.json\n",
        encoding="ascii",
    )

    with pytest.raises(ProductionCompatibilityPackageError):
        verify_production_compatibility_package(
            directory=destination,
            admitted=admitted,
            context=context,
        )


def test_replay_rejects_changed_qualified_implementation(tmp_path: Path) -> None:
    admitted = _admitted(tmp_path)
    context = _context(tmp_path)
    destination = tmp_path / "compatibility-package"
    materialize_production_compatibility_package(
        admitted=admitted,
        context=context,
        destination=destination,
    )
    admitted.materialization_sources[0].implementation_path.write_bytes(b"changed")

    with pytest.raises(ProductionCompatibilityPackageError):
        verify_production_compatibility_package(
            directory=destination,
            admitted=admitted,
            context=context,
        )


def test_cli_requires_explicit_seven_bindings_and_interpretation_identity() -> None:
    actions = {action.dest: action for action in _parser()._actions}

    for name in (
        "process_binding",
        "filesystem_binding",
        "network_binding",
        "credential_binding",
        "slurm_binding",
        "apptainer_binding",
        "device_binding",
        "normalizer",
        "graph_builder_path",
        "graph_schema",
    ):
        assert actions[name].required

    assert actions["verify_existing"].default is False


def test_cli_verify_existing_replays_without_mutating_package(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    admitted = _admitted(tmp_path)
    context = _context(tmp_path)
    destination = tmp_path / "compatibility-package"
    materialize_production_compatibility_package(
        admitted=admitted,
        context=context,
        destination=destination,
    )
    before = {
        item.name: item.read_bytes()
        for item in destination.iterdir()
        if item.is_file()
    }
    monkeypatch.setattr(
        compatibility_cli,
        "load_qualified_production_sensor_bundle",
        lambda **_kwargs: admitted,
    )
    node = context.nodes[0]
    normalizer = context.normalizers[0]
    bindings = [str(tmp_path / f"binding-{index}") for index in range(7)]

    assert compatibility_cli.main(
        [
            str(destination),
            "--verify-existing",
            "--run-id",
            context.run_id,
            "--created-at",
            "2026-10-14T15:00:00Z",
            "--code-commit",
            context.code_commit,
            "--cluster-name",
            context.cluster_name,
            "--slurm-version",
            context.slurm_version,
            "--apptainer-version",
            context.apptainer_version,
            "--node",
            node.node_name,
            node.kernel_release,
            node.boot_id,
            node.btf_sha256,
            "--normalizer",
            normalizer.normalizer.identifier,
            normalizer.normalizer.version,
            str(normalizer.implementation_path),
            normalizer.source_schema,
            normalizer.target_schema,
            "--graph-builder-id",
            context.graph_builder.identifier,
            "--graph-builder-version",
            context.graph_builder.version,
            "--graph-builder-path",
            str(context.graph_builder_path),
            "--graph-schema",
            context.graph_schema,
            "--process-binding",
            bindings[0],
            "--filesystem-binding",
            bindings[1],
            "--network-binding",
            bindings[2],
            "--credential-binding",
            bindings[3],
            "--slurm-binding",
            bindings[4],
            "--apptainer-binding",
            bindings[5],
            "--device-binding",
            bindings[6],
        ]
    ) == 0
    assert {
        item.name: item.read_bytes()
        for item in destination.iterdir()
        if item.is_file()
    } == before
