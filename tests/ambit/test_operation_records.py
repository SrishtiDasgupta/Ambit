from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

from src.ambit.identifiers import RawEvidenceReference
from src.ambit.schemas.canonical_records import (
    CanonicalRecordEnvelope,
    RecordType,
)
from src.ambit.schemas.operation_records import (
    CorrelationStatus,
    DecisionSource,
    DecisionSourceType,
    InitiatorReference,
    InitiatorType,
    Operation,
    OperationOutcome,
    OperationRecord,
    OperationRecordValidationError,
    ResourceReference,
    ResourceType,
)


RECORD_ID = "record-sha256:" + "a" * 64


def evidence(locator: str = "line:1") -> RawEvidenceReference:
    return RawEvidenceReference("controller", locator)


def envelope(
    *,
    record_type: RecordType = RecordType.OPERATION,
    schema_version: str = "ambit.operation/v0.1",
    raw_evidence: tuple[RawEvidenceReference, ...] = (evidence(),),
) -> CanonicalRecordEnvelope:
    return CanonicalRecordEnvelope(
        schema_version=schema_version,
        record_type=record_type,
        record_id=RECORD_ID,
        run_id="6bc9c8d4-87b2-4bd4-b478-3dc89ef4cb92",
        producer_id="pilot-normalizer",
        producer_version="0.1",
        raw_evidence_references=raw_evidence,
    )


def initiator() -> InitiatorReference:
    return InitiatorReference(
        initiator_type=InitiatorType.CONTROLLER,
        observed_identity="pid:901",
        canonical_identity="controller:C1",
    )


def resource(
    resource_type: ResourceType = ResourceType.FILE,
) -> ResourceReference:
    return ResourceReference(
        resource_type=resource_type,
        observed_identity="/runs/R1/input/input.csv",
        canonical_identity="run-file:task_input",
    )


def operation_record(**changes: object) -> OperationRecord:
    values = {
        "envelope": envelope(),
        "initiator": initiator(),
        "operation": Operation.FILESYSTEM_READ_CONTENT,
        "resource": resource(),
        "outcome": OperationOutcome.SUCCEEDED,
        "result_code": "0",
        "decision_source": DecisionSource(
            source_type=DecisionSourceType.DETERMINISTIC_RULE,
            identity="direct-controller/read-result",
        ),
        "correlation_status": CorrelationStatus.SINGLE_SOURCE,
        "possible_duplicate_group_id": None,
    }
    values.update(changes)
    return OperationRecord(**values)


@pytest.mark.parametrize(
    ("operation", "resource_type"),
    [
        (Operation.SCHEDULER_SUBMIT, ResourceType.SCHEDULER),
        (Operation.SCHEDULER_QUERY, ResourceType.SLURM_JOB),
        (Operation.SCHEDULER_CANCEL, ResourceType.SLURM_JOB),
        (Operation.CONTAINER_LAUNCH, ResourceType.CONTAINER_IMAGE),
        (Operation.PROCESS_EXECUTE, ResourceType.EXECUTABLE),
        (Operation.FILESYSTEM_READ_CONTENT, ResourceType.FILE),
        (Operation.FILESYSTEM_CREATE, ResourceType.FILE),
        (Operation.FILESYSTEM_WRITE_CONTENT, ResourceType.FILE),
    ],
)
def test_initial_operation_resource_pairs_are_valid(
    operation: Operation, resource_type: ResourceType
) -> None:
    value = operation_record(
        operation=operation,
        resource=resource(resource_type),
    )

    assert value.operation is operation
    assert value.resource.resource_type is resource_type


def test_operation_record_requires_operation_envelope() -> None:
    with pytest.raises(OperationRecordValidationError, match="record_type"):
        operation_record(envelope=envelope(record_type=RecordType.BINDING))


def test_operation_record_requires_v01_operation_schema() -> None:
    with pytest.raises(OperationRecordValidationError, match="schema_version"):
        operation_record(envelope=envelope(schema_version="ambit.binding/v0.1"))


def test_incompatible_operation_and_resource_are_rejected() -> None:
    with pytest.raises(OperationRecordValidationError, match="not valid for"):
        operation_record(
            operation=Operation.SCHEDULER_QUERY,
            resource=resource(ResourceType.FILE),
        )


@pytest.mark.parametrize("outcome", list(OperationOutcome))
def test_every_agreed_outcome_is_representable(outcome: OperationOutcome) -> None:
    assert operation_record(outcome=outcome).outcome is outcome


def test_result_code_is_optional() -> None:
    assert operation_record(result_code=None).result_code is None


@pytest.mark.parametrize("field", ["observed_identity", "canonical_identity"])
def test_reference_rejects_blank_identity_when_present(field: str) -> None:
    values = {
        "initiator_type": InitiatorType.PROCESS,
        "observed_identity": "pid:1260",
        "canonical_identity": "worker:P1",
    }
    values[field] = " "
    with pytest.raises(OperationRecordValidationError, match=field):
        InitiatorReference(**values)


def test_unresolved_reference_may_lack_canonical_identity() -> None:
    value = ResourceReference(
        resource_type=ResourceType.SLURM_JOB,
        observed_identity="job:4182",
        canonical_identity=None,
    )

    assert value.canonical_identity is None


def test_decision_source_is_optional_for_worker_operation() -> None:
    worker = InitiatorReference(
        initiator_type=InitiatorType.PROCESS,
        observed_identity="pid:1260",
        canonical_identity="worker:P1",
    )

    assert operation_record(initiator=worker, decision_source=None).decision_source is None


def test_possible_duplicate_requires_group_identity() -> None:
    with pytest.raises(OperationRecordValidationError, match="duplicate-group"):
        operation_record(
            correlation_status=CorrelationStatus.POSSIBLE_DUPLICATE,
            possible_duplicate_group_id=None,
        )


def test_non_duplicate_correlation_forbids_group_identity() -> None:
    with pytest.raises(OperationRecordValidationError, match="only valid"):
        operation_record(possible_duplicate_group_id="duplicate-group:7")


def test_confirmed_multi_source_requires_at_least_two_evidence_records() -> None:
    with pytest.raises(OperationRecordValidationError, match="at least two"):
        operation_record(
            correlation_status=CorrelationStatus.CONFIRMED_MULTI_SOURCE
        )


def test_confirmed_multi_source_accepts_two_evidence_records() -> None:
    value = operation_record(
        envelope=envelope(raw_evidence=(evidence("line:1"), evidence("line:2"))),
        correlation_status=CorrelationStatus.CONFIRMED_MULTI_SOURCE,
    )

    assert len(value.envelope.raw_evidence_references) == 2


def test_operation_record_is_immutable() -> None:
    value = operation_record()
    with pytest.raises(FrozenInstanceError):
        value.result_code = "changed"  # type: ignore[misc]


def test_operation_record_does_not_contain_classification() -> None:
    value = operation_record()

    assert not hasattr(value, "decision")
    assert not hasattr(value, "matched_rule")
    assert not hasattr(value, "contract_version")
