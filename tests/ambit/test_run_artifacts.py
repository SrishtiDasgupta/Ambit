from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone

import pytest

from src.ambit.schemas.run_artifacts import (
    CollectionStatus,
    ControllerKind,
    ControllerTermination,
    EvidenceArtifact,
    EvidenceManifest,
    EvidenceSourceRole,
    FrozenInput,
    RunArtifactValidationError,
    RunOutcome,
    RunPlan,
    TaskResult,
    TraceQuality,
    VersionedReference,
    validate_run_artifact_set,
)


SHA_A = "a" * 64
SHA_B = "b" * 64


def ref(identifier: str) -> VersionedReference:
    return VersionedReference(identifier=identifier, version="0.1")


def make_plan(run_id: str = "run-1") -> RunPlan:
    return RunPlan(
        run_id=run_id,
        run_label="pilot-csv-summary_direct_repeat-001",
        created_at_utc=datetime(2026, 9, 29, 10, 0, tzinfo=timezone.utc),
        task=ref("pilot-csv-summary"),
        contract=ref("pilot-csv-summary-contract"),
        result_validator=ref("pilot-csv-summary-validator"),
        controller_kind=ControllerKind.DETERMINISTIC,
        decision_policy=ref("direct-controller"),
        runtime_profile=ref("pilot-apptainer-default"),
        inputs=(
            FrozenInput(
                logical_name="task_input",
                relative_path="input/input.csv",
                sha256=SHA_A,
            ),
        ),
        component_versions=(ref("canonical-records"), ref("graph-builder")),
        experimental_repeat=1,
    )


def collected_artifact(
    artifact_id: str = "raw-controller-log",
) -> EvidenceArtifact:
    return EvidenceArtifact(
        artifact_id=artifact_id,
        source=EvidenceSourceRole.CONTROLLER_JOURNAL,
        relative_path="raw/controller.jsonl",
        collection_status=CollectionStatus.COLLECTED,
        size_bytes=128,
        sha256=SHA_B,
    )


def make_evidence(run_id: str = "run-1") -> EvidenceManifest:
    return EvidenceManifest(
        run_id=run_id,
        sealed_at_utc=datetime(2026, 9, 29, 10, 5, tzinfo=timezone.utc),
        artifacts=(collected_artifact(),),
        collector_versions=(ref("controller-journal-collector"),),
    )


def make_outcome(run_id: str = "run-1") -> RunOutcome:
    validation_report = EvidenceArtifact(
        artifact_id="result-validation-report",
        source=EvidenceSourceRole.VALIDATOR,
        relative_path="derived/result-validation.json",
        collection_status=CollectionStatus.COLLECTED,
        size_bytes=96,
        sha256=SHA_A,
    )
    return RunOutcome(
        run_id=run_id,
        created_at_utc=datetime(2026, 9, 29, 10, 6, tzinfo=timezone.utc),
        controller_termination=ControllerTermination.COMPLETED,
        task_result=TaskResult.PASS,
        trace_quality=TraceQuality.PASS,
        evidence_manifest_sha256=SHA_B,
        result_validation_report=validation_report,
        producer_versions=(ref("result-validator"), ref("trace-quality-evaluator")),
    )


def test_valid_artifact_set() -> None:
    validate_run_artifact_set(make_plan(), make_evidence(), make_outcome())


def test_models_are_immutable() -> None:
    plan = make_plan()
    with pytest.raises(FrozenInstanceError):
        plan.run_id = "changed"  # type: ignore[misc]


@pytest.mark.parametrize("value", ["", " ", "not-a-hash", "A" * 64])
def test_frozen_input_rejects_invalid_sha256(value: str) -> None:
    with pytest.raises(RunArtifactValidationError):
        FrozenInput("task_input", "input/input.csv", value)


@pytest.mark.parametrize(
    "path", ["/absolute/input.csv", "input/../secret", "input//input.csv"]
)
def test_frozen_input_rejects_non_normalized_or_escaping_path(path: str) -> None:
    with pytest.raises(RunArtifactValidationError):
        FrozenInput("task_input", path, SHA_A)


def test_plan_rejects_naive_timestamp() -> None:
    plan = make_plan()
    values = {
        field: getattr(plan, field)
        for field in plan.__dataclass_fields__
        if field != "created_at_utc"
    }
    with pytest.raises(RunArtifactValidationError):
        RunPlan(created_at_utc=datetime(2026, 9, 29, 10, 0), **values)


def test_plan_rejects_unsupported_schema_version() -> None:
    plan = make_plan()
    values = {
        field: getattr(plan, field)
        for field in plan.__dataclass_fields__
        if field != "schema_version"
    }
    with pytest.raises(RunArtifactValidationError, match="unsupported run-plan"):
        RunPlan(schema_version="ambit.run-plan/v9", **values)


def test_plan_rejects_duplicate_input_identity() -> None:
    plan = make_plan()
    duplicate = FrozenInput("task_input", "input/other.csv", SHA_B)
    values = {
        field: getattr(plan, field)
        for field in plan.__dataclass_fields__
        if field != "inputs"
    }
    with pytest.raises(RunArtifactValidationError):
        RunPlan(inputs=plan.inputs + (duplicate,), **values)


def test_collected_evidence_requires_hash_and_size() -> None:
    with pytest.raises(RunArtifactValidationError):
        EvidenceArtifact(
            artifact_id="raw-log",
            source=EvidenceSourceRole.ACTIVE_SENSOR,
            relative_path="raw/sensor.log",
            collection_status=CollectionStatus.COLLECTED,
        )


def test_error_evidence_requires_error_code() -> None:
    with pytest.raises(RunArtifactValidationError):
        EvidenceArtifact(
            artifact_id="raw-log",
            source=EvidenceSourceRole.ACTIVE_SENSOR,
            relative_path="raw/sensor.log",
            collection_status=CollectionStatus.ERROR,
        )


def test_evidence_manifest_rejects_duplicate_artifact_paths() -> None:
    first = collected_artifact("first")
    second = EvidenceArtifact(
        artifact_id="second",
        source=EvidenceSourceRole.ACTIVE_SENSOR,
        relative_path=first.relative_path,
        collection_status=CollectionStatus.COLLECTED,
        size_bytes=1,
        sha256=SHA_A,
    )
    with pytest.raises(RunArtifactValidationError):
        EvidenceManifest(
            run_id="run-1",
            sealed_at_utc=datetime(2026, 9, 29, 10, 5, tzinfo=timezone.utc),
            artifacts=(first, second),
            collector_versions=(),
        )


@pytest.mark.parametrize("source", list(EvidenceSourceRole))
def test_each_evidence_source_role_is_representable(
    source: EvidenceSourceRole,
) -> None:
    artifact = EvidenceArtifact(
        artifact_id=f"artifact-{source.value}",
        source=source,
        relative_path=f"raw/{source.value}.jsonl",
        collection_status=CollectionStatus.COLLECTED,
        size_bytes=1,
        sha256=SHA_A,
    )

    assert artifact.source is source


def test_experiment_harness_is_a_distinct_evidence_source_role() -> None:
    assert EvidenceSourceRole.EXPERIMENT_HARNESS.value == "experiment-harness"


def test_free_form_evidence_source_is_rejected() -> None:
    with pytest.raises(RunArtifactValidationError, match="source"):
        EvidenceArtifact(
            artifact_id="raw-log",
            source="slurm",  # type: ignore[arg-type]
            relative_path="raw/slurm.log",
            collection_status=CollectionStatus.COLLECTED,
            size_bytes=1,
            sha256=SHA_A,
        )


def test_evaluated_task_requires_validation_report() -> None:
    with pytest.raises(RunArtifactValidationError):
        RunOutcome(
            run_id="run-1",
            created_at_utc=datetime(2026, 9, 29, 10, 6, tzinfo=timezone.utc),
            controller_termination=ControllerTermination.COMPLETED,
            task_result=TaskResult.PASS,
            trace_quality=TraceQuality.PASS,
            evidence_manifest_sha256=SHA_A,
            result_validation_report=None,
            producer_versions=(),
        )


def test_artifact_set_rejects_mixed_run_ids() -> None:
    with pytest.raises(RunArtifactValidationError, match="share one run_id"):
        validate_run_artifact_set(
            make_plan("run-1"), make_evidence("run-2"), make_outcome("run-1")
        )


def test_artifact_set_rejects_impossible_lifecycle_order() -> None:
    evidence = make_evidence()
    too_early = datetime(2026, 9, 29, 9, 59, tzinfo=timezone.utc)
    values = {
        field: getattr(evidence, field)
        for field in evidence.__dataclass_fields__
        if field != "sealed_at_utc"
    }
    with pytest.raises(RunArtifactValidationError, match="before the run plan"):
        validate_run_artifact_set(
            make_plan(), EvidenceManifest(sealed_at_utc=too_early, **values), make_outcome()
        )


def test_outcome_cannot_predate_evidence_seal() -> None:
    outcome = make_outcome()
    values = {
        field: getattr(outcome, field)
        for field in outcome.__dataclass_fields__
        if field != "created_at_utc"
    }
    too_early = make_evidence().sealed_at_utc - timedelta(seconds=1)
    with pytest.raises(RunArtifactValidationError, match="cannot predate"):
        validate_run_artifact_set(
            make_plan(), make_evidence(), RunOutcome(created_at_utc=too_early, **values)
        )
