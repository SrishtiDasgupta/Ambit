from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

import src.ambit.production_negative_sensor_bundle_fault as fault_module
import src.ambit.production_sensor_bundle_package as bundle_module
from src.ambit.production_negative_sensor_bundle_fault import (
    ProductionNegativeSensorBundleFaultError,
    materialize_production_negative_sensor_bundle_fault,
    verify_production_negative_sensor_bundle_fault,
)
from src.ambit.production_sensor_bundle_package import (
    ProductionSensorBundlePackageError,
    materialize_production_sensor_bundle_package,
)
from src.ambit.schemas.production_negative_acceptance import (
    NegativeAcceptanceCell,
    NegativeAcceptanceOutcome,
    NegativeAcceptanceSource,
)
from src.ambit.schemas.sensor_bundle import SensorChannel
from src.ambit.storage.json_sensor_bundle import decode_sensor_channel_outcome

from .test_production_sensor_bundle_package import _sources
from .test_production_sensor_bundle_terminal import NOW, RUN_ID


_PROCESS_STREAM = b'{"record":"sealed"}\n'


def _paths() -> tuple[Path, Path]:
    return (
        Path(bundle_module.__file__).resolve(),
        Path(fault_module.__file__).resolve(),
    )


def _fake_channel_verifier(channel: SensorChannel, root: Path):
    marker = (
        root / "process.jsonl"
        if channel is SensorChannel.PROCESS_LIFECYCLE
        else root / "semantic-marker"
    )
    expected = (
        _PROCESS_STREAM
        if channel is SensorChannel.PROCESS_LIFECYCLE
        else b"sealed\n"
    )
    if marker.read_bytes() != expected:
        raise ProductionSensorBundlePackageError(
            f"{channel.value} semantic replay failed"
        )
    outcome = decode_sensor_channel_outcome(
        (root / "outcome.json").read_bytes()
    )
    return RUN_ID, outcome


def _baseline(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Path:
    monkeypatch.setattr(
        bundle_module,
        "_verify_channel_source",
        _fake_channel_verifier,
    )
    sources = _sources(tmp_path)
    process = dict(sources.channel_directories)[
        SensorChannel.PROCESS_LIFECYCLE
    ]
    (process / "process.jsonl").write_bytes(_PROCESS_STREAM)
    destination = tmp_path / "production-bundle"
    materialize_production_sensor_bundle_package(
        destination=destination,
        run_id=RUN_ID,
        sources=sources,
        finished_at_utc=NOW,
    )
    return destination


@pytest.mark.parametrize(
    (
        "cell",
        "outcome",
        "injected_path",
        "reason_code",
    ),
    (
        (
            NegativeAcceptanceCell.MISSING_EVIDENCE,
            NegativeAcceptanceOutcome.BLOCKED_MISSING_EVIDENCE,
            "controls/workload-release.json",
            "missing-required-bundle-control",
        ),
        (
            NegativeAcceptanceCell.MANIFEST_CONSISTENT_SUBSTITUTION,
            NegativeAcceptanceOutcome.SEMANTIC_REPLAY_REJECTED_SUBSTITUTION,
            "channels/process-lifecycle/process.jsonl",
            "process-channel-semantic-replay-rejected",
        ),
    ),
)
def test_materializes_and_replays_production_bundle_fault(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    cell: NegativeAcceptanceCell,
    outcome: NegativeAcceptanceOutcome,
    injected_path: str,
    reason_code: str,
) -> None:
    baseline = _baseline(tmp_path, monkeypatch)
    target_verifier, verifier = _paths()
    destination = tmp_path / cell.value

    created = materialize_production_negative_sensor_bundle_fault(
        cell=cell,
        baseline_package=baseline,
        target_verifier_path=target_verifier,
        verifier_path=verifier,
        destination=destination,
    )
    replayed = verify_production_negative_sensor_bundle_fault(
        directory=destination,
        target_verifier_path=target_verifier,
        verifier_path=verifier,
    )

    assert created == replayed
    assert created.verification.result.cell is cell
    assert created.verification.result.source is (
        NegativeAcceptanceSource.DISPOSABLE_COPY
    )
    assert created.verification.result.observed_outcome is outcome
    receipt = json.loads(created.verification.evidence_payload)
    assert receipt["target_schema"] == (
        "ambit.production-sensor-bundle-package-provenance/v0.1"
    )
    assert receipt["injected_path"] == injected_path
    assert receipt["outer_manifest_consistent"] is True
    assert receipt["rejection_reason_code"] == reason_code
    assert hashlib.sha256(created.verification.evidence_payload).hexdigest() == (
        created.verification.result.evidence_sha256
    )


def test_faults_only_disposable_copy_and_reseals_it(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    baseline = _baseline(tmp_path, monkeypatch)
    original_manifest = (baseline / "SHA256SUMS").read_bytes()
    original_release = (
        baseline / "controls" / "workload-release.json"
    ).read_bytes()
    target_verifier, verifier = _paths()
    destination = tmp_path / "n09"

    materialize_production_negative_sensor_bundle_fault(
        cell=NegativeAcceptanceCell.MISSING_EVIDENCE,
        baseline_package=baseline,
        target_verifier_path=target_verifier,
        verifier_path=verifier,
        destination=destination,
    )

    assert (baseline / "SHA256SUMS").read_bytes() == original_manifest
    assert (
        baseline / "controls" / "workload-release.json"
    ).read_bytes() == original_release
    faulted = destination / "faulted-package"
    assert not (faulted / "controls" / "workload-release.json").exists()
    assert (
        faulted / "SHA256SUMS"
    ).read_bytes() == bundle_module.compute_production_sensor_bundle_manifest(
        faulted
    )


def test_replay_rejects_changed_receipt(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    baseline = _baseline(tmp_path, monkeypatch)
    target_verifier, verifier = _paths()
    destination = tmp_path / "n10"
    materialize_production_negative_sensor_bundle_fault(
        cell=NegativeAcceptanceCell.MANIFEST_CONSISTENT_SUBSTITUTION,
        baseline_package=baseline,
        target_verifier_path=target_verifier,
        verifier_path=verifier,
        destination=destination,
    )
    target = destination / "negative-cell-evidence.json"
    target.chmod(0o600)
    target.write_bytes(target.read_bytes() + b"changed")

    with pytest.raises(ProductionNegativeSensorBundleFaultError):
        verify_production_negative_sensor_bundle_fault(
            directory=destination,
            target_verifier_path=target_verifier,
            verifier_path=verifier,
        )


def test_refuses_existing_final_or_partial_destination(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    baseline = _baseline(tmp_path, monkeypatch)
    target_verifier, verifier = _paths()
    destination = tmp_path / "n09"
    destination.mkdir()

    with pytest.raises(FileExistsError):
        materialize_production_negative_sensor_bundle_fault(
            cell=NegativeAcceptanceCell.MISSING_EVIDENCE,
            baseline_package=baseline,
            target_verifier_path=target_verifier,
            verifier_path=verifier,
            destination=destination,
        )
    destination.rmdir()
    destination.with_name(destination.name + ".partial").mkdir()
    with pytest.raises(FileExistsError):
        materialize_production_negative_sensor_bundle_fault(
            cell=NegativeAcceptanceCell.MISSING_EVIDENCE,
            baseline_package=baseline,
            target_verifier_path=target_verifier,
            verifier_path=verifier,
            destination=destination,
        )


def test_retains_partial_and_reports_unexpected_production_boundary(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    baseline = _baseline(tmp_path, monkeypatch)
    target_verifier, verifier = _paths()
    destination = tmp_path / "n09"
    original_verify = bundle_module.verify_production_sensor_bundle_package

    def reject_faulted(directory: Path):
        if not (directory / "controls" / "workload-release.json").exists():
            raise ProductionSensorBundlePackageError(
                "production boundary changed"
            )
        return original_verify(directory)

    monkeypatch.setattr(
        bundle_module,
        "verify_production_sensor_bundle_package",
        reject_faulted,
    )

    with pytest.raises(
        ProductionNegativeSensorBundleFaultError,
        match=(
            "sensor bundle failed at an unexpected boundary: "
            "production boundary changed"
        ),
    ):
        materialize_production_negative_sensor_bundle_fault(
            cell=NegativeAcceptanceCell.MISSING_EVIDENCE,
            baseline_package=baseline,
            target_verifier_path=target_verifier,
            verifier_path=verifier,
            destination=destination,
        )

    partial = destination.with_name(destination.name + ".partial")
    assert partial.is_dir()
    assert (partial / "baseline-package").is_dir()
    assert (partial / "faulted-package").is_dir()
    assert not destination.exists()
