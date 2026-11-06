"""Normalize qualified process and Apptainer evidence into authority operations.

This module deliberately does not synthesize scheduler operations from Slurm state.
Job existence and terminal accounting do not identify the actor, attempt, or host
clock for a scheduler submit/query operation.
"""

from __future__ import annotations

import base64
import re
from collections.abc import Iterable, Mapping

from .identifiers import RawEvidenceReference, canonical_record_id
from .pilot_task_process_projection import (
    PilotTaskProcessProjection,
    ProjectedTaskExecObservation,
    ProjectionEndpointBindingStatus,
)
from .schemas.apptainer_invocation import ApptainerInvocationObservation
from .schemas.canonical_records import CanonicalRecordEnvelope, RecordType
from .schemas.operation_records import (
    OPERATION_SCHEMA_V01,
    CorrelationStatus,
    InitiatorReference,
    InitiatorType,
    Operation,
    OperationOutcome,
    OperationRecord,
    ResourceReference,
    ResourceType,
)
from .schemas.process_sensor_records import (
    ExecEvent,
    ProcessEventKind,
    ProcessLifecycleEvent,
    ProcessSensorContext,
    ProcessSensorHealth,
    ProcessSensorStatus,
)
from .storage.jsonl_process_sensor_records import (
    ProcessSensorRecord,
    ProcessSensorStreamValidationError,
    validate_process_sensor_stream,
)


PRODUCTION_OPERATION_NORMALIZER_ID = "ambit-production-operation-normalizer"
PRODUCTION_OPERATION_NORMALIZER_VERSION = "0.2"
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class ProductionOperationNormalizationError(ValueError):
    """Raised when qualified sources cannot support exact canonical operations."""


def _text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise ProductionOperationNormalizationError(
            f"{field} must be canonical text"
        )
    return value


def _observed_executable_identity(filename: bytes) -> str:
    return "executable-path-bytes-base64:" + base64.b64encode(filename).decode(
        "ascii"
    )


def _operation_record(
    *,
    run_id: str,
    context: ProcessSensorContext,
    event: ProcessLifecycleEvent,
    evidence: tuple[RawEvidenceReference, ...],
    initiator: InitiatorReference,
    operation: Operation,
    resource: ResourceReference,
    correlation_status: CorrelationStatus,
) -> OperationRecord:
    content = {
        "run_id": run_id,
        "source_host": context.node_name,
        "source_sequence": event.common.sequence,
        "observed_monotonic_time_ns": event.common.boot_ns,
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
        "outcome": OperationOutcome.SUCCEEDED.value,
        "result_code": None,
        "decision_source": None,
        "correlation_status": correlation_status.value,
        "possible_duplicate_group_id": None,
    }
    record_id = canonical_record_id(
        schema_version=OPERATION_SCHEMA_V01,
        producer_version=PRODUCTION_OPERATION_NORMALIZER_VERSION,
        content=content,
        evidence=evidence,
    )
    return OperationRecord(
        envelope=CanonicalRecordEnvelope(
            schema_version=OPERATION_SCHEMA_V01,
            record_type=RecordType.OPERATION,
            record_id=record_id,
            run_id=run_id,
            producer_id=PRODUCTION_OPERATION_NORMALIZER_ID,
            producer_version=PRODUCTION_OPERATION_NORMALIZER_VERSION,
            raw_evidence_references=evidence,
            observed_monotonic_time_ns=event.common.boot_ns,
            source_host=context.node_name,
            source_sequence=event.common.sequence,
        ),
        initiator=initiator,
        operation=operation,
        resource=resource,
        outcome=OperationOutcome.SUCCEEDED,
        result_code=None,
        decision_source=None,
        correlation_status=correlation_status,
        possible_duplicate_group_id=None,
    )


def _process_execution(
    *,
    run_id: str,
    context: ProcessSensorContext,
    event: ProcessLifecycleEvent,
    projected: ProjectedTaskExecObservation,
    executable_sha256: str | None,
    executable_identity_artifact_id: str | None,
    process_artifact_id: str,
    projection_artifact_id: str,
) -> OperationRecord:
    assert isinstance(event.event, ExecEvent)
    canonical_process = (
        projected.process_vertex_id
        if projected.endpoint_binding_status
        is ProjectionEndpointBindingStatus.CONFIRMED
        else None
    )
    evidence = (
        RawEvidenceReference(
            process_artifact_id,
            f"event-sequence:{event.common.sequence}",
        ),
        RawEvidenceReference(
            projection_artifact_id,
            f"exec-sequence:{projected.source_sequence}",
        ),
        *(
            (
                RawEvidenceReference(
                    executable_identity_artifact_id,
                    f"exec-sequence:{projected.source_sequence}",
                ),
            )
            if executable_identity_artifact_id is not None
            else ()
        ),
    )
    return _operation_record(
        run_id=run_id,
        context=context,
        event=event,
        evidence=evidence,
        initiator=InitiatorReference(
            initiator_type=InitiatorType.PROCESS,
            observed_identity=(
                f"linux-process-observed:{context.boot_id}:"
                f"{event.common.tgid}:{event.common.pid}"
            ),
            canonical_identity=canonical_process,
        ),
        operation=Operation.PROCESS_EXECUTE,
        resource=ResourceReference(
            resource_type=ResourceType.EXECUTABLE,
            observed_identity=_observed_executable_identity(event.event.filename),
            # A path observation alone is not stable executable content identity.
            canonical_identity=(
                None
                if executable_sha256 is None
                else f"executable-sha256:{executable_sha256}"
            ),
        ),
        correlation_status=CorrelationStatus.CONFIRMED_MULTI_SOURCE,
    )


def _container_launch(
    *,
    run_id: str,
    context: ProcessSensorContext,
    event: ProcessLifecycleEvent,
    projected: ProjectedTaskExecObservation,
    invocation: ApptainerInvocationObservation,
    process_artifact_id: str,
    projection_artifact_id: str,
    apptainer_artifact_id: str,
) -> OperationRecord:
    evidence = (
        RawEvidenceReference(
            apptainer_artifact_id,
            f"invocation-ordinal:{invocation.invocation_ordinal}",
        ),
        RawEvidenceReference(
            process_artifact_id,
            f"event-sequence:{event.common.sequence}",
        ),
        RawEvidenceReference(
            projection_artifact_id,
            f"exec-sequence:{projected.source_sequence}",
        ),
    )
    image_identity = f"apptainer-sif-sha256:{invocation.sif_sha256}"
    return _operation_record(
        run_id=run_id,
        context=context,
        event=event,
        evidence=evidence,
        initiator=InitiatorReference(
            initiator_type=InitiatorType.PROCESS,
            observed_identity=invocation.witness_process_identity,
            canonical_identity=invocation.witness_process_identity,
        ),
        operation=Operation.CONTAINER_LAUNCH,
        resource=ResourceReference(
            resource_type=ResourceType.CONTAINER_IMAGE,
            observed_identity=image_identity,
            canonical_identity=image_identity,
        ),
        correlation_status=CorrelationStatus.CONFIRMED_MULTI_SOURCE,
    )


def normalize_production_operations(
    *,
    run_id: str,
    process_records: Iterable[ProcessSensorRecord],
    process_projection: PilotTaskProcessProjection,
    apptainer_invocations: Iterable[ApptainerInvocationObservation],
    trusted_executable_sha256s: Mapping[int, str] | None = None,
    trusted_executable_artifact_id: str | None = None,
    process_artifact_id: str,
    projection_artifact_id: str,
    apptainer_artifact_id: str,
) -> tuple[OperationRecord, ...]:
    """Normalize every qualified exec and invocation without inventing authority.

    Scheduler operations are intentionally absent: a Slurm state reconciliation
    proves scheduler state, not a controller's submit/query attempt.
    """

    run = _text(run_id, "run_id")
    process_source = _text(process_artifact_id, "process_artifact_id")
    projection_source = _text(projection_artifact_id, "projection_artifact_id")
    invocation_source = _text(apptainer_artifact_id, "apptainer_artifact_id")
    if not isinstance(process_projection, PilotTaskProcessProjection):
        raise ProductionOperationNormalizationError(
            "process_projection must be a task/process projection"
        )
    if process_projection.run_id != run:
        raise ProductionOperationNormalizationError("projection run_id disagrees")
    try:
        stream = validate_process_sensor_stream(process_records)
    except (TypeError, ValueError, ProcessSensorStreamValidationError) as exc:
        raise ProductionOperationNormalizationError(
            "process stream is invalid"
        ) from exc
    context = stream[0]
    terminal = stream[-1]
    assert isinstance(context, ProcessSensorContext)
    if (
        not isinstance(terminal, ProcessSensorHealth)
        or terminal.status is not ProcessSensorStatus.STOPPED
    ):
        raise ProductionOperationNormalizationError(
            "normalization requires clean stopped process health"
        )
    if context.boot_id != process_projection.boot_id:
        raise ProductionOperationNormalizationError(
            "process stream and projection boot identity disagree"
        )

    raw_execs = {
        item.common.sequence: item
        for item in stream
        if isinstance(item, ProcessLifecycleEvent)
        and item.event_kind is ProcessEventKind.EXEC
    }
    projected_execs = {
        item.source_sequence: item for item in process_projection.exec_observations
    }
    if (
        len(raw_execs) != len(projected_execs)
        or set(raw_execs) != set(projected_execs)
    ):
        raise ProductionOperationNormalizationError(
            "process exec projection accounting is incomplete"
        )
    for sequence, event in raw_execs.items():
        projected = projected_execs[sequence]
        assert isinstance(event.event, ExecEvent)
        if (
            event.event.old_pid != projected.calling_task_pid
            or event.common.pid != projected.resulting_pid
            or event.event.pid != projected.resulting_pid
            or event.event.filename != projected.observed_filename
            or event.event.filename_truncated != projected.filename_truncated
        ):
            raise ProductionOperationNormalizationError(
                "process exec projection content disagrees"
            )

    invocations = tuple(apptainer_invocations)
    if any(not isinstance(item, ApptainerInvocationObservation) for item in invocations):
        raise ProductionOperationNormalizationError(
            "Apptainer invocation source is invalid"
        )
    invocation_sequences = tuple(item.worker_exec_sequence for item in invocations)
    if len(invocation_sequences) != len(set(invocation_sequences)):
        raise ProductionOperationNormalizationError(
            "Apptainer invocation exec bindings are duplicated"
        )
    invocations_by_sequence = {item.worker_exec_sequence: item for item in invocations}
    executable_sha256s = dict(trusted_executable_sha256s or {})
    if any(
        isinstance(sequence, bool)
        or not isinstance(sequence, int)
        or sequence < 1
        or not isinstance(digest, str)
        or _SHA256.fullmatch(digest) is None
        for sequence, digest in executable_sha256s.items()
    ):
        raise ProductionOperationNormalizationError(
            "trusted executable digest is invalid"
        )
    if executable_sha256s and trusted_executable_artifact_id is None:
        raise ProductionOperationNormalizationError(
            "trusted executable evidence artifact is required"
        )
    executable_identity_source = (
        _text(trusted_executable_artifact_id, "trusted_executable_artifact_id")
        if trusted_executable_artifact_id is not None
        else None
    )
    if not set(executable_sha256s).issubset(raw_execs):
        raise ProductionOperationNormalizationError(
            "trusted executable digest lacks an exact process exec"
        )
    for sequence, invocation in invocations_by_sequence.items():
        event = raw_execs.get(sequence)
        projected = projected_execs.get(sequence)
        if event is None or projected is None or not isinstance(event.event, ExecEvent):
            raise ProductionOperationNormalizationError(
                "Apptainer invocation lacks its process exec evidence"
            )
        try:
            observed_path = event.event.filename.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ProductionOperationNormalizationError(
                "Apptainer executable path is not exact UTF-8"
            ) from exc
        if (
            invocation.run_id != run
            or invocation.cluster_name != context.cluster_name
            or invocation.node_name != context.node_name
            or invocation.worker_process_identity != projected.process_vertex_id
            or invocation.worker_task_identity != projected.task_vertex_id
            or invocation.worker_executable_path != observed_path
            or projected.executable_path != observed_path
            or event.event.filename_truncated
        ):
            raise ProductionOperationNormalizationError(
                "Apptainer invocation and process evidence disagree"
            )

    result: list[OperationRecord] = []
    for sequence in sorted(raw_execs):
        event = raw_execs[sequence]
        projected = projected_execs[sequence]
        invocation = invocations_by_sequence.get(sequence)
        if invocation is not None:
            result.append(
                _container_launch(
                    run_id=run,
                    context=context,
                    event=event,
                    projected=projected,
                    invocation=invocation,
                    process_artifact_id=process_source,
                    projection_artifact_id=projection_source,
                    apptainer_artifact_id=invocation_source,
                )
            )
        result.append(
            _process_execution(
                run_id=run,
                context=context,
                event=event,
                projected=projected,
                executable_sha256=executable_sha256s.get(sequence),
                executable_identity_artifact_id=(
                    executable_identity_source
                    if sequence in executable_sha256s
                    else None
                ),
                process_artifact_id=process_source,
                projection_artifact_id=projection_source,
            )
        )
    return tuple(result)
