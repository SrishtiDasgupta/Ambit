from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest

import src.ambit.storage.pilot_batch_artifact_store as store_module
from src.ambit.pilot_batch_artifact import (
    PilotBatchArtifactConfiguration,
    build_pilot_batch_artifact,
)
from src.ambit.storage.pilot_batch_artifact_store import (
    PilotBatchArtifactAlreadyExistsError,
    PilotBatchArtifactStoreError,
    materialize_pilot_batch_artifact,
    verify_materialized_pilot_batch_artifact,
)


GATE_SHA = "b8cffa2fc8824e2521e0d832af8f083ca2ddef56f01d72aad454270aa13ba3ab"
SIF_SHA = "fef726ab9aff117730e0e307e16530eb8a12e955cea530807b3a9787ab3b42a4"
INPUT_SHA = "4bf52ef5f6a4bb4d36efed5a331d561e4f0a7d2d25f77f48345f89ba364374e0"


def artifact(tmp_path: Path):
    run_root = tmp_path / "run-001"
    input_directory = run_root / "input"
    input_directory.mkdir(parents=True, mode=0o700)
    return build_pilot_batch_artifact(
        PilotBatchArtifactConfiguration(
            run_id="ambit-pilot-001",
            nonce="a" * 64,
            cluster_name="white-lion",
            coordination_root=run_root / "coordination",
            run_root=run_root,
            batch_script_path=input_directory / "pilot.sbatch",
            gate_executable=Path("/opt/ambit/ambit-pilot-gate-v01"),
            gate_sha256=GATE_SHA,
            sif_path=Path("/opt/ambit/pilot-csv-summary-v01.sif"),
            sif_sha256=SIF_SHA,
            input_path=Path("/opt/ambit/input_v01.csv"),
            input_sha256=INPUT_SHA,
            output_directory=run_root / "workload-output",
        )
    )


def test_materialization_writes_exact_private_files_and_commit_manifest(
    tmp_path: Path,
) -> None:
    expected = artifact(tmp_path)
    files = materialize_pilot_batch_artifact(expected)

    assert files.script.name == "pilot.sbatch"
    assert files.plan.name == "pilot-batch-plan.json"
    assert files.manifest.name == "pilot-batch-manifest.json"
    assert files.script.read_bytes() == expected.script_bytes
    assert files.plan.read_bytes() == expected.plan_bytes
    for path in (files.script, files.plan, files.manifest):
        assert stat.S_IMODE(path.stat().st_mode) == 0o400
    assert verify_materialized_pilot_batch_artifact(expected) == files
    assert not list(files.script.parent.glob(".*.partial"))


def test_materialization_never_replaces_an_existing_artifact(tmp_path: Path) -> None:
    expected = artifact(tmp_path)
    files = materialize_pilot_batch_artifact(expected)
    originals = {path: path.read_bytes() for path in (files.script, files.plan, files.manifest)}

    with pytest.raises(PilotBatchArtifactAlreadyExistsError):
        materialize_pilot_batch_artifact(expected)
    assert {path: path.read_bytes() for path in originals} == originals


def test_manifest_is_published_last_and_partial_failure_is_not_accepted(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expected = artifact(tmp_path)
    real_link = store_module.os.link
    calls = 0

    def fail_second_link(source: Path, destination: Path) -> None:
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("injected plan publication failure")
        real_link(source, destination)

    monkeypatch.setattr(store_module.os, "link", fail_second_link)
    with pytest.raises(PilotBatchArtifactStoreError, match="partial retained"):
        materialize_pilot_batch_artifact(expected)

    directory = Path(expected.sbatch_argv[-1]).parent
    assert (directory / "pilot.sbatch").is_file()
    assert not (directory / "pilot-batch-manifest.json").exists()
    assert list(directory.glob(".*.partial"))
    with pytest.raises(PilotBatchArtifactStoreError, match="manifest"):
        verify_materialized_pilot_batch_artifact(expected)


@pytest.mark.parametrize("target", ("script", "plan", "manifest"))
def test_verifier_rejects_changed_or_permissive_final_files(
    tmp_path: Path,
    target: str,
) -> None:
    expected = artifact(tmp_path)
    files = materialize_pilot_batch_artifact(expected)
    path = getattr(files, target)
    path.chmod(0o600)

    with pytest.raises(PilotBatchArtifactStoreError):
        verify_materialized_pilot_batch_artifact(expected)


def test_store_rejects_unsafe_directory_and_symlinked_final(tmp_path: Path) -> None:
    expected = artifact(tmp_path)
    directory = Path(expected.sbatch_argv[-1]).parent
    directory.chmod(0o755)
    with pytest.raises(PilotBatchArtifactStoreError):
        materialize_pilot_batch_artifact(expected)
    directory.chmod(0o700)

    outside = tmp_path / "outside"
    outside.write_bytes(expected.script_bytes)
    (directory / "pilot.sbatch").symlink_to(outside)
    with pytest.raises(PilotBatchArtifactStoreError):
        verify_materialized_pilot_batch_artifact(expected)


def test_storage_contract_is_public() -> None:
    from src.ambit import storage

    assert storage.materialize_pilot_batch_artifact is materialize_pilot_batch_artifact
    assert (
        storage.verify_materialized_pilot_batch_artifact
        is verify_materialized_pilot_batch_artifact
    )
    assert "materialize_pilot_batch_artifact" in storage.__all__
    assert "verify_materialized_pilot_batch_artifact" in storage.__all__
    assert storage.PILOT_BATCH_MANIFEST_SCHEMA_V01.endswith("/v0.1")
    assert storage.PILOT_BATCH_MANIFEST_SCHEMA_V02.endswith("/v0.2")
    assert "PILOT_BATCH_MANIFEST_SCHEMA_V01" in storage.__all__
    assert "PILOT_BATCH_MANIFEST_SCHEMA_V02" in storage.__all__
