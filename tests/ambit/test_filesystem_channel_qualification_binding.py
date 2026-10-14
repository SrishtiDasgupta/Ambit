from __future__ import annotations

import hashlib
import json
import zipfile
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.compatibility_manifest_materializer import (
    decode_channel_qualification_binding,
    encode_channel_qualification_binding,
)
from src.ambit.filesystem_channel_qualification_binding import (
    FILESYSTEM_CHANNEL_DRAIN_INTERVAL_MICROSECONDS_V01,
    FILESYSTEM_CHANNEL_RING_CAPACITY_BYTES_V01,
    FilesystemChannelImplementationSources,
    FilesystemChannelQualificationBindingError,
    FilesystemChannelValidatorSources,
    filesystem_channel_configuration_v01,
    materialize_filesystem_channel_qualification_binding,
)
from src.ambit.filesystem_channel_qualification_binding_cli import main
from src.ambit.filesystem_channel_bundle_adapter import (
    FILESYSTEM_CHANNEL_EVIDENCE_ARTIFACT_IDS_V01,
    FilesystemChannelBundleAdapterError,
    load_qualified_filesystem_channel,
)
from src.ambit.filesystem_sensor_qualification_campaign import (
    materialize_filesystem_qualification_campaign_outcome,
)
from src.ambit.pilot_filesystem_channel_plan import (
    PilotFilesystemChannelPlanError,
    build_pilot_filesystem_channel_plan,
    decode_pilot_filesystem_channel_plan,
    load_trusted_pilot_filesystem_channel_plan,
    pilot_filesystem_channel_plan_bytes,
    pilot_filesystem_channel_plan_sha256,
    write_pilot_filesystem_channel_plan,
)
from src.ambit.pilot_harness_deployment_plan import PilotHarnessArtifactRole
from src.ambit.schemas.filesystem_sensor_qualification import (
    FilesystemQualificationDisposition,
    FilesystemQualificationResult,
    build_filesystem_qualification_matrix,
)
from src.ambit.schemas.sensor_bundle import SensorChannel
from src.ambit.storage.json_filesystem_sensor_qualification import (
    write_filesystem_qualification_cell,
    write_filesystem_qualification_result,
)
from tests.ambit.test_pilot_harness_deployment_plan import plan as pilot_plan


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _deployment_with_harness(tmp_path: Path, implementation):
    harness = tmp_path / "harness.pyz"
    members = {
        "src/ambit/filesystem_sensor_abi.py": implementation.abi_decoder.read_bytes(),
        "src/ambit/filesystem_sensor_capture.py": implementation.capture_finalizer.read_bytes(),
        "src/ambit/storage/jsonl_filesystem_sensor_records.py": implementation.jsonl_codec.read_bytes(),
    }
    with zipfile.ZipFile(harness, "w") as archive:
        for name, payload in members.items():
            archive.writestr(name, payload)
    deployment = pilot_plan()
    artifacts = tuple(
        replace(item, sha256=_digest(harness))
        if item.role is PilotHarnessArtifactRole.HARNESS
        else item
        for item in deployment.artifacts
    )
    return replace(deployment, artifacts=artifacts), harness


def _components(root: Path):
    paths = {}
    for name in (
        "collector",
        "bpf-object",
        "abi-decoder",
        "capture-finalizer",
        "capture-materializer",
        "jsonl-codec",
        "outcome-codec",
        "record-schema",
        "runtime-coordinator",
        "runtime-linux",
        "campaign-verifier",
        "cell-validator",
        "qualification-codec",
        "qualification-schema",
    ):
        path = root / name
        path.write_bytes(f"component:{name}\n".encode("ascii"))
        paths[name] = path
    return (
        FilesystemChannelImplementationSources(
            collector=paths["collector"],
            bpf_object=paths["bpf-object"],
            abi_decoder=paths["abi-decoder"],
            capture_finalizer=paths["capture-finalizer"],
            capture_materializer=paths["capture-materializer"],
            jsonl_codec=paths["jsonl-codec"],
            outcome_codec=paths["outcome-codec"],
            record_schema=paths["record-schema"],
            runtime_coordinator=paths["runtime-coordinator"],
            runtime_linux=paths["runtime-linux"],
        ),
        FilesystemChannelValidatorSources(
            campaign_verifier=paths["campaign-verifier"],
            cell_validator=paths["cell-validator"],
            qualification_codec=paths["qualification-codec"],
            qualification_schema=paths["qualification-schema"],
        ),
    )


def _seal_cell(directory: Path) -> None:
    files = sorted(path for path in directory.iterdir() if path.is_file())
    (directory / "SHA256SUMS").write_text(
        "".join(f"{_digest(path)}  {path.name}\n" for path in files),
        encoding="ascii",
    )


def _seal_binding_package(directory: Path) -> None:
    files = sorted(
        path for path in directory.iterdir() if path.name != "SHA256SUMS"
    )
    (directory / "SHA256SUMS").write_text(
        "".join(f"{_digest(path)}  {path.name}\n" for path in files),
        encoding="ascii",
    )


def _campaign(
    root: Path,
    *,
    collector_sha256: str,
    bpf_object_sha256: str,
) -> None:
    campaign_id = "filesystem-sensor-qualification-20261009-004"
    node_name = "white-lion-node3"
    root.mkdir()
    for cell in build_filesystem_qualification_matrix():
        directory = root / cell.cell_id
        directory.mkdir()
        write_filesystem_qualification_cell(directory / "cell.json", cell)
        write_filesystem_qualification_result(
            directory / "qualification-result.json",
            FilesystemQualificationResult(
                cell_id=cell.cell_id,
                profile=cell.profile,
                disposition=FilesystemQualificationDisposition.PASS,
                observed_events=0,
                observed_tgids=0,
                observed_tids=0,
                terminal_status="stopped",
                failures=(),
            ),
        )
        (directory / "workload.stderr").write_bytes(b"")
        _seal_cell(directory)
    materialize_filesystem_qualification_campaign_outcome(
        campaign_root=root,
        campaign_id=campaign_id,
        node_name=node_name,
        destination=root / "campaign-outcome.json",
    )
    (root / "campaign-provenance.txt").write_text(
        "\n".join(
            (
                "schema=ambit.filesystem-qualification-campaign-provenance/v0.1",
                f"run_id={campaign_id}",
                f"node={node_name}",
                "cells=29",
                f"collector_sha256={collector_sha256}",
                f"bpf_object_sha256={bpf_object_sha256}",
                f"workload_sha256={'1' * 64}",
                f"cgroup_probe_sha256={'2' * 64}",
                f"bpftool_sha256={'3' * 64}",
                f"python_sha256={'4' * 64}",
            )
        )
        + "\n",
        encoding="ascii",
    )
    files = sorted(
        path
        for path in root.rglob("*")
        if path.is_file() and path.name != "SHA256SUMS"
    )
    (root / "SHA256SUMS").write_text(
        "".join(
            f"{_digest(path)}  ./{path.relative_to(root).as_posix()}\n"
            for path in files
        ),
        encoding="ascii",
    )


def _qualified_inputs(tmp_path: Path):
    source_root = tmp_path / "sources"
    source_root.mkdir()
    implementation, validator = _components(source_root)
    campaign = tmp_path / "campaign"
    _campaign(
        campaign,
        collector_sha256=_digest(implementation.collector),
        bpf_object_sha256=_digest(implementation.bpf_object),
    )
    return campaign, implementation, validator


def test_materializes_complete_source_bound_filesystem_channel_package(
    tmp_path: Path,
) -> None:
    campaign, implementation, validator = _qualified_inputs(tmp_path)
    destination = tmp_path / "binding"

    result = materialize_filesystem_channel_qualification_binding(
        campaign_root=campaign,
        implementation=implementation,
        validator=validator,
        destination=destination,
    )

    assert sorted(path.name for path in destination.iterdir()) == [
        "SHA256SUMS",
        "filesystem-channel-configuration.json",
        "filesystem-channel-implementation.json",
        "filesystem-channel-qualification-source.json",
        "filesystem-channel-qualification.json",
        "filesystem-channel-validator.json",
    ]
    binding = decode_channel_qualification_binding(
        result.qualification_binding_path.read_bytes()
    )
    assert binding == result.binding
    assert result.package_manifest_path == destination / "SHA256SUMS"
    assert binding.channel is SensorChannel.FILESYSTEM
    assert binding.qualification_run_id.endswith("20261009-004")
    assert binding.source_evidence_sha256 == _digest(result.source_evidence_path)
    source = json.loads(result.source_evidence_path.read_bytes())
    assert source["campaign_manifest_sha256"] == _digest(campaign / "SHA256SUMS")
    assert source["campaign_outcome_sha256"] == _digest(
        campaign / "campaign-outcome.json"
    )
    assert [item["cell_id"] for item in source["cell_manifests"]] == [
        item.cell_id for item in build_filesystem_qualification_matrix()
    ]
    assert all(
        item["sha256"] == _digest(campaign / item["cell_id"] / "SHA256SUMS")
        for item in source["cell_manifests"]
    )
    assert binding.qualified
    assert not binding.failure_codes
    implementation_value = json.loads(result.implementation_path.read_bytes())
    assert [item["role"] for item in implementation_value["components"]] == [
        "abi-decoder",
        "bpf-object",
        "capture-finalizer",
        "capture-materializer",
        "collector",
        "jsonl-codec",
        "outcome-codec",
        "record-schema",
        "runtime-coordinator",
        "runtime-linux",
    ]
    configuration = json.loads(filesystem_channel_configuration_v01())
    assert configuration["ring_capacity_bytes"] == (
        FILESYSTEM_CHANNEL_RING_CAPACITY_BYTES_V01
    )
    assert configuration["drain_interval_microseconds"] == (
        FILESYSTEM_CHANNEL_DRAIN_INTERVAL_MICROSECONDS_V01
    )
    assert configuration["scope_match"] == "target-and-descendants"
    assert not list(tmp_path.glob(".binding.*.partial"))


def test_refuses_campaign_bytes_changed_after_outer_seal(tmp_path: Path) -> None:
    campaign, implementation, validator = _qualified_inputs(tmp_path)
    target = campaign / "existing-success-r1" / "qualification-result.json"
    target.write_bytes(b"changed\n")

    with pytest.raises(
        FilesystemChannelQualificationBindingError,
        match="artifact digest disagrees",
    ):
        materialize_filesystem_channel_qualification_binding(
            campaign_root=campaign,
            implementation=implementation,
            validator=validator,
            destination=tmp_path / "binding",
        )
    assert not (tmp_path / "binding").exists()


def test_refuses_a_changed_per_cell_seal_even_though_outer_seal_excludes_it(
    tmp_path: Path,
) -> None:
    campaign, implementation, validator = _qualified_inputs(tmp_path)
    manifest = campaign / "existing-success-r1" / "SHA256SUMS"
    manifest.write_text(
        manifest.read_text(encoding="ascii").replace("0", "1", 1),
        encoding="ascii",
    )

    with pytest.raises(
        FilesystemChannelQualificationBindingError,
        match="semantic verification failed",
    ):
        materialize_filesystem_channel_qualification_binding(
            campaign_root=campaign,
            implementation=implementation,
            validator=validator,
            destination=tmp_path / "binding",
        )


def test_refuses_native_component_not_used_by_campaign(tmp_path: Path) -> None:
    campaign, implementation, validator = _qualified_inputs(tmp_path)
    implementation.collector.write_bytes(b"substituted collector\n")

    with pytest.raises(
        FilesystemChannelQualificationBindingError,
        match="collector does not match campaign provenance",
    ):
        materialize_filesystem_channel_qualification_binding(
            campaign_root=campaign,
            implementation=implementation,
            validator=validator,
            destination=tmp_path / "binding",
        )


def test_refuses_symlinked_component_and_existing_destination(tmp_path: Path) -> None:
    campaign, implementation, validator = _qualified_inputs(tmp_path)
    link = tmp_path / "collector-link"
    link.symlink_to(implementation.collector)
    substituted = FilesystemChannelImplementationSources(
        collector=link,
        bpf_object=implementation.bpf_object,
        abi_decoder=implementation.abi_decoder,
        capture_finalizer=implementation.capture_finalizer,
        capture_materializer=implementation.capture_materializer,
        jsonl_codec=implementation.jsonl_codec,
        outcome_codec=implementation.outcome_codec,
        record_schema=implementation.record_schema,
        runtime_coordinator=implementation.runtime_coordinator,
        runtime_linux=implementation.runtime_linux,
    )
    with pytest.raises(
        FilesystemChannelQualificationBindingError,
        match="readable regular file",
    ):
        materialize_filesystem_channel_qualification_binding(
            campaign_root=campaign,
            implementation=substituted,
            validator=validator,
            destination=tmp_path / "binding",
        )

    destination = tmp_path / "existing"
    destination.mkdir()
    with pytest.raises(FileExistsError):
        materialize_filesystem_channel_qualification_binding(
            campaign_root=campaign,
            implementation=implementation,
            validator=validator,
            destination=destination,
        )


def test_cli_publishes_the_same_bounded_package(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    campaign, implementation, validator = _qualified_inputs(tmp_path)
    destination = tmp_path / "binding"

    assert (
        main(
            [
                str(campaign),
                str(destination),
                "--collector",
                str(implementation.collector),
                "--bpf-object",
                str(implementation.bpf_object),
                "--abi-decoder",
                str(implementation.abi_decoder),
                "--capture-finalizer",
                str(implementation.capture_finalizer),
                "--capture-materializer",
                str(implementation.capture_materializer),
                "--jsonl-codec",
                str(implementation.jsonl_codec),
                "--outcome-codec",
                str(implementation.outcome_codec),
                "--record-schema",
                str(implementation.record_schema),
                "--runtime-coordinator",
                str(implementation.runtime_coordinator),
                "--runtime-linux",
                str(implementation.runtime_linux),
                "--campaign-verifier",
                str(validator.campaign_verifier),
                "--cell-validator",
                str(validator.cell_validator),
                "--qualification-schema",
                str(validator.qualification_schema),
                "--qualification-codec",
                str(validator.qualification_codec),
            ]
        )
        == 0
    )
    summary = json.loads(capsys.readouterr().out)
    assert summary["channel"] == "filesystem"
    assert summary["destination"] == str(destination)
    assert summary["qualification_run_id"].endswith("20261009-004")


def test_qualified_package_adapts_to_one_fixed_bundle_channel(tmp_path: Path) -> None:
    campaign, implementation, validator = _qualified_inputs(tmp_path)
    destination = tmp_path / "binding"
    result = materialize_filesystem_channel_qualification_binding(
        campaign_root=campaign,
        implementation=implementation,
        validator=validator,
        destination=destination,
    )

    adapted = load_qualified_filesystem_channel(binding_root=destination)

    assert adapted.plan.channel is SensorChannel.FILESYSTEM
    assert adapted.plan.evidence_artifact_ids == (
        FILESYSTEM_CHANNEL_EVIDENCE_ARTIFACT_IDS_V01
    )
    assert adapted.plan.collection_mode.value == "event-stream"
    assert adapted.plan.applicability.value == "always"
    assert adapted.materialization_source.implementation_path == (
        result.implementation_path
    )
    assert adapted.qualification_run_id.endswith("20261009-004")


def test_bundle_adapter_rejects_tampered_or_incomplete_package(tmp_path: Path) -> None:
    campaign, implementation, validator = _qualified_inputs(tmp_path)
    destination = tmp_path / "binding"
    materialize_filesystem_channel_qualification_binding(
        campaign_root=campaign,
        implementation=implementation,
        validator=validator,
        destination=destination,
    )
    configuration = destination / "filesystem-channel-configuration.json"
    configuration.write_bytes(b"{}\n")
    with pytest.raises(
        FilesystemChannelBundleAdapterError,
        match="package manifest disagrees",
    ):
        load_qualified_filesystem_channel(binding_root=destination)

    configuration.unlink()
    with pytest.raises(
        FilesystemChannelBundleAdapterError,
        match="incomplete or unsafe",
    ):
        load_qualified_filesystem_channel(binding_root=destination)


def test_bundle_adapter_rejects_a_resealed_source_with_changed_cell_identity(
    tmp_path: Path,
) -> None:
    campaign, implementation, validator = _qualified_inputs(tmp_path)
    destination = tmp_path / "binding"
    result = materialize_filesystem_channel_qualification_binding(
        campaign_root=campaign,
        implementation=implementation,
        validator=validator,
        destination=destination,
    )
    source_path = destination / "filesystem-channel-qualification-source.json"
    source = json.loads(source_path.read_bytes())
    source["cell_manifests"][0]["cell_id"] = "substituted-cell"
    source_path.write_text(
        json.dumps(source, sort_keys=True, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    changed_binding = replace(
        result.binding,
        source_evidence_sha256=_digest(source_path),
    )
    (destination / "filesystem-channel-qualification.json").write_bytes(
        encode_channel_qualification_binding(changed_binding)
    )
    _seal_binding_package(destination)

    with pytest.raises(
        FilesystemChannelBundleAdapterError,
        match="qualification source is invalid",
    ):
        load_qualified_filesystem_channel(binding_root=destination)


def test_admitted_channel_builds_one_source_bound_pilot_filesystem_plan(
    tmp_path: Path,
) -> None:
    campaign, implementation, validator = _qualified_inputs(tmp_path)
    binding = tmp_path / "binding"
    materialize_filesystem_channel_qualification_binding(
        campaign_root=campaign,
        implementation=implementation,
        validator=validator,
        destination=binding,
    )
    deployment, harness = _deployment_with_harness(tmp_path, implementation)

    value = build_pilot_filesystem_channel_plan(
        deployment,
        binding_root=binding,
        harness_source=harness,
        collector_source=implementation.collector,
        bpf_object_source=implementation.bpf_object,
    )

    assert value.qualification_run_id.endswith("20261009-004")
    assert value.collector_sha256 == _digest(implementation.collector)
    assert value.bpf_object_sha256 == _digest(implementation.bpf_object)
    assert value.collector_path == Path(
        "/var/lib/ambit/pilot/staging/ambit-pilot-001/"
        "ambit-filesystem-collector-v01"
    )
    assert value.raw_path == Path(
        "/var/lib/ambit/pilot/ambit-pilot-001/"
        "filesystem-collector/filesystem.raw"
    )
    assert value.ring_capacity_bytes == 262_144
    assert value.drain_interval_microseconds == 1_000
    assert value.scope_match == "target-and-descendants"
    destination = tmp_path / "pilot-filesystem-channel-plan.json"
    write_pilot_filesystem_channel_plan(destination, value)
    assert destination.read_bytes() == pilot_filesystem_channel_plan_bytes(value)
    assert decode_pilot_filesystem_channel_plan(destination.read_bytes()) == value
    assert pilot_filesystem_channel_plan_sha256(value) == _digest(destination)


def test_pilot_filesystem_plan_rejects_runtime_bytes_not_used_in_qualification(
    tmp_path: Path,
) -> None:
    campaign, implementation, validator = _qualified_inputs(tmp_path)
    binding = tmp_path / "binding"
    materialize_filesystem_channel_qualification_binding(
        campaign_root=campaign,
        implementation=implementation,
        validator=validator,
        destination=binding,
    )
    deployment, harness = _deployment_with_harness(tmp_path, implementation)
    replacement = tmp_path / "replacement-collector"
    replacement.write_bytes(b"different collector\n")

    with pytest.raises(
        PilotFilesystemChannelPlanError,
        match="collector source disagrees",
    ):
        build_pilot_filesystem_channel_plan(
            deployment,
            binding_root=binding,
            harness_source=harness,
            collector_source=replacement,
            bpf_object_source=implementation.bpf_object,
        )


def test_trusted_pilot_filesystem_plan_is_exactly_bound_to_deployment(
    tmp_path: Path,
) -> None:
    campaign, implementation, validator = _qualified_inputs(tmp_path)
    binding = tmp_path / "binding"
    materialize_filesystem_channel_qualification_binding(
        campaign_root=campaign,
        implementation=implementation,
        validator=validator,
        destination=binding,
    )
    deployment, harness = _deployment_with_harness(tmp_path, implementation)
    value = build_pilot_filesystem_channel_plan(
        deployment,
        binding_root=binding,
        harness_source=harness,
        collector_source=implementation.collector,
        bpf_object_source=implementation.bpf_object,
    )
    source = tmp_path / "pilot-filesystem-channel-plan.json"
    write_pilot_filesystem_channel_plan(source, value)
    source.chmod(0o400)

    assert load_trusted_pilot_filesystem_channel_plan(
        source,
        _digest(source),
        deployment,
    ) == value

    with pytest.raises(
        PilotFilesystemChannelPlanError,
        match="wrong digest",
    ):
        load_trusted_pilot_filesystem_channel_plan(source, "0" * 64, deployment)


def test_trusted_pilot_filesystem_plan_rejects_unsafe_mode(tmp_path: Path) -> None:
    source = tmp_path / "pilot-filesystem-channel-plan.json"
    source.write_bytes(b"{}\n")
    source.chmod(0o600)

    with pytest.raises(PilotFilesystemChannelPlanError, match="file is unsafe"):
        load_trusted_pilot_filesystem_channel_plan(
            source,
            _digest(source),
            pilot_plan(),
        )


def test_pilot_filesystem_plan_rejects_harness_runtime_not_used_in_qualification(
    tmp_path: Path,
) -> None:
    campaign, implementation, validator = _qualified_inputs(tmp_path)
    binding = tmp_path / "binding"
    materialize_filesystem_channel_qualification_binding(
        campaign_root=campaign,
        implementation=implementation,
        validator=validator,
        destination=binding,
    )
    deployment, _ = _deployment_with_harness(tmp_path, implementation)
    harness = tmp_path / "substituted-harness.pyz"
    with zipfile.ZipFile(harness, "w") as archive:
        archive.writestr(
            "src/ambit/filesystem_sensor_abi.py",
            b"substituted\n",
        )
        archive.writestr(
            "src/ambit/filesystem_sensor_capture.py",
            implementation.capture_finalizer.read_bytes(),
        )
        archive.writestr(
            "src/ambit/storage/jsonl_filesystem_sensor_records.py",
            implementation.jsonl_codec.read_bytes(),
        )
    artifacts = tuple(
        replace(item, sha256=_digest(harness))
        if item.role is PilotHarnessArtifactRole.HARNESS
        else item
        for item in deployment.artifacts
    )
    deployment = replace(deployment, artifacts=artifacts)

    with pytest.raises(
        PilotFilesystemChannelPlanError,
        match="harness abi-decoder disagrees",
    ):
        build_pilot_filesystem_channel_plan(
            deployment,
            binding_root=binding,
            harness_source=harness,
            collector_source=implementation.collector,
            bpf_object_source=implementation.bpf_object,
        )
