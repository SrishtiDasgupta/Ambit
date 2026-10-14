from __future__ import annotations

import pytest

from src.ambit.experiment_readiness import evaluate_experiment_readiness
from src.ambit.schemas.experiment_readiness import (
    ExperimentReadinessArtifact,
    ExperimentReadinessAssessment,
    ExperimentReadinessDisposition,
    ExperimentReadinessGate,
    ExperimentReadinessGateDisposition,
    ExperimentReadinessInput,
    ExperimentReadinessValidationError,
)


def artifact(identifier: str) -> ExperimentReadinessArtifact:
    return ExperimentReadinessArtifact(
        artifact_id=identifier,
        schema_version=f"ambit.{identifier}/v0.1",
        sha256=(identifier[0] if identifier[0] in "abcdef" else "a") * 64,
    )


def assessment(
    gate: ExperimentReadinessGate,
    disposition: ExperimentReadinessGateDisposition = (
        ExperimentReadinessGateDisposition.PASS
    ),
) -> ExperimentReadinessAssessment:
    identifier = f"evidence-{gate.value}"
    return ExperimentReadinessAssessment(
        gate=gate,
        disposition=disposition,
        evidence_artifact_ids=(identifier,),
        blocker_codes=() if disposition is ExperimentReadinessGateDisposition.PASS else (
            f"{gate.value}-incomplete",
        ),
    )


def readiness_input(
    *,
    blocked_gate: ExperimentReadinessGate | None = None,
) -> ExperimentReadinessInput:
    assessments = tuple(
        assessment(
            gate,
            ExperimentReadinessGateDisposition.BLOCKED
            if gate is blocked_gate
            else ExperimentReadinessGateDisposition.PASS,
        )
        for gate in ExperimentReadinessGate
    )
    return ExperimentReadinessInput(
        epoch_id="experiment-epoch-20261014-001",
        compatibility_epoch="compatibility-sha256:" + "b" * 64,
        artifacts=tuple(
            ExperimentReadinessArtifact(
                artifact_id=f"evidence-{gate.value}",
                schema_version=f"ambit.readiness-{gate.value}/v0.1",
                sha256=f"{index:x}" * 64,
            )
            for index, gate in enumerate(ExperimentReadinessGate, start=1)
        ),
        assessments=assessments,
    )


def test_all_ten_evidence_bound_gates_are_experiment_ready() -> None:
    decision = evaluate_experiment_readiness(readiness_input())

    assert decision.disposition is ExperimentReadinessDisposition.EXPERIMENT_READY
    assert decision.passed_gates == tuple(ExperimentReadinessGate)
    assert decision.blocked_gates == ()
    assert decision.blocker_codes == ()


def test_one_blocked_gate_blocks_the_epoch_without_discarding_passes() -> None:
    decision = evaluate_experiment_readiness(
        readiness_input(blocked_gate=ExperimentReadinessGate.G9_INTERPRETATION)
    )

    assert decision.disposition is ExperimentReadinessDisposition.BLOCKED
    assert decision.blocked_gates == (ExperimentReadinessGate.G9_INTERPRETATION,)
    assert decision.blocker_codes == ("g9-interpretation-incomplete",)
    assert len(decision.passed_gates) == 9


def test_input_requires_each_gate_exactly_once() -> None:
    value = readiness_input()

    with pytest.raises(ExperimentReadinessValidationError, match="exactly once"):
        ExperimentReadinessInput(
            epoch_id=value.epoch_id,
            compatibility_epoch=value.compatibility_epoch,
            artifacts=value.artifacts,
            assessments=value.assessments[:-1],
        )


def test_pass_requires_evidence_and_blocked_requires_reason() -> None:
    with pytest.raises(ExperimentReadinessValidationError, match="evidence"):
        ExperimentReadinessAssessment(
            gate=ExperimentReadinessGate.G1_SEMANTICS,
            disposition=ExperimentReadinessGateDisposition.PASS,
            evidence_artifact_ids=(),
            blocker_codes=(),
        )

    with pytest.raises(ExperimentReadinessValidationError, match="blocker"):
        ExperimentReadinessAssessment(
            gate=ExperimentReadinessGate.G1_SEMANTICS,
            disposition=ExperimentReadinessGateDisposition.BLOCKED,
            evidence_artifact_ids=(),
            blocker_codes=(),
        )


def test_input_rejects_missing_and_unreferenced_artifacts() -> None:
    value = readiness_input()

    with pytest.raises(ExperimentReadinessValidationError, match="unknown artifact"):
        ExperimentReadinessInput(
            epoch_id=value.epoch_id,
            compatibility_epoch=value.compatibility_epoch,
            artifacts=value.artifacts[:-1],
            assessments=value.assessments,
        )

    with pytest.raises(ExperimentReadinessValidationError, match="unreferenced"):
        ExperimentReadinessInput(
            epoch_id=value.epoch_id,
            compatibility_epoch=value.compatibility_epoch,
            artifacts=value.artifacts + (artifact("extra-evidence"),),
            assessments=value.assessments,
        )

