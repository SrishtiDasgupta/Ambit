from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src.ambit.slurm_channel_bundle_adapter import (
    SlurmChannelBundleAdapterError,
    load_qualified_slurm_channel,
)
from src.ambit.slurm_channel_bundle_adapter_cli import main as verify_main
from src.ambit.slurm_channel_qualification_binding import (
    SlurmChannelImplementationSources,
    SlurmChannelQualificationBindingError,
    materialize_slurm_channel_qualification_binding,
)
from src.ambit.slurm_channel_qualification_binding_cli import main as bind_main
from src.ambit.schemas.sensor_bundle import (
    SensorChannel,
    SensorCollectionMode,
)
from src.ambit.schemas.slurm_reconciliation import SlurmReconciliationDisposition
from tests.ambit.test_slurm_channel_capture_run import _result, _write_source


def _inputs(tmp_path: Path) -> tuple[Path, SlurmChannelImplementationSources]:
    reconciliation = tmp_path / "reconciliation"
    _write_source(reconciliation, _result())
    sources = tmp_path / "sources"
    sources.mkdir()
    values: dict[str, Path] = {}
    for role in (
        "channel-adapter",
        "reconciliation-runner",
        "reconciliation-semantics",
        "reconciliation-artifact-schema",
        "reconciliation-schema",
        "reconciliation-report-schema",
        "normalized-snapshot-schema",
        "snapshot-schema",
        "reconciliation-codec",
        "outcome-schema",
        "outcome-codec",
    ):
        values[role] = sources / role
        values[role].write_text(f"component:{role}\n")
    return reconciliation, SlurmChannelImplementationSources(
        channel_adapter=values["channel-adapter"],
        reconciliation_runner=values["reconciliation-runner"],
        reconciliation_semantics=values["reconciliation-semantics"],
        reconciliation_artifact_schema=values["reconciliation-artifact-schema"],
        reconciliation_schema=values["reconciliation-schema"],
        reconciliation_report_schema=values["reconciliation-report-schema"],
        reconciliation_codec=values["reconciliation-codec"],
        normalized_snapshot_schema=values["normalized-snapshot-schema"],
        snapshot_schema=values["snapshot-schema"],
        outcome_schema=values["outcome-schema"],
        outcome_codec=values["outcome-codec"],
    )


def _reseal(root: Path) -> None:
    payloads = {
        path.name: path.read_bytes()
        for path in root.iterdir()
        if path.is_file() and path.name != "SHA256SUMS"
    }
    (root / "SHA256SUMS").write_text(
        "".join(
            f"{hashlib.sha256(payloads[name]).hexdigest()}  {name}\n"
            for name in sorted(payloads)
        )
    )


def test_materializes_and_loads_source_bound_slurm_channel(tmp_path: Path) -> None:
    reconciliation, implementation = _inputs(tmp_path)
    destination = tmp_path / "binding"

    result = materialize_slurm_channel_qualification_binding(
        reconciliation_root=reconciliation,
        implementation=implementation,
        destination=destination,
    )

    assert result.binding.channel is SensorChannel.SLURM
    assert result.binding.qualified
    source = json.loads(result.source_evidence_path.read_bytes())
    assert source["qualification_run_id"] == result.binding.qualification_run_id
    assert source["reconciliation_sha256"] == result.verified.result_sha256
    qualified = load_qualified_slurm_channel(binding_root=destination)
    assert qualified.plan.channel is SensorChannel.SLURM
    assert qualified.plan.collection_mode is SensorCollectionMode.SNAPSHOT_SEQUENCE
    assert qualified.qualification_run_id == result.binding.qualification_run_id


def test_binding_rejects_nonconsistent_reconciliation(tmp_path: Path) -> None:
    reconciliation, implementation = _inputs(tmp_path)
    for path in reconciliation.iterdir():
        path.unlink()
    reconciliation.rmdir()
    _write_source(
        reconciliation,
        _result(SlurmReconciliationDisposition.INCOMPLETE),
    )

    with pytest.raises(
        SlurmChannelQualificationBindingError,
        match="not a clean qualification source",
    ):
        materialize_slurm_channel_qualification_binding(
            reconciliation_root=reconciliation,
            implementation=implementation,
            destination=tmp_path / "binding",
        )


def test_binding_reports_reconciliation_replay_failure_detail(tmp_path: Path) -> None:
    reconciliation, implementation = _inputs(tmp_path)
    (reconciliation / "unexpected.txt").write_text("not indexed\n")

    with pytest.raises(
        SlurmChannelQualificationBindingError,
        match=(
            "Slurm reconciliation replay failed: "
            "Slurm reconciliation directory contains unindexed artifacts"
        ),
    ):
        materialize_slurm_channel_qualification_binding(
            reconciliation_root=reconciliation,
            implementation=implementation,
            destination=tmp_path / "binding",
        )


def test_loader_rejects_manifest_consistent_semantic_tampering(
    tmp_path: Path,
) -> None:
    reconciliation, implementation = _inputs(tmp_path)
    destination = tmp_path / "binding"
    materialize_slurm_channel_qualification_binding(
        reconciliation_root=reconciliation,
        implementation=implementation,
        destination=destination,
    )
    source_path = destination / "slurm-channel-qualification-source.json"
    source = json.loads(source_path.read_bytes())
    source["input_references"][0]["observation_sha256"] = "z" * 64
    source_path.write_text(
        json.dumps(source, sort_keys=True, separators=(",", ":")) + "\n"
    )
    _reseal(destination)

    with pytest.raises(SlurmChannelBundleAdapterError):
        load_qualified_slurm_channel(binding_root=destination)


def test_binding_rejects_source_symlink_and_destination_reuse(
    tmp_path: Path,
) -> None:
    reconciliation, implementation = _inputs(tmp_path)
    destination = tmp_path / "binding"
    materialize_slurm_channel_qualification_binding(
        reconciliation_root=reconciliation,
        implementation=implementation,
        destination=destination,
    )
    with pytest.raises(FileExistsError):
        materialize_slurm_channel_qualification_binding(
            reconciliation_root=reconciliation,
            implementation=implementation,
            destination=destination,
        )

    second = tmp_path / "second"
    second.mkdir()
    reconciliation, implementation = _inputs(second)
    implementation.channel_adapter.unlink()
    implementation.channel_adapter.symlink_to(implementation.outcome_codec)
    with pytest.raises(SlurmChannelQualificationBindingError):
        materialize_slurm_channel_qualification_binding(
            reconciliation_root=reconciliation,
            implementation=implementation,
            destination=tmp_path / "symlink-binding",
        )


def test_binding_and_verifier_clis(tmp_path: Path) -> None:
    reconciliation, implementation = _inputs(tmp_path)
    destination = tmp_path / "binding"
    arguments = [str(reconciliation), str(destination)]
    for option, path in (
        ("--channel-adapter", implementation.channel_adapter),
        ("--reconciliation-runner", implementation.reconciliation_runner),
        ("--reconciliation-semantics", implementation.reconciliation_semantics),
        (
            "--reconciliation-artifact-schema",
            implementation.reconciliation_artifact_schema,
        ),
        ("--reconciliation-schema", implementation.reconciliation_schema),
        (
            "--reconciliation-report-schema",
            implementation.reconciliation_report_schema,
        ),
        ("--normalized-snapshot-schema", implementation.normalized_snapshot_schema),
        ("--snapshot-schema", implementation.snapshot_schema),
        ("--reconciliation-codec", implementation.reconciliation_codec),
        ("--outcome-schema", implementation.outcome_schema),
        ("--outcome-codec", implementation.outcome_codec),
    ):
        arguments.extend((option, str(path)))

    assert bind_main(arguments) == 0
    assert verify_main([str(destination)]) == 0
