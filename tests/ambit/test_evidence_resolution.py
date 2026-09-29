from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import datetime, timezone

import pytest

from src.ambit.evidence_resolution import (
    EvidenceResolutionError,
    resolve_record_evidence,
)
from src.ambit.identifiers import RawEvidenceReference
from src.ambit.schemas.canonical_records import CanonicalRecordEnvelope, RecordType
from src.ambit.schemas.operation_records import (
    CorrelationStatus,
    InitiatorReference,
    InitiatorType,
    Operation,
    OperationOutcome,
    OperationRecord,
    ResourceReference,
    ResourceType,
)
from src.ambit.schemas.run_artifacts import (
    CollectionStatus,
    ControllerKind,
    EvidenceArtifact,
    EvidenceManifest,
    EvidenceSourceRole,
    FrozenInput,
    RunPlan,
    VersionedReference,
)


RUN_ID = "6bc9c8d4-87b2-4bd4-b478-3dc89ef4cb92"
RECORD_ID = "record-sha256:" + "a" * 64
SHA_A = "a" * 64
SHA_B = "b" * 64
NOW = datetime(2026, 9, 29, 10, 0, tzinfo=timezone.utc)


def ref(identifier: str, version: str = "0.1") -> VersionedReference:
    return VersionedReference(identifier, version)


def plan(
    *,
    run_id: str = RUN_ID,
    component_versions: tuple[VersionedReference, ...] = (
        VersionedReference("operation-normalizer", "0.1"),
    ),
) -> RunPlan:
    return RunPlan(
        run_id=run_id,
        run_label="pilot-csv-summary_direct_repeat-001",
        created_at_utc=NOW,
        task=ref("pilot-csv-summary"),
        contract=ref("pilot-contract"),
        result_validator=ref("pilot-validator"),
        controller_kind=ControllerKind.DETERMINISTIC,
        decision_policy=ref("direct-controller"),
        runtime_profile=ref("apptainer-default"),
        inputs=(FrozenInput("task_input", "input/input.csv", SHA_A),),
        component_versions=component_versions,
        experimental_repeat=1,
    )


def artifact(
    artifact_id: str,
    source: EvidenceSourceRole,
    *,
    status: CollectionStatus = CollectionStatus.COLLECTED,
) -> EvidenceArtifact:
    return EvidenceArtifact(
        artifact_id=artifact_id,
        source=source,
        relative_path=f"raw/{artifact_id}.jsonl",
        collection_status=status,
        size_bytes=12 if status is CollectionStatus.COLLECTED else None,
        sha256=SHA_B if status is CollectionStatus.COLLECTED else None,
        error_code="read-failed" if status is CollectionStatus.ERROR else None,
    )


def manifest(
    *,
    run_id: str = RUN_ID,
    artifacts: tuple[EvidenceArtifact, ...] = (
        EvidenceArtifact(
            artifact_id="slurm-records",
            source=EvidenceSourceRole.SCHEDULER,
            relative_path="raw/slurm-records.jsonl",
            collection_status=CollectionStatus.COLLECTED,
            size_bytes=12,
            sha256=SHA_B,
        ),
    ),
) -> EvidenceManifest:
    return EvidenceManifest(
        run_id=run_id,
        sealed_at_utc=NOW,
        artifacts=artifacts,
        collector_versions=(ref("slurm-collector"),),
    )


def operation_record(
    *,
    run_id: str = RUN_ID,
    producer_id: str = "operation-normalizer",
    producer_version: str = "0.1",
    evidence: tuple[RawEvidenceReference, ...] = (
        RawEvidenceReference("slurm-records", "line:4"),
    ),
) -> OperationRecord:
    return OperationRecord(
        envelope=CanonicalRecordEnvelope(
            schema_version="ambit.operation/v0.1",
            record_type=RecordType.OPERATION,
            record_id=RECORD_ID,
            run_id=run_id,
            producer_id=producer_id,
            producer_version=producer_version,
            raw_evidence_references=evidence,
        ),
        initiator=InitiatorReference(
            InitiatorType.CONTROLLER,
            "pid:901",
            "controller:C1",
        ),
        operation=Operation.SCHEDULER_QUERY,
        resource=ResourceReference(
            ResourceType.SLURM_JOB,
            "job:4182",
            "slurm-job:pilot-cluster:4182",
        ),
        outcome=OperationOutcome.SUCCEEDED,
        result_code=None,
        decision_source=None,
        correlation_status=CorrelationStatus.SINGLE_SOURCE,
    )


def test_resolves_exact_collected_artifact_and_registered_normalizer() -> None:
    result = resolve_record_evidence(operation_record(), plan(), manifest())

    assert result.record_id == RECORD_ID
    assert result.normalizer == ref("operation-normalizer")
    assert len(result.references) == 1
    resolved = result.references[0]
    assert resolved.raw_reference == RawEvidenceReference(
        "slurm-records", "line:4"
    )
    assert resolved.source_role is EvidenceSourceRole.SCHEDULER
    assert resolved.artifact_sha256 == SHA_B
    assert resolved.artifact_relative_path == "raw/slurm-records.jsonl"


def test_multiple_references_are_resolved_in_canonical_order() -> None:
    artifacts = (
        artifact("runtime-records", EvidenceSourceRole.CONTAINER_RUNTIME),
        artifact("slurm-records", EvidenceSourceRole.SCHEDULER),
    )
    record = operation_record(
        evidence=(
            RawEvidenceReference("runtime-records", "line:8"),
            RawEvidenceReference("slurm-records", "line:4"),
        )
    )

    result = resolve_record_evidence(
        record,
        plan(),
        manifest(artifacts=artifacts),
    )

    assert tuple(
        item.raw_reference.artifact_id for item in result.references
    ) == ("runtime-records", "slurm-records")


def test_missing_artifact_reference_is_rejected() -> None:
    record = operation_record(
        evidence=(RawEvidenceReference("not-in-manifest", "line:1"),)
    )

    with pytest.raises(EvidenceResolutionError, match="not in sealed manifest"):
        resolve_record_evidence(record, plan(), manifest())


@pytest.mark.parametrize(
    "status",
    [CollectionStatus.PARTIAL, CollectionStatus.MISSING, CollectionStatus.ERROR],
)
def test_non_collected_artifact_cannot_be_resolved_for_analysis(
    status: CollectionStatus,
) -> None:
    evidence = manifest(
        artifacts=(artifact("slurm-records", EvidenceSourceRole.SCHEDULER, status=status),)
    )

    with pytest.raises(EvidenceResolutionError, match="not collected"):
        resolve_record_evidence(operation_record(), plan(), evidence)


def test_unregistered_normalizer_is_rejected() -> None:
    record = operation_record(producer_id="unknown-normalizer")

    with pytest.raises(EvidenceResolutionError, match="not registered"):
        resolve_record_evidence(record, plan(), manifest())


def test_wrong_normalizer_version_is_rejected() -> None:
    record = operation_record(producer_version="0.2")

    with pytest.raises(EvidenceResolutionError, match="not registered"):
        resolve_record_evidence(record, plan(), manifest())


@pytest.mark.parametrize(
    ("plan_run_id", "manifest_run_id", "record_run_id"),
    [
        ("other-run", RUN_ID, RUN_ID),
        (RUN_ID, "other-run", RUN_ID),
        (RUN_ID, RUN_ID, "other-run"),
    ],
)
def test_all_run_identities_must_match(
    plan_run_id: str,
    manifest_run_id: str,
    record_run_id: str,
) -> None:
    with pytest.raises(EvidenceResolutionError, match="run_id"):
        resolve_record_evidence(
            operation_record(run_id=record_run_id),
            plan(run_id=plan_run_id),
            manifest(run_id=manifest_run_id),
        )


def test_resolution_contains_no_interpretation_fields() -> None:
    result = resolve_record_evidence(operation_record(), plan(), manifest())

    for field in ("authoritative", "certainty", "trace_quality", "decision"):
        assert not hasattr(result, field)


def test_resolution_result_is_immutable() -> None:
    result = resolve_record_evidence(operation_record(), plan(), manifest())

    with pytest.raises(FrozenInstanceError):
        result.record_id = "changed"  # type: ignore[misc]
