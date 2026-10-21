from __future__ import annotations

import hashlib
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

import src.ambit.production_sensor_bundle_package as package_module
from src.ambit.production_sensor_bundle_package import (
    PRODUCTION_SENSOR_BUNDLE_PUBLICATION_MILESTONES_V01,
    ProductionSensorBundlePackageError,
    ProductionSensorBundlePackageSources,
    materialize_production_sensor_bundle_package,
    inspect_production_sensor_bundle_publication,
    verify_production_sensor_bundle_package,
)
from src.ambit.schemas.sensor_bundle import SensorChannel
from src.ambit.storage.json_compatibility_manifest import (
    encode_compatibility_manifest,
)
from src.ambit.storage.json_production_workload_barrier import (
    encode_production_workload_ready,
    encode_production_workload_release,
)
from src.ambit.storage.json_sensor_bundle import (
    decode_sensor_channel_outcome,
    encode_sensor_bundle_plan,
    encode_sensor_channel_outcome,
)

from .test_production_sensor_bundle_terminal import (
    NOW,
    RUN_ID,
    _manifest,
    _outcomes,
    _plan,
    _ready,
    _release,
)


def _write(path: Path, payload: bytes) -> Path:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.write_bytes(payload)
    path.chmod(0o600)
    return path


def _sources(tmp_path: Path) -> ProductionSensorBundlePackageSources:
    plan = _plan()
    compatibility = _manifest(plan)
    ready = _ready()
    release = _release(ready, compatibility)
    controls = tmp_path / "controls-source"
    channels = tmp_path / "channel-sources"
    outcomes = {item.channel: item for item in _outcomes()}
    roots: list[tuple[SensorChannel, Path]] = []
    for channel in SensorChannel:
        root = channels / channel.value
        _write(root / "outcome.json", encode_sensor_channel_outcome(outcomes[channel]))
        _write(root / "semantic-marker", b"sealed\n")
        roots.append((channel, root))
    return ProductionSensorBundlePackageSources(
        plan_path=_write(controls / "sensor-bundle-plan.json", encode_sensor_bundle_plan(plan)),
        compatibility_manifest_path=_write(
            controls / "compatibility-manifest.json",
            encode_compatibility_manifest(compatibility),
        ),
        workload_ready_path=_write(
            controls / "workload-ready.json", encode_production_workload_ready(ready)
        ),
        workload_release_path=_write(
            controls / "workload-release.json",
            encode_production_workload_release(release),
        ),
        channel_directories=tuple(roots),
    )


def _fake_channel_verifier(channel: SensorChannel, root: Path):
    if (root / "semantic-marker").read_bytes() != b"sealed\n":
        raise ProductionSensorBundlePackageError("semantic replay failed")
    return RUN_ID, decode_sensor_channel_outcome((root / "outcome.json").read_bytes())


def test_package_copies_replays_and_qualifies_all_seven_sources(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        package_module, "_verify_channel_source", _fake_channel_verifier
    )
    destination = tmp_path / "production-bundle"

    created = materialize_production_sensor_bundle_package(
        destination=destination,
        run_id=RUN_ID,
        sources=_sources(tmp_path),
        finished_at_utc=NOW,
    )
    replayed = verify_production_sensor_bundle_package(destination)

    assert created == replayed
    assert created.terminal.qualification.qualified is True
    assert {path.name for path in (destination / "channels").iterdir()} == {
        channel.value for channel in SensorChannel
    }
    assert not tuple(destination.parent.glob(f".{destination.name}.*.partial"))


def test_package_reports_every_durable_publication_milestone_in_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        package_module, "_verify_channel_source", _fake_channel_verifier
    )
    destination = tmp_path / "production-bundle"
    observed: list[tuple[str, Path]] = []

    materialize_production_sensor_bundle_package(
        destination=destination,
        run_id=RUN_ID,
        sources=_sources(tmp_path),
        finished_at_utc=NOW,
        milestone_observer=lambda milestone, staging: observed.append(
            (milestone, staging)
        ),
    )

    assert tuple(item[0] for item in observed) == (
        PRODUCTION_SENSOR_BUNDLE_PUBLICATION_MILESTONES_V01
    )
    assert len({item[1] for item in observed}) == 1
    staging = observed[0][1]
    assert staging.parent == destination.parent
    assert staging.name.startswith(f".{destination.name}.")
    assert staging.name.endswith(".partial")


def test_milestone_observer_failure_retains_no_false_final_package(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        package_module, "_verify_channel_source", _fake_channel_verifier
    )
    destination = tmp_path / "production-bundle"

    def interrupt(milestone: str, staging: Path) -> None:
        del staging
        if milestone == "channels-copied":
            raise RuntimeError("qualification interruption")

    with pytest.raises(RuntimeError, match="qualification interruption"):
        materialize_production_sensor_bundle_package(
            destination=destination,
            run_id=RUN_ID,
            sources=_sources(tmp_path),
            finished_at_utc=NOW,
            milestone_observer=interrupt,
        )

    assert not destination.exists()
    assert not tuple(destination.parent.glob(f".{destination.name}.*.partial"))


@pytest.mark.parametrize(
    "milestone", PRODUCTION_SENSOR_BUNDLE_PUBLICATION_MILESTONES_V01
)
def test_read_only_publication_inspection_classifies_exact_durable_milestone(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    milestone: str,
) -> None:
    monkeypatch.setattr(
        package_module, "_verify_channel_source", _fake_channel_verifier
    )
    complete = tmp_path / "complete"
    materialize_production_sensor_bundle_package(
        destination=complete,
        run_id=RUN_ID,
        sources=_sources(tmp_path),
        finished_at_utc=NOW,
    )
    partial = tmp_path / f".{milestone}.source.partial"
    shutil.copytree(complete, partial)
    if milestone != "manifest-published":
        (partial / "SHA256SUMS").unlink()
    if milestone in {"controls-copied", "channels-copied"}:
        for name in (
            "bundle-outcome.json",
            "bundle-qualification.json",
            "package-provenance.json",
        ):
            (partial / name).unlink()
    if milestone == "controls-copied":
        shutil.rmtree(partial / "channels")
        (partial / "channels").mkdir(mode=0o700)
    before = package_module._tree_manifest(partial)

    inspected = inspect_production_sensor_bundle_publication(partial)

    assert inspected.milestone == milestone
    assert inspected.run_id == RUN_ID
    assert inspected.tree_sha256 == hashlib.sha256(before).hexdigest()
    assert package_module._tree_manifest(partial) == before


def test_publication_inspection_rejects_mixed_milestone_tree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        package_module, "_verify_channel_source", _fake_channel_verifier
    )
    complete = tmp_path / "complete"
    materialize_production_sensor_bundle_package(
        destination=complete,
        run_id=RUN_ID,
        sources=_sources(tmp_path),
        finished_at_utc=NOW,
    )
    partial = tmp_path / ".mixed.source.partial"
    shutil.copytree(complete, partial)
    (partial / "SHA256SUMS").unlink()
    (partial / "bundle-qualification.json").unlink()

    with pytest.raises(
        ProductionSensorBundlePackageError,
        match="publication milestone",
    ):
        inspect_production_sensor_bundle_publication(partial)


def test_package_rejects_semantic_substitution_even_with_resealed_outer_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        package_module, "_verify_channel_source", _fake_channel_verifier
    )
    destination = tmp_path / "production-bundle"
    materialize_production_sensor_bundle_package(
        destination=destination,
        run_id=RUN_ID,
        sources=_sources(tmp_path),
        finished_at_utc=NOW,
    )
    marker = destination / "channels" / "filesystem" / "semantic-marker"
    marker.write_bytes(b"substituted\n")
    (destination / "SHA256SUMS").write_bytes(package_module._manifest(destination))

    with pytest.raises(ProductionSensorBundlePackageError, match="semantic replay"):
        verify_production_sensor_bundle_package(destination)


def test_package_rejects_unsafe_source_without_publishing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        package_module, "_verify_channel_source", _fake_channel_verifier
    )
    sources = _sources(tmp_path)
    process = dict(sources.channel_directories)[SensorChannel.PROCESS_LIFECYCLE]
    (process / "unsafe").symlink_to(process / "semantic-marker")
    destination = tmp_path / "production-bundle"

    with pytest.raises(ProductionSensorBundlePackageError, match="unsafe"):
        materialize_production_sensor_bundle_package(
            destination=destination,
            run_id=RUN_ID,
            sources=sources,
            finished_at_utc=NOW,
        )
    assert not destination.exists()


def test_package_rejects_control_substitution_before_copy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        package_module, "_verify_channel_source", _fake_channel_verifier
    )
    sources = _sources(tmp_path)
    changed = sources.compatibility_manifest_path.read_bytes() + b"\n"
    sources.compatibility_manifest_path.write_bytes(changed)

    with pytest.raises(ProductionSensorBundlePackageError, match="control"):
        materialize_production_sensor_bundle_package(
            destination=tmp_path / "production-bundle",
            run_id=RUN_ID,
            sources=sources,
            finished_at_utc=NOW,
        )


def test_package_result_manifest_digest_is_the_published_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        package_module, "_verify_channel_source", _fake_channel_verifier
    )
    destination = tmp_path / "production-bundle"
    result = materialize_production_sensor_bundle_package(
        destination=destination,
        run_id=RUN_ID,
        sources=_sources(tmp_path),
        finished_at_utc=NOW,
    )

    assert result.manifest_sha256 == hashlib.sha256(
        (destination / "SHA256SUMS").read_bytes()
    ).hexdigest()


@pytest.mark.parametrize(
    ("channel", "verifier_name", "outcome_name", "nested_run_id"),
    (
        (SensorChannel.PROCESS_LIFECYCLE, "verify_process_channel_capture", "process-channel-outcome.json", False),
        (SensorChannel.FILESYSTEM, "verify_filesystem_channel_capture", "filesystem-channel-outcome.json", False),
        (SensorChannel.NETWORK_SERVICE, "verify_network_channel_capture", "network-channel-outcome.json", False),
        (SensorChannel.CREDENTIAL_CONTEXT, "verify_credential_context_capture", "credential-channel-outcome.json", True),
        (SensorChannel.SLURM, "verify_production_slurm_terminal_observer_package", "channel-outcome.json", False),
        (SensorChannel.APPTAINER, "verify_production_apptainer_capture", "apptainer-channel-outcome.json", False),
        (SensorChannel.DEVICE_ACCELERATOR, "verify_device_accelerator_capture", "device-channel-outcome.json", True),
    ),
)
def test_fixed_dispatch_replays_each_native_package_and_common_outcome(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    channel: SensorChannel,
    verifier_name: str,
    outcome_name: str,
    nested_run_id: bool,
) -> None:
    outcome = {item.channel: item for item in _outcomes()}[channel]
    root = tmp_path / channel.value
    _write(root / outcome_name, encode_sensor_channel_outcome(outcome))
    called = []
    result = (
        SimpleNamespace(snapshot=SimpleNamespace(run_id=RUN_ID))
        if nested_run_id
        else SimpleNamespace(run_id=RUN_ID)
    )
    monkeypatch.setattr(
        package_module,
        verifier_name,
        lambda path: called.append(path) or result,
    )

    assert package_module._verify_channel_source(channel, root) == (RUN_ID, outcome)
    assert called == [root]
