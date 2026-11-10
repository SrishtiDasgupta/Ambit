"""Fail-closed cross-source binding for controller scheduler operations."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass

from .controller_scheduler_operation_normalizer import (
    CONTROLLER_SCHEDULER_OPERATION_NORMALIZER_ID,
    normalize_controller_scheduler_operation,
    scheduler_operation_clock_domain,
)
from .identifiers import RawEvidenceReference, canonical_record_id
from .pilot_task_process_projection import (
    PilotTaskProcessProjection,
    ProjectionEndpointBindingStatus,
    ProjectionIdentityStatus,
)
from .schemas.canonical_records import CanonicalRecordEnvelope, RecordType
from .schemas.authority_operation_binding_support import (
    AuthorityOperationBindingSupport,
    AuthorityOperationBindingSupportSet,
)
from .schemas.authority_operation_bindings import (
    AuthorityOperationBinding,
    AuthorityOperationBindingSet,
    AuthorityOperationBindingStatus,
)
from .schemas.controller_scheduler_operation import (
    CONTROLLER_SCHEDULER_OPERATION_SCHEMA_V02,
    ControllerSchedulerOperation,
    ControllerSchedulerOperationKind,
)
from .schemas.controller_scheduler_operation_binding import (
    CONTROLLER_SCHEDULER_OPERATION_BINDING_SCHEMA_V02,
    ControllerSchedulerOperationBinding,
    ControllerSchedulerOperationBindingError,
    ControllerSchedulerOperationBindingStatus,
)
from .schemas.operation_records import (
    OPERATION_SCHEMA_V01,
    CorrelationStatus,
    InitiatorReference,
    Operation,
    OperationRecord,
    ResourceReference,
)
from .schemas.slurm_reconciliation import (
    SlurmReconciliationDisposition,
    SlurmReconciliationResult,
)
from .storage.jsonl_canonical_records import encode_canonical_record


CONTROLLER_SCHEDULER_OPERATION_BINDER_ID = (
    "ambit-controller-scheduler-operation-binder"
)
CONTROLLER_SCHEDULER_OPERATION_BINDER_VERSION = "0.2"
_DIGEST = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class ControllerSchedulerOperationBindingResult:
    binding: ControllerSchedulerOperationBinding
    operation: OperationRecord


def _support_record_id(document: dict[str, object]) -> str:
    payload = json.dumps(
        document,
        allow_nan=False,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return f"record-sha256:{hashlib.sha256(payload).hexdigest()}"


def derive_controller_scheduler_authority_bindings(
    *,
    result: ControllerSchedulerOperationBindingResult,
    controller_projection: PilotTaskProcessProjection,
    source_operation_stream_sha256: str,
    source_controller_projection_sha256: str,
) -> tuple[AuthorityOperationBindingSet, AuthorityOperationBindingSupportSet]:
    """Adapt one scheduler binding into the canonical authority interface."""

    if not isinstance(result, ControllerSchedulerOperationBindingResult):
        raise ControllerSchedulerOperationBindingError(
            "scheduler binding result is invalid"
        )
    if not isinstance(controller_projection, PilotTaskProcessProjection):
        raise ControllerSchedulerOperationBindingError(
            "controller projection is invalid"
        )
    if result.binding.run_id != controller_projection.run_id:
        raise ControllerSchedulerOperationBindingError(
            "scheduler binding and controller projection runs disagree"
        )
    if (
        not isinstance(source_operation_stream_sha256, str)
        or _DIGEST.fullmatch(source_operation_stream_sha256) is None
        or source_operation_stream_sha256
        != hashlib.sha256(encode_canonical_record(result.operation)).hexdigest()
    ):
        raise ControllerSchedulerOperationBindingError(
            "scheduler operation stream digest disagrees"
        )
    if (
        not isinstance(source_controller_projection_sha256, str)
        or _DIGEST.fullmatch(source_controller_projection_sha256) is None
        or source_controller_projection_sha256
        != result.binding.source_controller_projection_sha256
    ):
        raise ControllerSchedulerOperationBindingError(
            "controller projection digest disagrees"
        )
    operation = result.operation
    envelope = operation.envelope
    if (
        result.binding.schema_version != CONTROLLER_SCHEDULER_OPERATION_BINDING_SCHEMA_V02
        or result.binding.source_host != envelope.source_host
        or result.binding.clock_domain_id is None
        or operation.operation
        not in {
            Operation.SCHEDULER_SUBMIT,
            Operation.SCHEDULER_QUERY,
            Operation.SCHEDULER_CANCEL,
        }
        or envelope.source_sequence is None
        or envelope.observed_monotonic_time_ns is None
        or envelope.source_host is None
        or envelope.run_id != result.binding.run_id
        or envelope.record_id != result.binding.bound_operation_record_id
    ):
        raise ControllerSchedulerOperationBindingError(
            "bound scheduler operation is incomplete or cross-wired"
        )

    status = AuthorityOperationBindingStatus.UNRESOLVED_TASK
    task_vertex_id: str | None = None
    support_ids: tuple[str, ...] = ()
    supports: tuple[AuthorityOperationBindingSupport, ...] = ()
    reason = f"controller-scheduler-{result.binding.reason}"
    if result.binding.status is ControllerSchedulerOperationBindingStatus.CONFIRMED:
        task_id = result.binding.controller_task_vertex_id
        process_id = result.binding.controller_process_vertex_id
        tasks = tuple(
            item
            for item in controller_projection.task_vertices
            if item.task_vertex_id == task_id
        )
        processes = tuple(
            item
            for item in controller_projection.process_vertices
            if item.process_vertex_id == process_id
        )
        if (
            len(tasks) != 1
            or len(processes) != 1
            or operation.initiator.canonical_identity != process_id
            or operation.correlation_status
            is not CorrelationStatus.CONFIRMED_MULTI_SOURCE
        ):
            raise ControllerSchedulerOperationBindingError(
                "confirmed scheduler authority endpoints disagree"
            )
        material: dict[str, object] = {
            "run_id": result.binding.run_id,
            "operation_record_id": envelope.record_id,
            "operation_source_sequence": envelope.source_sequence,
            "task_vertex_id": task_id,
            "process_vertex_id": process_id,
            "source_task_id": tasks[0].source_task_id,
            "source_process_id": processes[0].source_process_id,
            "source_operation_stream_sha256": source_operation_stream_sha256,
            "source_task_projection_sha256": (
                source_controller_projection_sha256
            ),
        }
        support_id = _support_record_id(material)
        supports = (
            AuthorityOperationBindingSupport(
                record_id=support_id,
                operation_record_id=envelope.record_id,
                operation_source_sequence=envelope.source_sequence,
                task_vertex_id=task_id,
                process_vertex_id=process_id,
                source_task_id=tasks[0].source_task_id,
                source_process_id=processes[0].source_process_id,
                reason=(
                    "exact controller task/process/clock and scheduler-origin "
                    "job evidence agree"
                ),
            ),
        )
        status = AuthorityOperationBindingStatus.CONFIRMED_TASK
        task_vertex_id = task_id
        support_ids = (support_id,)
        reason = "confirmed-controller-scheduler-cross-source-binding"

    binding_set = AuthorityOperationBindingSet(
        run_id=result.binding.run_id,
        source_operation_stream_sha256=source_operation_stream_sha256,
        source_task_projection_sha256=source_controller_projection_sha256,
        bindings=(
            AuthorityOperationBinding(
                operation_record_id=envelope.record_id,
                operation_source_sequence=envelope.source_sequence,
                operation_monotonic_time_ns=envelope.observed_monotonic_time_ns,
                source_host=envelope.source_host,
                clock_domain_id=result.binding.clock_domain_id,
                status=status,
                task_vertex_id=task_vertex_id,
                supporting_record_ids=support_ids,
                reason=reason,
            ),
        ),
    )
    support_set = AuthorityOperationBindingSupportSet(
        run_id=result.binding.run_id,
        source_operation_stream_sha256=source_operation_stream_sha256,
        source_task_projection_sha256=source_controller_projection_sha256,
        supports=supports,
    )
    return binding_set, support_set


def _content(operation: OperationRecord) -> dict[str, object]:
    envelope = operation.envelope
    return {
        "run_id": envelope.run_id,
        "source_host": envelope.source_host,
        "source_sequence": envelope.source_sequence,
        "observed_monotonic_time_ns": envelope.observed_monotonic_time_ns,
        "initiator": {
            "initiator_type": operation.initiator.initiator_type.value,
            "observed_identity": operation.initiator.observed_identity,
            "canonical_identity": operation.initiator.canonical_identity,
        },
        "operation": operation.operation.value,
        "resource": {
            "resource_type": operation.resource.resource_type.value,
            "observed_identity": operation.resource.observed_identity,
            "canonical_identity": operation.resource.canonical_identity,
        },
        "outcome": operation.outcome.value,
        "result_code": operation.result_code,
        "decision_source": (
            {
                "source_type": operation.decision_source.source_type.value,
                "identity": operation.decision_source.identity,
            }
            if operation.decision_source is not None
            else None
        ),
        "correlation_status": operation.correlation_status.value,
        "possible_duplicate_group_id": operation.possible_duplicate_group_id,
    }


def _derived_operation(
    *,
    source: OperationRecord,
    process_identity: str,
    resource_identity: str,
    observation_sha256: str,
    controller_projection_sha256: str,
    slurm_reconciliation_sha256: str,
) -> OperationRecord:
    evidence = (
        RawEvidenceReference(
            "controller-scheduler-operation",
            f"sha256:{observation_sha256}",
        ),
        RawEvidenceReference(
            "controller-task-process-projection",
            f"sha256:{controller_projection_sha256}",
        ),
        RawEvidenceReference(
            "slurm-reconciliation",
            f"sha256:{slurm_reconciliation_sha256}",
        ),
    )
    provisional = OperationRecord(
        envelope=CanonicalRecordEnvelope(
            schema_version=OPERATION_SCHEMA_V01,
            record_type=RecordType.OPERATION,
            record_id="record-sha256:" + "0" * 64,
            run_id=source.envelope.run_id,
            producer_id=CONTROLLER_SCHEDULER_OPERATION_BINDER_ID,
            producer_version=CONTROLLER_SCHEDULER_OPERATION_BINDER_VERSION,
            raw_evidence_references=evidence,
            observed_monotonic_time_ns=(
                source.envelope.observed_monotonic_time_ns
            ),
            source_host=source.envelope.source_host,
            source_sequence=source.envelope.source_sequence,
            cause_record_ids=(source.envelope.record_id,),
        ),
        initiator=InitiatorReference(
            initiator_type=source.initiator.initiator_type,
            observed_identity=source.initiator.observed_identity,
            canonical_identity=process_identity,
        ),
        operation=source.operation,
        resource=ResourceReference(
            resource_type=source.resource.resource_type,
            observed_identity=source.resource.observed_identity,
            canonical_identity=resource_identity,
        ),
        outcome=source.outcome,
        result_code=source.result_code,
        decision_source=source.decision_source,
        correlation_status=CorrelationStatus.CONFIRMED_MULTI_SOURCE,
        possible_duplicate_group_id=None,
    )
    record_id = canonical_record_id(
        schema_version=OPERATION_SCHEMA_V01,
        producer_version=CONTROLLER_SCHEDULER_OPERATION_BINDER_VERSION,
        content=_content(provisional),
        evidence=evidence,
    )
    return OperationRecord(
        envelope=CanonicalRecordEnvelope(
            **{**provisional.envelope.__dict__, "record_id": record_id}
        ),
        initiator=provisional.initiator,
        operation=provisional.operation,
        resource=provisional.resource,
        outcome=provisional.outcome,
        result_code=provisional.result_code,
        decision_source=provisional.decision_source,
        correlation_status=provisional.correlation_status,
        possible_duplicate_group_id=None,
    )


def bind_controller_scheduler_operation(
    *,
    observation: ControllerSchedulerOperation,
    operation: OperationRecord,
    controller_projection: PilotTaskProcessProjection,
    slurm_reconciliation: SlurmReconciliationResult,
    source_observation_sha256: str,
    source_operation_sha256: str,
    source_gateway_manifest_sha256: str,
    source_controller_projection_sha256: str,
    source_slurm_reconciliation_sha256: str,
    source_slurm_reconciliation_report_sha256: str,
) -> ControllerSchedulerOperationBindingResult:
    """Promote identities only when four independent source views agree."""

    if not isinstance(observation, ControllerSchedulerOperation):
        raise ControllerSchedulerOperationBindingError(
            "controller scheduler observation is invalid"
        )
    if not isinstance(operation, OperationRecord):
        raise ControllerSchedulerOperationBindingError(
            "canonical scheduler operation is invalid"
        )
    if not isinstance(controller_projection, PilotTaskProcessProjection):
        raise ControllerSchedulerOperationBindingError(
            "controller task/process projection is invalid"
        )
    if not isinstance(slurm_reconciliation, SlurmReconciliationResult):
        raise ControllerSchedulerOperationBindingError(
            "Slurm reconciliation is invalid"
        )
    digests = (
        source_observation_sha256,
        source_operation_sha256,
        source_gateway_manifest_sha256,
        source_controller_projection_sha256,
        source_slurm_reconciliation_sha256,
        source_slurm_reconciliation_report_sha256,
    )
    if any(not isinstance(value, str) or _DIGEST.fullmatch(value) is None for value in digests):
        raise ControllerSchedulerOperationBindingError("source digest is invalid")
    run_ids = {
        observation.run_id,
        operation.envelope.run_id,
        controller_projection.run_id,
        slurm_reconciliation.run_id,
    }
    if len(run_ids) != 1:
        raise ControllerSchedulerOperationBindingError(
            "cross-source run identities disagree"
        )
    references = operation.envelope.raw_evidence_references
    if len(references) != 1:
        raise ControllerSchedulerOperationBindingError(
            "source operation evidence is not the gateway observation"
        )
    expected = normalize_controller_scheduler_operation(
        observation,
        artifact_id=references[0].artifact_id,
    )
    if (
        operation != expected
        or operation.envelope.producer_id
        != CONTROLLER_SCHEDULER_OPERATION_NORMALIZER_ID
    ):
        raise ControllerSchedulerOperationBindingError(
            "source operation does not replay from the gateway observation"
        )

    reason: str | None = None
    if observation.schema_version != CONTROLLER_SCHEDULER_OPERATION_SCHEMA_V02:
        reason = "scheduler-clock-provenance-unavailable"
    elif observation.boot_id != controller_projection.boot_id:
        reason = "controller-clock-domain-disagrees"
    elif slurm_reconciliation.disposition is not SlurmReconciliationDisposition.CONSISTENT:
        reason = "slurm-reconciliation-not-consistent"
    elif slurm_reconciliation.job_identity is None:
        reason = "scheduler-job-identity-missing"

    job = slurm_reconciliation.job_identity
    job_id = None if job is None else job.locator.job_id
    cluster = None if job is None else job.locator.cluster_name
    claimed_job = (
        observation.claimed_submitted_job_id
        if observation.operation is ControllerSchedulerOperationKind.SUBMIT
        else observation.target_job_id
    )
    if reason is None and (
        cluster != observation.scheduler_cluster or job_id != claimed_job
    ):
        reason = "scheduler-job-identity-disagrees"

    expected_process = (
        f"linux-process:{observation.boot_id}:{observation.controller_pid}:"
        f"start:{observation.controller_process_start_ticks}"
    )
    processes = tuple(
        item
        for item in controller_projection.process_vertices
        if item.process_vertex_id == expected_process
        and item.tgid == observation.controller_pid
        and item.identity_status is ProjectionIdentityStatus.VERIFIED_START
    )
    memberships = ()
    if len(processes) == 1:
        tasks = {
            item.task_vertex_id: item for item in controller_projection.task_vertices
        }
        memberships = tuple(
            item
            for item in controller_projection.memberships
            if item.process_vertex_id == expected_process
            and item.endpoint_binding_status is ProjectionEndpointBindingStatus.CONFIRMED
            and item.task_vertex_id in tasks
            and tasks[item.task_vertex_id].pid == observation.controller_pid
            and tasks[item.task_vertex_id].identity_status
            is ProjectionIdentityStatus.VERIFIED_START
        )
    if reason is None and len(processes) != 1:
        reason = "controller-process-identity-unresolved"
    elif reason is None and len(memberships) != 1:
        reason = "controller-task-membership-unresolved"

    if reason is not None:
        binding = ControllerSchedulerOperationBinding(
            source_host=observation.source_host,
            clock_domain_id=scheduler_operation_clock_domain(observation),
            clock_source=observation.clock_source,
            run_id=observation.run_id,
            source_operation_record_id=operation.envelope.record_id,
            bound_operation_record_id=operation.envelope.record_id,
            source_observation_sha256=source_observation_sha256,
            source_operation_sha256=source_operation_sha256,
            source_gateway_manifest_sha256=source_gateway_manifest_sha256,
            source_controller_projection_sha256=(
                source_controller_projection_sha256
            ),
            source_slurm_reconciliation_sha256=(
                source_slurm_reconciliation_sha256
            ),
            source_slurm_reconciliation_report_sha256=(
                source_slurm_reconciliation_report_sha256
            ),
            status=ControllerSchedulerOperationBindingStatus.UNRESOLVED,
            controller_task_vertex_id=None,
            controller_process_vertex_id=None,
            scheduler_cluster_identity=None,
            slurm_job_identity=None,
            slurm_source_snapshot_ids=(),
            reason=reason,
        )
        return ControllerSchedulerOperationBindingResult(binding, operation)

    assert job is not None and cluster is not None and job_id is not None
    process_identity = processes[0].process_vertex_id
    task_identity = memberships[0].task_vertex_id
    job_identity = f"slurm-job:{cluster}:{job_id}"
    cluster_identity = f"slurm-cluster:{cluster}"
    resource_identity = (
        cluster_identity
        if operation.operation is Operation.SCHEDULER_SUBMIT
        else job_identity
    )
    derived = _derived_operation(
        source=operation,
        process_identity=process_identity,
        resource_identity=resource_identity,
        observation_sha256=source_observation_sha256,
        controller_projection_sha256=source_controller_projection_sha256,
        slurm_reconciliation_sha256=source_slurm_reconciliation_sha256,
    )
    binding = ControllerSchedulerOperationBinding(
        source_host=observation.source_host,
        clock_domain_id=observation.clock_domain_id,
        clock_source=observation.clock_source,
        run_id=observation.run_id,
        source_operation_record_id=operation.envelope.record_id,
        bound_operation_record_id=derived.envelope.record_id,
        source_observation_sha256=source_observation_sha256,
        source_operation_sha256=source_operation_sha256,
        source_gateway_manifest_sha256=source_gateway_manifest_sha256,
        source_controller_projection_sha256=source_controller_projection_sha256,
        source_slurm_reconciliation_sha256=source_slurm_reconciliation_sha256,
        source_slurm_reconciliation_report_sha256=(
            source_slurm_reconciliation_report_sha256
        ),
        status=ControllerSchedulerOperationBindingStatus.CONFIRMED,
        controller_task_vertex_id=task_identity,
        controller_process_vertex_id=process_identity,
        scheduler_cluster_identity=cluster_identity,
        slurm_job_identity=job_identity,
        slurm_source_snapshot_ids=slurm_reconciliation.source_snapshot_ids,
        reason=(
            "gateway, controller task/process/clock, and scheduler-origin job "
            "evidence agree"
        ),
    )
    return ControllerSchedulerOperationBindingResult(binding, derived)
