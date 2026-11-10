"""Normalize controller scheduler attempts without promoting controller claims."""

from __future__ import annotations

import hashlib

from .identifiers import RawEvidenceReference, canonical_record_id
from .storage.json_controller_scheduler_operation import encode_controller_scheduler_operation
from .schemas.canonical_records import CanonicalRecordEnvelope, RecordType
from .schemas.controller_scheduler_operation import (
    ControllerSchedulerOperation,
    ControllerSchedulerOperationError,
    ControllerSchedulerOperationKind,
    ControllerSchedulerOperationOutcome,
)
from .schemas.operation_records import (
    OPERATION_SCHEMA_V01,
    CorrelationStatus,
    DecisionSource,
    InitiatorReference,
    InitiatorType,
    Operation,
    OperationOutcome,
    OperationRecord,
    ResourceReference,
    ResourceType,
)


CONTROLLER_SCHEDULER_OPERATION_NORMALIZER_ID = (
    "ambit-controller-scheduler-operation-normalizer"
)
CONTROLLER_SCHEDULER_OPERATION_NORMALIZER_VERSION = "0.2"


def scheduler_operation_clock_domain(value: ControllerSchedulerOperation) -> str:
    """Preserve explicit clock provenance; an old label is not a conversion."""
    if not isinstance(value, ControllerSchedulerOperation):
        raise ControllerSchedulerOperationError("scheduler observation is invalid")
    if value.clock_source is not None:
        return value.clock_domain_id
    digest = hashlib.sha256(encode_controller_scheduler_operation(value)).hexdigest()
    return "unqualified-clock-sha256:" + digest


def normalize_controller_scheduler_operation(
    value: ControllerSchedulerOperation, *, artifact_id: str
) -> OperationRecord:
    """Create a single-source operation while retaining unresolved identities."""

    if not isinstance(value, ControllerSchedulerOperation):
        raise ControllerSchedulerOperationError(
            "value must be a controller scheduler operation"
        )
    if (
        not isinstance(artifact_id, str)
        or not artifact_id
        or artifact_id != artifact_id.strip()
    ):
        raise ControllerSchedulerOperationError("artifact_id is invalid")
    if value.operation is ControllerSchedulerOperationKind.SUBMIT:
        operation = Operation.SCHEDULER_SUBMIT
        resource_type = ResourceType.SCHEDULER
        resource_identity = f"slurm-cluster-claim:{value.scheduler_cluster}"
    elif value.operation is ControllerSchedulerOperationKind.QUERY:
        assert value.target_job_id is not None
        operation = Operation.SCHEDULER_QUERY
        resource_type = ResourceType.SLURM_JOB
        resource_identity = (
            f"slurm-job-claim:{value.scheduler_cluster}:{value.target_job_id}"
        )
    else:
        assert value.target_job_id is not None
        operation = Operation.SCHEDULER_CANCEL
        resource_type = ResourceType.SLURM_JOB
        resource_identity = (
            f"slurm-job-claim:{value.scheduler_cluster}:{value.target_job_id}"
        )
    outcomes = {
        ControllerSchedulerOperationOutcome.SUCCEEDED: OperationOutcome.SUCCEEDED,
        ControllerSchedulerOperationOutcome.FAILED: OperationOutcome.FAILED,
        ControllerSchedulerOperationOutcome.UNKNOWN: OperationOutcome.UNKNOWN,
    }
    result_code = None
    if value.exit_code is not None:
        result_code = f"exit:{value.exit_code}"
        if value.claimed_submitted_job_id is not None:
            result_code += f";claimed-job:{value.claimed_submitted_job_id}"
    evidence = (
        RawEvidenceReference(
            artifact_id,
            f"operation-id:{value.operation_id}",
        ),
    )
    initiator = InitiatorReference(
        initiator_type=InitiatorType.CONTROLLER,
        observed_identity=value.controller_observed_identity,
        canonical_identity=None,
    )
    resource = ResourceReference(
        resource_type=resource_type,
        observed_identity=resource_identity,
        canonical_identity=None,
    )
    decision = DecisionSource(
        source_type=value.decision_source_type,
        identity=value.decision_source_identity,
    )
    content = {
        "run_id": value.run_id,
        "source_host": value.source_host,
        "source_sequence": value.source_sequence,
        "observed_monotonic_time_ns": value.started_monotonic_ns,
        "initiator": {
            "initiator_type": initiator.initiator_type.value,
            "observed_identity": initiator.observed_identity,
            "canonical_identity": initiator.canonical_identity,
        },
        "operation": operation.value,
        "resource": {
            "resource_type": resource.resource_type.value,
            "observed_identity": resource.observed_identity,
            "canonical_identity": resource.canonical_identity,
        },
        "outcome": outcomes[value.outcome].value,
        "result_code": result_code,
        "decision_source": {
            "source_type": decision.source_type.value,
            "identity": decision.identity,
        },
        "correlation_status": CorrelationStatus.SINGLE_SOURCE.value,
        "possible_duplicate_group_id": None,
    }
    record_id = canonical_record_id(
        schema_version=OPERATION_SCHEMA_V01,
        producer_version=CONTROLLER_SCHEDULER_OPERATION_NORMALIZER_VERSION,
        content=content,
        evidence=evidence,
    )
    return OperationRecord(
        envelope=CanonicalRecordEnvelope(
            schema_version=OPERATION_SCHEMA_V01,
            record_type=RecordType.OPERATION,
            record_id=record_id,
            run_id=value.run_id,
            producer_id=CONTROLLER_SCHEDULER_OPERATION_NORMALIZER_ID,
            producer_version=CONTROLLER_SCHEDULER_OPERATION_NORMALIZER_VERSION,
            raw_evidence_references=evidence,
            observed_monotonic_time_ns=value.started_monotonic_ns,
            source_host=value.source_host,
            source_sequence=value.source_sequence,
        ),
        initiator=initiator,
        operation=operation,
        resource=resource,
        outcome=outcomes[value.outcome],
        result_code=result_code,
        decision_source=decision,
        correlation_status=CorrelationStatus.SINGLE_SOURCE,
        possible_duplicate_group_id=None,
    )
