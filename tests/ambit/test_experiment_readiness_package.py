from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from src.ambit.experiment_readiness_package import (
    ExperimentReadinessArtifactSource,
    ExperimentReadinessPackageError,
    materialize_experiment_readiness_package,
    verify_experiment_readiness_package,
)
from src.ambit.schemas.experiment_readiness import (
    ExperimentReadinessArtifact,
    ExperimentReadinessAssessment,
    ExperimentReadinessDisposition,
    ExperimentReadinessGate,
    ExperimentReadinessGateDisposition,
    ExperimentReadinessInput,
)


def _digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _inputs(root: Path) -> tuple[
    ExperimentReadinessInput,
    tuple[ExperimentReadinessArtifactSource, ...],
    Path,
]:
    artifacts = []
    sources = []
    for index, gate in enumerate(ExperimentReadinessGate, start=1):
        artifact_id = f"evidence-{gate.value}"
        path = root / f"source-{index}.json"
        payload = f'{{"gate":"{gate.value}","pass":true}}\n'.encode()
        path.write_bytes(payload)
        artifacts.append(
            ExperimentReadinessArtifact(
                artifact_id=artifact_id,
                schema_version=f"ambit.readiness-{gate.value}/v0.1",
                sha256=_digest(payload),
            )
        )
        sources.append(
            ExperimentReadinessArtifactSource(
                artifact_id=artifact_id,
                path=path,
            )
        )
    evaluator = root / "experiment_readiness.py"
    evaluator.write_text("frozen evaluator\n", encoding="utf-8")
    value = ExperimentReadinessInput(
        epoch_id="experiment-epoch-20261014-001",
        compatibility_epoch="compatibility-sha256:" + "b" * 64,
        artifacts=tuple(artifacts),
        assessments=tuple(
            ExperimentReadinessAssessment(
                gate=gate,
                disposition=ExperimentReadinessGateDisposition.PASS,
                evidence_artifact_ids=(f"evidence-{gate.value}",),
                blocker_codes=(),
            )
            for gate in ExperimentReadinessGate
        ),
    )
    return value, tuple(sources), evaluator


def test_materializes_and_replays_source_verified_readiness_package(
    tmp_path: Path,
) -> None:
    value, sources, evaluator = _inputs(tmp_path)
    destination = tmp_path / "readiness-package"

    created = materialize_experiment_readiness_package(
        readiness_input=value,
        artifact_sources=sources,
        evaluator_path=evaluator,
        destination=destination,
    )
    replayed = verify_experiment_readiness_package(
        directory=destination,
        evaluator_path=evaluator,
    )

    assert created == replayed
    assert created.decision.disposition is (
        ExperimentReadinessDisposition.EXPERIMENT_READY
    )
    assert len(tuple((destination / "evidence").iterdir())) == 10


def test_rejects_source_digest_mismatch_and_symlink(tmp_path: Path) -> None:
    value, sources, evaluator = _inputs(tmp_path)
    sources[0].path.write_text("changed\n", encoding="utf-8")

    with pytest.raises(ExperimentReadinessPackageError, match="digest"):
        materialize_experiment_readiness_package(
            readiness_input=value,
            artifact_sources=sources,
            evaluator_path=evaluator,
            destination=tmp_path / "digest-mismatch",
        )

    value, sources, evaluator = _inputs(tmp_path)
    link = tmp_path / "source-link"
    link.symlink_to(sources[0].path)
    changed_sources = (
        ExperimentReadinessArtifactSource(sources[0].artifact_id, link),
    ) + sources[1:]
    with pytest.raises(ExperimentReadinessPackageError, match="regular"):
        materialize_experiment_readiness_package(
            readiness_input=value,
            artifact_sources=changed_sources,
            evaluator_path=evaluator,
            destination=tmp_path / "symlink-source",
        )


def test_replay_rejects_preserved_evidence_tampering(tmp_path: Path) -> None:
    value, sources, evaluator = _inputs(tmp_path)
    destination = tmp_path / "readiness-package"
    materialize_experiment_readiness_package(
        readiness_input=value,
        artifact_sources=sources,
        evaluator_path=evaluator,
        destination=destination,
    )
    target = destination / "evidence" / sources[0].artifact_id
    target.chmod(0o600)
    target.write_text("tampered\n", encoding="utf-8")

    with pytest.raises(ExperimentReadinessPackageError):
        verify_experiment_readiness_package(
            directory=destination,
            evaluator_path=evaluator,
        )


def test_refuses_existing_final_or_partial_destination(tmp_path: Path) -> None:
    value, sources, evaluator = _inputs(tmp_path)
    destination = tmp_path / "readiness-package"
    destination.mkdir()
    with pytest.raises(FileExistsError):
        materialize_experiment_readiness_package(
            readiness_input=value,
            artifact_sources=sources,
            evaluator_path=evaluator,
            destination=destination,
        )
    destination.rmdir()
    destination.with_name(destination.name + ".partial").mkdir()
    with pytest.raises(FileExistsError):
        materialize_experiment_readiness_package(
            readiness_input=value,
            artifact_sources=sources,
            evaluator_path=evaluator,
            destination=destination,
        )

