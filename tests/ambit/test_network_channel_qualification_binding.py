from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.ambit.compatibility_manifest_materializer import (
    decode_channel_qualification_binding,
)
from src.ambit.network_channel_qualification_binding import (
    NetworkChannelImplementationSources,
    NetworkChannelQualificationBindingError,
    NetworkChannelValidatorSources,
    materialize_network_channel_qualification_binding,
)
from src.ambit.network_channel_bundle_adapter import (
    NetworkChannelBundleAdapterError,
    load_qualified_network_channel,
)
from src.ambit.network_channel_bundle_adapter_cli import main as adapter_main
from src.ambit.schemas.sensor_bundle import SensorChannel


CLEAN_RUN_ID = "network-channel-production-qualification-20261014-003"
LIFECYCLE_RUN_ID = "network-channel-lifecycle-qualification-20261014-001"


def digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def source(path: Path, payload: bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)
    return path


def inputs(tmp_path: Path):  # type: ignore[no-untyped-def]
    build = tmp_path / "build"
    repo = tmp_path / "repo"
    native_names = {
        "lifecycle_collector": "ambit-network-lifecycle-transfer-collector-v01",
        "lifecycle_bpf": "network_socket_transfer_v03.bpf.o",
        "connect_collector": "ambit-network-connect-shutdown-collector-v01",
        "connect_bpf": "network_socket_shutdown_v03.bpf.o",
        "dns_collector": "ambit-network-dns-collector-v01",
        "dns_bpf": "network_dns_calibration_v01.bpf.o",
    }
    native = {
        field: source(build / name, f"{name}\n".encode())
        for field, name in native_names.items()
    }
    implementation_names = {
        "capture_finalizer": "src/ambit/network_channel_capture.py",
        "capture_materializer": "src/ambit/network_channel_capture_run.py",
        "runtime_coordinator": "src/ambit/network_channel_runtime.py",
        "runtime_linux": "src/ambit/network_channel_runtime_linux.py",
        "socket_decoder": "src/ambit/network_socket_operation_v03.py",
        "dns_decoder": "src/ambit/network_dns_calibration_capture.py",
        "dns_projector": "src/ambit/network_dns_packet_projection.py",
        "record_schema": "src/ambit/schemas/network_sensor_records.py",
        "jsonl_codec": "src/ambit/storage/jsonl_network_sensor_records.py",
        "outcome_codec": "src/ambit/storage/json_sensor_bundle.py",
    }
    validator_names = {
        "qualification_semantics": "src/ambit/network_channel_qualification.py",
        "qualification_verifier": "src/ambit/network_channel_qualification_verifier.py",
        "lifecycle_semantics": "src/ambit/network_channel_lifecycle_qualification.py",
        "lifecycle_campaign_verifier": "src/ambit/network_channel_lifecycle_campaign.py",
        "preservation_verifier": "src/ambit/network_channel_preservation.py",
    }
    implementation_source = {
        field: source(repo / name, f"{name}\n".encode())
        for field, name in implementation_names.items()
    }
    validator_source = {
        field: source(repo / name, f"{name}\n".encode())
        for field, name in validator_names.items()
    }
    clean = tmp_path / CLEAN_RUN_ID
    lifecycle = tmp_path / LIFECYCLE_RUN_ID
    clean_preservation = tmp_path / "clean-preservation"
    lifecycle_preservation = tmp_path / "lifecycle-preservation"
    for directory in (clean, lifecycle, clean_preservation, lifecycle_preservation):
        directory.mkdir()
    build_provenance = "schema=ambit.network-channel-production-build/v0.1\n" + "".join(
        f"{path.name}_sha256={digest(path.read_bytes())}\n" for path in native.values()
    )
    (clean / "build-provenance.txt").write_text(build_provenance, encoding="ascii")
    source_paths = {**implementation_source, **validator_source}
    runtime_manifest = "".join(
        f"{digest(path.read_bytes())}  {path.relative_to(repo)}\n"
        for path in sorted(source_paths.values())
    )
    (clean / "runtime-source-SHA256SUMS").write_text(runtime_manifest, encoding="ascii")
    (clean / "manifest.json").write_bytes(b"clean manifest\n")
    (clean / "SHA256SUMS").write_bytes(b"clean outer\n")
    (clean / "qualification-result.json").write_bytes(b"clean result\n")
    (lifecycle / "SHA256SUMS").write_bytes(b"lifecycle manifest\n")
    (lifecycle / "campaign-provenance.txt").write_bytes(b"lifecycle provenance\n")
    implementation = NetworkChannelImplementationSources(
        **native, **implementation_source
    )
    validator = NetworkChannelValidatorSources(**validator_source)
    return (
        clean,
        lifecycle,
        clean_preservation,
        lifecycle_preservation,
        implementation,
        validator,
    )


def verified(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "src.ambit.network_channel_qualification_binding.verify_network_channel_qualification",
        lambda root: SimpleNamespace(
            run_id=CLEAN_RUN_ID,
            event_count=5,
            manifest_sha256=digest(b"clean manifest\n"),
            result=SimpleNamespace(failures=()),
        ),
    )
    monkeypatch.setattr(
        "src.ambit.network_channel_qualification_binding.verify_network_channel_lifecycle_campaign",
        lambda root, run_id: SimpleNamespace(
            run_id=run_id,
            node_name="white-lion-node3",
            scenarios=(1, 2, 3, 4),
            manifest_sha256=digest(b"lifecycle manifest\n"),
        ),
    )

    def preservation(root: Path, kind: str, run_id: str):  # type: ignore[no-untyped-def]
        return SimpleNamespace(
            run_id=run_id,
            kind=kind,
            node_name="white-lion-node3",
            archive_sha256=("a" if kind == "clean" else "b") * 64,
            source_manifest_sha256=(
                digest(b"clean outer\n")
                if kind == "clean"
                else digest(b"lifecycle manifest\n")
            ),
            preservation_manifest_sha256=("e" if kind == "clean" else "f") * 64,
            archived_files=35 if kind == "clean" else 66,
        )

    monkeypatch.setattr(
        "src.ambit.network_channel_qualification_binding.verify_network_channel_preservation",
        preservation,
    )


def test_materializes_network_binding_from_clean_lifecycle_and_preservation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    verified(monkeypatch)
    clean, lifecycle, clean_p, lifecycle_p, implementation, validator = inputs(tmp_path)
    destination = tmp_path / "binding"

    result = materialize_network_channel_qualification_binding(
        clean_root=clean,
        lifecycle_root=lifecycle,
        clean_preservation_root=clean_p,
        lifecycle_preservation_root=lifecycle_p,
        lifecycle_run_id=LIFECYCLE_RUN_ID,
        implementation=implementation,
        validator=validator,
        destination=destination,
    )

    assert sorted(path.name for path in destination.iterdir()) == [
        "SHA256SUMS",
        "network-channel-configuration.json",
        "network-channel-implementation.json",
        "network-channel-qualification-source.json",
        "network-channel-qualification.json",
        "network-channel-validator.json",
    ]
    binding = decode_channel_qualification_binding(
        result.qualification_binding_path.read_bytes()
    )
    assert binding.channel is SensorChannel.NETWORK_SERVICE
    assert binding.qualification_run_id == CLEAN_RUN_ID
    assert binding.qualified and not binding.failure_codes
    qualification_source = json.loads(result.source_evidence_path.read_bytes())
    assert qualification_source["clean"]["run_id"] == CLEAN_RUN_ID
    assert qualification_source["clean"]["events"] == 5
    assert qualification_source["lifecycle"]["run_id"] == LIFECYCLE_RUN_ID
    assert qualification_source["lifecycle"]["scenarios"] == 4
    assert qualification_source["preservation"]["clean"]["archived_files"] == 35
    assert qualification_source["preservation"]["lifecycle"]["archived_files"] == 66
    adapted = load_qualified_network_channel(binding_root=destination)
    assert adapted.plan.channel is SensorChannel.NETWORK_SERVICE
    assert adapted.qualification_run_id == CLEAN_RUN_ID
    assert adapted.materialization_source.qualification_binding_path == (
        destination / "network-channel-qualification.json"
    )


def test_bundle_adapter_rejects_post_binding_tampering(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    verified(monkeypatch)
    clean, lifecycle, clean_p, lifecycle_p, implementation, validator = inputs(tmp_path)
    destination = tmp_path / "binding"
    materialize_network_channel_qualification_binding(
        clean_root=clean,
        lifecycle_root=lifecycle,
        clean_preservation_root=clean_p,
        lifecycle_preservation_root=lifecycle_p,
        lifecycle_run_id=LIFECYCLE_RUN_ID,
        implementation=implementation,
        validator=validator,
        destination=destination,
    )
    with (destination / "network-channel-configuration.json").open("ab") as stream:
        stream.write(b"x")

    with pytest.raises(NetworkChannelBundleAdapterError, match="manifest disagrees"):
        load_qualified_network_channel(binding_root=destination)


def test_bundle_adapter_cli_reports_the_derived_channel_plan(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    verified(monkeypatch)
    clean, lifecycle, clean_p, lifecycle_p, implementation, validator = inputs(tmp_path)
    destination = tmp_path / "binding"
    materialize_network_channel_qualification_binding(
        clean_root=clean,
        lifecycle_root=lifecycle,
        clean_preservation_root=clean_p,
        lifecycle_preservation_root=lifecycle_p,
        lifecycle_run_id=LIFECYCLE_RUN_ID,
        implementation=implementation,
        validator=validator,
        destination=destination,
    )

    assert adapter_main([str(destination)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["verification"] == "pass"
    assert result["channel"] == "network-service"
    assert result["qualification_run_id"] == CLEAN_RUN_ID


def test_rejects_native_artifact_not_named_by_build_provenance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    verified(monkeypatch)
    clean, lifecycle, clean_p, lifecycle_p, implementation, validator = inputs(tmp_path)
    implementation.dns_bpf.write_bytes(b"substituted\n")

    with pytest.raises(
        NetworkChannelQualificationBindingError, match="dns-bpf.*build provenance"
    ):
        materialize_network_channel_qualification_binding(
            clean_root=clean,
            lifecycle_root=lifecycle,
            clean_preservation_root=clean_p,
            lifecycle_preservation_root=lifecycle_p,
            lifecycle_run_id=LIFECYCLE_RUN_ID,
            implementation=implementation,
            validator=validator,
            destination=tmp_path / "binding",
        )


def test_rejects_validator_source_not_named_by_runtime_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    verified(monkeypatch)
    clean, lifecycle, clean_p, lifecycle_p, implementation, validator = inputs(tmp_path)
    validator.preservation_verifier.write_bytes(b"substituted\n")

    with pytest.raises(
        NetworkChannelQualificationBindingError,
        match="preservation-verifier.*runtime source manifest",
    ):
        materialize_network_channel_qualification_binding(
            clean_root=clean,
            lifecycle_root=lifecycle,
            clean_preservation_root=clean_p,
            lifecycle_preservation_root=lifecycle_p,
            lifecycle_run_id=LIFECYCLE_RUN_ID,
            implementation=implementation,
            validator=validator,
            destination=tmp_path / "binding",
        )


def test_rejects_mismatched_preservation_identity_and_existing_destination(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    verified(monkeypatch)
    clean, lifecycle, clean_p, lifecycle_p, implementation, validator = inputs(tmp_path)

    def wrong(root: Path, kind: str, run_id: str):  # type: ignore[no-untyped-def]
        return SimpleNamespace(
            run_id="wrong-run" if kind == "clean" else run_id,
            kind=kind,
            node_name="white-lion-node3",
            archive_sha256="a" * 64,
            source_manifest_sha256="b" * 64,
            preservation_manifest_sha256="c" * 64,
            archived_files=1,
        )

    monkeypatch.setattr(
        "src.ambit.network_channel_qualification_binding.verify_network_channel_preservation",
        wrong,
    )
    with pytest.raises(NetworkChannelQualificationBindingError, match="identity"):
        materialize_network_channel_qualification_binding(
            clean_root=clean,
            lifecycle_root=lifecycle,
            clean_preservation_root=clean_p,
            lifecycle_preservation_root=lifecycle_p,
            lifecycle_run_id=LIFECYCLE_RUN_ID,
            implementation=implementation,
            validator=validator,
            destination=tmp_path / "binding",
        )

    destination = tmp_path / "existing"
    destination.mkdir()
    with pytest.raises(FileExistsError):
        materialize_network_channel_qualification_binding(
            clean_root=clean,
            lifecycle_root=lifecycle,
            clean_preservation_root=clean_p,
            lifecycle_preservation_root=lifecycle_p,
            lifecycle_run_id=LIFECYCLE_RUN_ID,
            implementation=implementation,
            validator=validator,
            destination=destination,
        )
