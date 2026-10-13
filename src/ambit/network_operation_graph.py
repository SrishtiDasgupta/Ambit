"""Project canonical network operations into resource and assertion graph input."""

from __future__ import annotations

from collections.abc import Iterable

from .schemas.network_operation_graph import (
    NetworkGraphResource,
    NetworkGraphResourceKind,
    NetworkGraphResourceVertex,
    NetworkOperationAssertion,
    NetworkOperationGraphProjection,
    NetworkSocketGraphResource,
    derive_network_operation_assertion_id,
    derive_network_resource_vertex_id,
)
from .schemas.network_operation_records import (
    NetworkCanonicalOperationRecord,
    NetworkNameResolutionOperationRecord,
    NetworkSocketOperationRecord,
)
from .schemas.network_process_bindings import (
    NetworkProcessBinding,
    NetworkProcessBindingSet,
)
from .storage.jsonl_network_operations import validate_network_operation_stream


class NetworkOperationGraphProjectionError(ValueError):
    """Raised when network operations and bindings cannot form a lossless graph."""


def _resource_identity(resource: NetworkGraphResource) -> str:
    return resource.observed_identity


def project_network_operation_graph(
    *,
    operations: Iterable[NetworkCanonicalOperationRecord],
    bindings: NetworkProcessBindingSet,
    source_binding_set_sha256: str,
) -> NetworkOperationGraphProjection:
    """Retain every operation, resource relationship, and binding uncertainty."""

    if not isinstance(bindings, NetworkProcessBindingSet):
        raise TypeError("bindings must be NetworkProcessBindingSet")
    try:
        operation_stream = validate_network_operation_stream(
            operations, expected_run_id=bindings.run_id
        )
    except ValueError as exc:
        raise NetworkOperationGraphProjectionError("operation stream is invalid") from exc
    by_sequence: dict[int, NetworkProcessBinding] = {
        item.operation_source_sequence: item for item in bindings.bindings
    }
    if len(by_sequence) != len(bindings.bindings) or len(by_sequence) != len(
        operation_stream
    ):
        raise NetworkOperationGraphProjectionError(
            "operation and binding counts disagree"
        )

    resource_values: dict[str, tuple[NetworkGraphResourceKind, NetworkGraphResource]] = {}
    resource_support: dict[str, list[str]] = {}

    def add_resource(
        kind: NetworkGraphResourceKind,
        resource: NetworkGraphResource,
        operation_record_id: str,
    ) -> str:
        vertex_id = derive_network_resource_vertex_id(
            bindings.run_id, kind, _resource_identity(resource)
        )
        value = (kind, resource)
        existing = resource_values.get(vertex_id)
        if existing is not None and existing != value:
            raise NetworkOperationGraphProjectionError("resource identity collision")
        resource_values[vertex_id] = value
        support = resource_support.setdefault(vertex_id, [])
        if operation_record_id not in support:
            support.append(operation_record_id)
        return vertex_id

    assertions: list[NetworkOperationAssertion] = []
    for operation in operation_stream:
        sequence = operation.envelope.source_sequence
        binding = by_sequence.get(sequence)
        if (
            binding is None
            or binding.operation_record_id != operation.envelope.record_id
            or binding.operation_boot_ns
            != operation.envelope.observed_monotonic_time_ns
            or binding.initiator_observed_identity
            != operation.initiator.observed_identity
            or binding.boot_id != operation.initiator.boot_id
            or binding.tgid != operation.initiator.tgid
            or binding.tid != operation.initiator.tid
        ):
            raise NetworkOperationGraphProjectionError(
                "operation and initiator binding disagree"
            )
        record_id = operation.envelope.record_id
        socket_vertex_id = None
        local_endpoint_vertex_id = None
        remote_endpoint_vertex_id = None
        query_vertex_id = None
        answer_vertex_ids: tuple[str, ...] = ()
        query_truncated = None
        answers_truncated = None
        bytes_transferred = None
        if isinstance(operation, NetworkSocketOperationRecord):
            socket_vertex_id = add_resource(
                NetworkGraphResourceKind.SOCKET,
                NetworkSocketGraphResource(
                    operation.socket_identity,
                    operation.initiator.boot_id,
                    operation.initiator.network_namespace_inode,
                    operation.socket_cookie,
                ),
                record_id,
            )
            if operation.local_endpoint is not None:
                local_endpoint_vertex_id = add_resource(
                    NetworkGraphResourceKind.ENDPOINT,
                    operation.local_endpoint,
                    record_id,
                )
            if operation.remote_endpoint is not None:
                remote_endpoint_vertex_id = add_resource(
                    NetworkGraphResourceKind.ENDPOINT,
                    operation.remote_endpoint,
                    record_id,
                )
            result_code = operation.native_errno
            bytes_transferred = operation.bytes_transferred
        elif isinstance(operation, NetworkNameResolutionOperationRecord):
            query_vertex_id = add_resource(
                NetworkGraphResourceKind.NAME, operation.query, record_id
            )
            answer_vertex_ids = tuple(
                add_resource(NetworkGraphResourceKind.ADDRESS, answer, record_id)
                for answer in operation.answers
            )
            query_truncated = operation.query_truncated
            answers_truncated = operation.answers_truncated
            result_code = operation.resolver_code
        else:
            raise NetworkOperationGraphProjectionError("operation type is unsupported")
        assertion_id = derive_network_operation_assertion_id(
            run_id=bindings.run_id,
            operation_record_id=record_id,
            binding_status=binding.status,
            process_vertex_id=binding.process_vertex_id,
            task_vertex_id=binding.task_vertex_id,
            candidate_process_vertex_ids=binding.candidate_process_vertex_ids,
            socket_vertex_id=socket_vertex_id,
            local_endpoint_vertex_id=local_endpoint_vertex_id,
            remote_endpoint_vertex_id=remote_endpoint_vertex_id,
            query_vertex_id=query_vertex_id,
            answer_vertex_ids=answer_vertex_ids,
        )
        assertions.append(NetworkOperationAssertion(
            assertion_id=assertion_id,
            operation_record_id=record_id,
            operation_source_sequence=sequence,
            observed_monotonic_time_ns=operation.envelope.observed_monotonic_time_ns,
            operation=operation.operation,
            outcome=operation.outcome,
            result_code=result_code,
            bytes_transferred=bytes_transferred,
            initiator_observed_identity=operation.initiator.observed_identity,
            binding_status=binding.status,
            process_vertex_id=binding.process_vertex_id,
            task_vertex_id=binding.task_vertex_id,
            candidate_process_vertex_ids=binding.candidate_process_vertex_ids,
            supporting_process_sequences=binding.supporting_process_sequences,
            socket_vertex_id=socket_vertex_id,
            local_endpoint_vertex_id=local_endpoint_vertex_id,
            remote_endpoint_vertex_id=remote_endpoint_vertex_id,
            query_vertex_id=query_vertex_id,
            answer_vertex_ids=answer_vertex_ids,
            query_truncated=query_truncated,
            answers_truncated=answers_truncated,
        ))
    resources = tuple(
        NetworkGraphResourceVertex(
            vertex_id,
            kind,
            resource,
            tuple(resource_support[vertex_id]),
        )
        for vertex_id, (kind, resource) in resource_values.items()
    )
    return NetworkOperationGraphProjection(
        run_id=bindings.run_id,
        source_operation_stream_sha256=bindings.source_operation_stream_sha256,
        source_binding_set_sha256=source_binding_set_sha256,
        resources=resources,
        assertions=tuple(assertions),
    )
