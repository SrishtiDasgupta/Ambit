"""Project canonical filesystem operations into resource and assertion graph input."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable

from .schemas.filesystem_operation_graph import (
    FilesystemOperationAssertion,
    FilesystemOperationGraphProjection,
    FilesystemResourceIdentityStrength,
    FilesystemResourceVertex,
)
from .schemas.filesystem_operation_records import FilesystemOpenOperationRecord
from .schemas.filesystem_process_bindings import (
    FilesystemProcessBinding,
    FilesystemProcessBindingSet,
)
from .storage.jsonl_filesystem_operations import validate_filesystem_operation_stream


class FilesystemOperationGraphProjectionError(ValueError):
    """Raised when operations and bindings cannot form a lossless projection."""


def _identity(prefix: str, value: object) -> str:
    payload = json.dumps(
        value, allow_nan=False, ensure_ascii=False, separators=(",", ":"), sort_keys=True
    ).encode("utf-8")
    return f"{prefix}-sha256:{hashlib.sha256(payload).hexdigest()}"


def project_filesystem_operation_graph(
    *,
    operations: Iterable[FilesystemOpenOperationRecord],
    bindings: FilesystemProcessBindingSet,
    source_binding_set_sha256: str,
) -> FilesystemOperationGraphProjection:
    """Retain one resource target and one graph assertion per operation."""

    if not isinstance(bindings, FilesystemProcessBindingSet):
        raise TypeError("bindings must be FilesystemProcessBindingSet")
    try:
        operation_stream = validate_filesystem_operation_stream(
            operations, expected_run_id=bindings.run_id
        )
    except ValueError as exc:
        raise FilesystemOperationGraphProjectionError("operation stream is invalid") from exc
    by_sequence: dict[int, FilesystemProcessBinding] = {
        item.operation_source_sequence: item for item in bindings.bindings
    }
    if len(by_sequence) != len(bindings.bindings) or len(by_sequence) != len(operation_stream):
        raise FilesystemOperationGraphProjectionError("operation and binding counts disagree")

    resource_values: dict[str, object] = {}
    resource_support: dict[str, list[str]] = {}
    assertions: list[FilesystemOperationAssertion] = []
    for operation in operation_stream:
        sequence = operation.envelope.source_sequence
        binding = by_sequence.get(sequence)
        if (
            binding is None
            or binding.operation_record_id != operation.envelope.record_id
            or binding.operation_boot_ns != operation.envelope.observed_monotonic_time_ns
            or binding.initiator_observed_identity != operation.initiator.observed_identity
        ):
            raise FilesystemOperationGraphProjectionError(
                "operation and initiator binding disagree"
            )
        resource_vertex_id = _identity(
            "filesystem-resource-vertex",
            {
                "run_id": bindings.run_id,
                "observed_identity": operation.resource.observed_identity,
                "canonical_identity": operation.resource.canonical_identity,
            },
        )
        existing = resource_values.get(resource_vertex_id)
        if existing is not None and existing != operation.resource:
            raise FilesystemOperationGraphProjectionError("resource identity collision")
        resource_values[resource_vertex_id] = operation.resource
        resource_support.setdefault(resource_vertex_id, []).append(
            operation.envelope.record_id
        )
        assertion_id = _identity(
            "filesystem-operation-assertion",
            {
                "run_id": bindings.run_id,
                "operation_record_id": operation.envelope.record_id,
                "binding_status": binding.status.value,
                "process_vertex_id": binding.process_vertex_id,
                "task_vertex_id": binding.task_vertex_id,
                "resource_vertex_id": resource_vertex_id,
            },
        )
        assertions.append(
            FilesystemOperationAssertion(
                assertion_id=assertion_id,
                operation_record_id=operation.envelope.record_id,
                operation_source_sequence=sequence,
                observed_monotonic_time_ns=operation.envelope.observed_monotonic_time_ns,
                operation=operation.operation,
                outcome=operation.outcome,
                native_errno=operation.native_errno,
                access_modes=operation.access_modes,
                binding_status=binding.status,
                process_vertex_id=binding.process_vertex_id,
                task_vertex_id=binding.task_vertex_id,
                resource_vertex_id=resource_vertex_id,
                supporting_process_sequences=binding.supporting_process_sequences,
            )
        )
    resources = tuple(
        FilesystemResourceVertex(
            vertex_id=vertex_id,
            resource=resource,
            identity_strength=(
                FilesystemResourceIdentityStrength.KERNEL_OBJECT
                if resource.canonical_identity is not None
                else FilesystemResourceIdentityStrength.PATH_OBSERVATION
            ),
            supporting_operation_record_ids=tuple(resource_support[vertex_id]),
        )
        for vertex_id, resource in resource_values.items()
    )
    return FilesystemOperationGraphProjection(
        run_id=bindings.run_id,
        source_operation_stream_sha256=bindings.source_operation_stream_sha256,
        source_binding_set_sha256=source_binding_set_sha256,
        resources=resources,
        assertions=tuple(assertions),
    )
