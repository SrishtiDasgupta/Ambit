from __future__ import annotations

import hashlib
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.experiment_readiness_package import (
    ExperimentReadinessArtifactSource,
    ExperimentReadinessPackageError,
    materialize_experiment_readiness_package,
    verify_experiment_readiness_package,
)
from src.ambit.experiment_readiness import evaluate_experiment_readiness
from src.ambit.schemas.experiment_readiness import (
    ExperimentReadinessArtifact,
    ExperimentReadinessAssessment,
    ExperimentReadinessDisposition,
    ExperimentReadinessGate,
    ExperimentReadinessGateDisposition,
    ExperimentReadinessInput,
)
from src.ambit.storage.json_experiment_readiness import (
    encode_experiment_readiness_decision,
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
    evaluator.write_bytes(
        (
            Path(__file__).resolve().parents[2]
            / "src/ambit/experiment_readiness.py"
        ).read_bytes()
    )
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


def test_rejects_source_digest_mismatch(tmp_path: Path) -> None:
    value, sources, evaluator = _inputs(tmp_path)
    sources[0].path.write_text("changed\n", encoding="utf-8")

    with pytest.raises(ExperimentReadinessPackageError, match="digest"):
        materialize_experiment_readiness_package(
            readiness_input=value,
            artifact_sources=sources,
            evaluator_path=evaluator,
            destination=tmp_path / "digest-mismatch",
        )


def test_rejects_claimed_evaluator_that_is_not_loaded_implementation(
    tmp_path: Path,
) -> None:
    value, sources, evaluator = _inputs(tmp_path)
    evaluator.write_bytes(b"not-the-loaded-readiness-evaluator\n")

    with pytest.raises(
        ExperimentReadinessPackageError, match="loaded implementation"
    ):
        materialize_experiment_readiness_package(
            readiness_input=value,
            artifact_sources=sources,
            evaluator_path=evaluator,
            destination=tmp_path / "identity-mismatch",
        )


def test_package_preserves_a_blocked_epoch_as_blocked(tmp_path: Path) -> None:
    value, sources, evaluator = _inputs(tmp_path)
    assessments = list(value.assessments)
    index = tuple(ExperimentReadinessGate).index(
        ExperimentReadinessGate.G9_INTERPRETATION
    )
    assessments[index] = replace(
        assessments[index],
        disposition=ExperimentReadinessGateDisposition.BLOCKED,
        blocker_codes=("production-normalization-incomplete",),
    )
    blocked = replace(value, assessments=tuple(assessments))
    destination = tmp_path / "blocked-readiness-package"

    result = materialize_experiment_readiness_package(
        readiness_input=blocked,
        artifact_sources=sources,
        evaluator_path=evaluator,
        destination=destination,
    )

    assert result.decision.disposition is ExperimentReadinessDisposition.BLOCKED
    assert result.decision.blocked_gates == (
        ExperimentReadinessGate.G9_INTERPRETATION,
    )
    assert verify_experiment_readiness_package(
        directory=destination,
        evaluator_path=evaluator,
    ) == result


def test_rejects_symlink_source(tmp_path: Path) -> None:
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


def test_replay_rejects_manifest_consistent_decision_substitution(
    tmp_path: Path,
) -> None:
    value, sources, evaluator = _inputs(tmp_path)
    destination = tmp_path / "readiness-package"
    materialize_experiment_readiness_package(
        readiness_input=value,
        artifact_sources=sources,
        evaluator_path=evaluator,
        destination=destination,
    )
    assessments = list(value.assessments)
    assessments[0] = replace(
        assessments[0],
        disposition=ExperimentReadinessGateDisposition.BLOCKED,
        blocker_codes=("invented-blocker",),
    )
    substituted = evaluate_experiment_readiness(
        replace(value, assessments=tuple(assessments))
    )
    decision_path = destination / "experiment-readiness-decision.json"
    decision_path.chmod(0o600)
    decision_path.write_bytes(encode_experiment_readiness_decision(substituted))
    names = (
        "experiment-readiness-decision.json",
        "experiment-readiness-input.json",
        "experiment-readiness-provenance.json",
    ) + tuple(f"evidence/{source.artifact_id}" for source in sources)
    manifest = "".join(
        f"{_digest((destination / name).read_bytes())}  {name}\n"
        for name in sorted(names)
    )
    manifest_path = destination / "SHA256SUMS"
    manifest_path.chmod(0o600)
    manifest_path.write_text(manifest, encoding="ascii")

    with pytest.raises(ExperimentReadinessPackageError, match="decision"):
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

