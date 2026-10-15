"""Fail-closed task binding for canonical process and container operations."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable

from .pilot_task_process_projection import (
    PilotTaskProcessProjection,
    ProjectionEndpointBindingStatus,
)
from .schemas.authority_operation_binding_support import (
    AuthorityOperationBindingSupport,
    AuthorityOperationBindingSupportSet,
)
from .schemas.authority_operation_bindings import (
    AuthorityOperationBinding,
    AuthorityOperationBindingSet,
    AuthorityOperationBindingStatus,
)
from .schemas.operation_records import (
    CorrelationStatus,
    InitiatorType,
    Operation,
    OperationRecord,
)


class AuthorityOperationBindingProjectionError(ValueError):
    """Raised when canonical operations cannot be completely bound."""


def _support_record_id(document: dict[str, object]) -> str:
    payload = json.dumps(
        document,
        allow_nan=False,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return f"record-sha256:{hashlib.sha256(payload).hexdigest()}"


def bind_authority_operations(
    *,
    operations: Iterable[OperationRecord],
    task_projection: PilotTaskProcessProjection,
    source_operation_stream_sha256: str,
    source_task_projection_sha256: str,
) -> tuple[AuthorityOperationBindingSet, AuthorityOperationBindingSupportSet]:
    """Bind every process/container operation or retain unresolved attribution."""

    values = tuple(operations)
    if not values or any(not isinstance(item, OperationRecord) for item in values):
        raise AuthorityOperationBindingProjectionError(
            "canonical operation stream is invalid"
        )
    if not isinstance(task_projection, PilotTaskProcessProjection):
        raise AuthorityOperationBindingProjectionError(
            "task projection is invalid"
        )
    if any(item.envelope.run_id != task_projection.run_id for item in values):
        raise AuthorityOperationBindingProjectionError(
            "operation and task-projection run identities disagree"
        )
    operation_ids = tuple(item.envelope.record_id for item in values)
    if len(operation_ids) != len(set(operation_ids)):
        raise AuthorityOperationBindingProjectionError(
            "canonical operation identities are duplicated"
        )
    execs = {item.source_sequence: item for item in task_projection.exec_observations}
    if len(execs) != len(task_projection.exec_observations):
        raise AuthorityOperationBindingProjectionError(
            "task projection exec sequences are duplicated"
        )
    tasks = {item.task_vertex_id: item for item in task_projection.task_vertices}
    processes = {
        item.process_vertex_id: item for item in task_projection.process_vertices
    }
    bindings: list[AuthorityOperationBinding] = []
    supports: list[AuthorityOperationBindingSupport] = []
    for operation in values:
        envelope = operation.envelope
        if (
            envelope.source_sequence is None
            or envelope.observed_monotonic_time_ns is None
            or envelope.source_host is None
        ):
            raise AuthorityOperationBindingProjectionError(
                "canonical operation lacks source clock evidence"
            )
        if operation.operation not in {
            Operation.PROCESS_EXECUTE,
            Operation.CONTAINER_LAUNCH,
        }:
            raise AuthorityOperationBindingProjectionError(
                "canonical binding source contains an unsupported operation"
            )
        projected = execs.get(envelope.source_sequence)
        status = AuthorityOperationBindingStatus.UNRESOLVED_TASK
        task_vertex_id: str | None = None
        support_ids: tuple[str, ...] = ()
        reason = "task-exec-projection-missing"
        if projected is not None:
            has_projection_reference = any(
                reference.artifact_id == "task-process-projection"
                and reference.record_locator
                == f"exec-sequence:{projected.source_sequence}"
                for reference in envelope.raw_evidence_references
            )
            process_identity_agrees = (
                operation.operation is Operation.CONTAINER_LAUNCH
                or operation.initiator.canonical_identity
                == projected.process_vertex_id
            )
            if (
                projected.endpoint_binding_status
                is ProjectionEndpointBindingStatus.CONFIRMED
                and operation.initiator.initiator_type is InitiatorType.PROCESS
                and operation.correlation_status
                is CorrelationStatus.CONFIRMED_MULTI_SOURCE
                and has_projection_reference
                and process_identity_agrees
            ):
                task = tasks.get(projected.task_vertex_id)
                process = processes.get(projected.process_vertex_id)
                if task is None or process is None:
                    raise AuthorityOperationBindingProjectionError(
                        "task projection references an unknown endpoint"
                    )
                material: dict[str, object] = {
                    "run_id": task_projection.run_id,
                    "operation_record_id": envelope.record_id,
                    "operation_source_sequence": envelope.source_sequence,
                    "task_vertex_id": projected.task_vertex_id,
                    "process_vertex_id": projected.process_vertex_id,
                    "source_task_id": task.source_task_id,
                    "source_process_id": process.source_process_id,
                    "source_operation_stream_sha256": (
                        source_operation_stream_sha256
                    ),
                    "source_task_projection_sha256": (
                        source_task_projection_sha256
                    ),
                }
                support_id = _support_record_id(material)
                supports.append(
                    AuthorityOperationBindingSupport(
                        record_id=support_id,
                        operation_record_id=envelope.record_id,
                        operation_source_sequence=envelope.source_sequence,
                        task_vertex_id=projected.task_vertex_id,
                        process_vertex_id=projected.process_vertex_id,
                        source_task_id=task.source_task_id,
                        source_process_id=process.source_process_id,
                        reason=(
                            "exact normalized exec and confirmed task/process "
                            "projection agree"
                        ),
                    )
                )
                status = AuthorityOperationBindingStatus.CONFIRMED_TASK
                task_vertex_id = projected.task_vertex_id
                support_ids = (support_id,)
                reason = "confirmed-normalized-exec-projection"
            elif not has_projection_reference:
                reason = "task-projection-reference-missing"
            elif not process_identity_agrees:
                reason = "process-identity-disagrees"
            else:
                reason = "task-projection-not-confirmed"
        bindings.append(
            AuthorityOperationBinding(
                operation_record_id=envelope.record_id,
                operation_source_sequence=envelope.source_sequence,
                operation_monotonic_time_ns=(
                    envelope.observed_monotonic_time_ns
                ),
                source_host=envelope.source_host,
                clock_domain_id=f"boot:{task_projection.boot_id}",
                status=status,
                task_vertex_id=task_vertex_id,
                supporting_record_ids=support_ids,
                reason=reason,
            )
        )
    binding_set = AuthorityOperationBindingSet(
        run_id=task_projection.run_id,
        source_operation_stream_sha256=source_operation_stream_sha256,
        source_task_projection_sha256=source_task_projection_sha256,
        bindings=tuple(bindings),
    )
    support_set = AuthorityOperationBindingSupportSet(
        run_id=task_projection.run_id,
        source_operation_stream_sha256=source_operation_stream_sha256,
        source_task_projection_sha256=source_task_projection_sha256,
        supports=tuple(supports),
    )
    return binding_set, support_set
