"""Complete, fail-closed projection of canonical operations into authority input."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable

from .schemas.authority_operation_bindings import (
    AuthorityOperationBinding,
    AuthorityOperationBindingSet,
    AuthorityOperationBindingStatus,
)
from .schemas.filesystem_operation_records import FilesystemOpenOperationRecord
from .schemas.filesystem_process_bindings import (
    FilesystemProcessBinding,
    FilesystemProcessBindingSet,
    FilesystemProcessBindingStatus,
)
from .schemas.filesystem_sensor_records import FilesystemOperationOutcome
from .schemas.network_operation_records import (
    NetworkCanonicalOperationRecord,
    NetworkNameResolutionOperationRecord,
    NetworkSocketOperationRecord,
)
from .schemas.network_process_bindings import (
    NetworkProcessBinding,
    NetworkProcessBindingSet,
    NetworkProcessBindingStatus,
)
from .schemas.network_sensor_records import NetworkOperationOutcome
from .schemas.operation_records import OperationOutcome, OperationRecord
from .schemas.task_authority import AuthorityObservation
from .network_outcome_semantics import VERSION as NETWORK_OUTCOME_VERSION, interpret_socket_return


class AuthorityObservationProjectionError(ValueError):
    """Raised when operation-to-authority accounting is incomplete or cross-wired."""


def _text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise AuthorityObservationProjectionError(f"{field} must be canonical text")
    return value


def _record_id(document: dict[str, object]) -> str:
    payload = json.dumps(
        document,
        allow_nan=False,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return f"record-sha256:{hashlib.sha256(payload).hexdigest()}"


def _binding_accounting(
    operation_ids: tuple[str, ...], binding_ids: tuple[str, ...]
) -> None:
    if (
        len(operation_ids) != len(set(operation_ids))
        or len(binding_ids) != len(set(binding_ids))
        or operation_ids != binding_ids
    ):
        raise AuthorityObservationProjectionError(
            "operation binding accounting is incomplete or cross-wired"
        )


def _authority_observation(
    *,
    source_operation_record_id: str,
    run_id: str,
    task_id: str | None,
    source_host: str,
    clock_domain_id: str,
    observed_monotonic_time_ns: int,
    operation: str,
    resource_type: str,
    initiator_canonical_identity: str | None,
    resource_canonical_identity: str | None,
    attributes: tuple[tuple[str, str], ...],
    succeeded: bool | None,
) -> AuthorityObservation:
    material: dict[str, object] = {
        "source_operation_record_id": source_operation_record_id,
        "run_id": run_id,
        "task_id": task_id,
        "source_host": source_host,
        "clock_domain_id": clock_domain_id,
        "observed_monotonic_time_ns": observed_monotonic_time_ns,
        "operation": operation,
        "resource_type": resource_type,
        "initiator_canonical_identity": initiator_canonical_identity,
        "resource_canonical_identity": resource_canonical_identity,
        "attributes": [list(item) for item in attributes],
        "attempted": True,
        "succeeded": succeeded,
    }
    return AuthorityObservation(
        record_id=_record_id(material),
        source_operation_record_id=source_operation_record_id,
        run_id=run_id,
        task_id=task_id,
        source_host=source_host,
        clock_domain_id=clock_domain_id,
        observed_monotonic_time_ns=observed_monotonic_time_ns,
        operation=operation,
        resource_type=resource_type,
        initiator_canonical_identity=initiator_canonical_identity,
        resource_canonical_identity=resource_canonical_identity,
        attributes=attributes,
        attempted=True,
        succeeded=succeeded,
    )


def _canonical_binding_identity(
    binding: AuthorityOperationBinding,
    task_vertex_ids: frozenset[str],
    contract_task_id: str,
) -> str | None:
    if (
        binding.status is AuthorityOperationBindingStatus.CONFIRMED_TASK
        and binding.task_vertex_id in task_vertex_ids
    ):
        return contract_task_id
    return None


def project_canonical_authority_observations(
    *,
    operations: Iterable[OperationRecord],
    bindings: AuthorityOperationBindingSet,
    contract_task_id: str,
    task_vertex_id: str,
) -> tuple[AuthorityObservation, ...]:
    """Project one task vertex while preserving the v0.1 public interface."""

    return project_canonical_authority_observations_for_task_vertices(
        operations=operations,
        bindings=bindings,
        contract_task_id=contract_task_id,
        task_vertex_ids=(task_vertex_id,),
    )


def project_canonical_authority_observations_for_task_vertices(
    *,
    operations: Iterable[OperationRecord],
    bindings: AuthorityOperationBindingSet,
    contract_task_id: str,
    task_vertex_ids: tuple[str, ...],
) -> tuple[AuthorityObservation, ...]:
    """Project canonical operations for an exact verified task-vertex set."""

    task = _text(contract_task_id, "contract_task_id")
    if (
        not isinstance(task_vertex_ids, tuple)
        or not task_vertex_ids
        or task_vertex_ids != tuple(sorted(set(task_vertex_ids)))
    ):
        raise AuthorityObservationProjectionError("task vertices are invalid")
    task_vertices = frozenset(
        _text(item, "task_vertex_id") for item in task_vertex_ids
    )
    values = tuple(operations)
    if any(not isinstance(item, OperationRecord) for item in values):
        raise AuthorityObservationProjectionError("canonical operations are invalid")
    if not isinstance(bindings, AuthorityOperationBindingSet):
        raise AuthorityObservationProjectionError(
            "canonical operation bindings are invalid"
        )
    operation_ids = tuple(item.envelope.record_id for item in values)
    binding_ids = tuple(item.operation_record_id for item in bindings.bindings)
    _binding_accounting(operation_ids, binding_ids)
    if any(item.envelope.run_id != bindings.run_id for item in values):
        raise AuthorityObservationProjectionError("canonical run identity disagrees")
    result: list[AuthorityObservation] = []
    outcomes = {
        OperationOutcome.SUCCEEDED: True,
        OperationOutcome.DENIED: False,
        OperationOutcome.FAILED: False,
        OperationOutcome.PENDING: None,
        OperationOutcome.UNKNOWN: None,
    }
    for operation, binding in zip(values, bindings.bindings):
        envelope = operation.envelope
        if (
            envelope.source_sequence is None
            or envelope.observed_monotonic_time_ns is None
            or envelope.source_host is None
        ):
            raise AuthorityObservationProjectionError(
                "canonical operation lacks host clock evidence"
            )
        if (
            envelope.source_sequence != binding.operation_source_sequence
            or envelope.observed_monotonic_time_ns
            != binding.operation_monotonic_time_ns
            or envelope.source_host != binding.source_host
        ):
            raise AuthorityObservationProjectionError(
                "canonical operation binding content disagrees"
            )
        attributes = {
            ("binding-status", binding.status.value),
            ("correlation-status", operation.correlation_status.value),
        }
        if binding.task_vertex_id is not None:
            attributes.add(("task-vertex-id", binding.task_vertex_id))
        if operation.result_code is not None:
            attributes.add(("result-code", operation.result_code))
        if operation.decision_source is not None:
            attributes.update(
                {
                    (
                        "decision-source-type",
                        operation.decision_source.source_type.value,
                    ),
                    ("decision-source-identity", operation.decision_source.identity),
                }
            )
        if operation.possible_duplicate_group_id is not None:
            attributes.add(
                (
                    "possible-duplicate-group-id",
                    operation.possible_duplicate_group_id,
                )
            )
        result.append(
            _authority_observation(
                source_operation_record_id=envelope.record_id,
                run_id=envelope.run_id,
                task_id=_canonical_binding_identity(binding, task_vertices, task),
                source_host=envelope.source_host,
                clock_domain_id=binding.clock_domain_id,
                observed_monotonic_time_ns=envelope.observed_monotonic_time_ns,
                operation=operation.operation.value,
                resource_type=operation.resource.resource_type.value,
                initiator_canonical_identity=(
                    operation.initiator.canonical_identity
                ),
                resource_canonical_identity=operation.resource.canonical_identity,
                attributes=tuple(sorted(attributes)),
                succeeded=outcomes[operation.outcome],
            )
        )
    return tuple(result)


def _filesystem_binding_identity(
    binding: FilesystemProcessBinding,
    task_vertex_ids: frozenset[str],
    contract_task_id: str,
) -> tuple[str | None, str | None]:
    process_confirmed = binding.status in {
        FilesystemProcessBindingStatus.CONFIRMED_TASK_AND_PROCESS,
        FilesystemProcessBindingStatus.CONFIRMED_PROCESS_ONLY,
    }
    exact_task = (
        binding.status
        is FilesystemProcessBindingStatus.CONFIRMED_TASK_AND_PROCESS
        and binding.task_vertex_id in task_vertex_ids
    )
    return (
        contract_task_id if exact_task else None,
        binding.process_vertex_id if process_confirmed else None,
    )


def project_filesystem_authority_observations(
    *,
    operations: Iterable[FilesystemOpenOperationRecord],
    bindings: FilesystemProcessBindingSet,
    contract_task_id: str,
    task_vertex_id: str,
) -> tuple[AuthorityObservation, ...]:
    """Project one task vertex while preserving the v0.1 public interface."""

    return project_filesystem_authority_observations_for_task_vertices(
        operations=operations,
        bindings=bindings,
        contract_task_id=contract_task_id,
        task_vertex_ids=(task_vertex_id,),
    )


def project_filesystem_authority_observations_for_task_vertices(
    *,
    operations: Iterable[FilesystemOpenOperationRecord],
    bindings: FilesystemProcessBindingSet,
    contract_task_id: str,
    task_vertex_ids: tuple[str, ...],
) -> tuple[AuthorityObservation, ...]:
    """Project every filesystem operation without inventing task/process identity."""

    task = _text(contract_task_id, "contract_task_id")
    if (
        not isinstance(task_vertex_ids, tuple)
        or not task_vertex_ids
        or task_vertex_ids != tuple(sorted(set(task_vertex_ids)))
    ):
        raise AuthorityObservationProjectionError("task vertices are invalid")
    task_vertices = frozenset(
        _text(item, "task_vertex_id") for item in task_vertex_ids
    )
    values = tuple(operations)
    if any(not isinstance(item, FilesystemOpenOperationRecord) for item in values):
        raise AuthorityObservationProjectionError("filesystem operations are invalid")
    if not isinstance(bindings, FilesystemProcessBindingSet):
        raise AuthorityObservationProjectionError("filesystem bindings are invalid")
    operation_ids = tuple(item.envelope.record_id for item in values)
    binding_ids = tuple(item.operation_record_id for item in bindings.bindings)
    _binding_accounting(operation_ids, binding_ids)
    if any(item.envelope.run_id != bindings.run_id for item in values):
        raise AuthorityObservationProjectionError("filesystem run identity disagrees")
    result: list[AuthorityObservation] = []
    for operation, binding in zip(values, bindings.bindings):
        if (
            operation.envelope.source_sequence != binding.operation_source_sequence
            or operation.envelope.observed_monotonic_time_ns
            != binding.operation_boot_ns
            or operation.initiator.observed_identity
            != binding.initiator_observed_identity
            or operation.initiator.boot_id != binding.boot_id
            or operation.initiator.tgid != binding.tgid
            or operation.initiator.tid != binding.tid
            or binding.boot_id != bindings.boot_id
        ):
            raise AuthorityObservationProjectionError(
                "filesystem operation binding content disagrees"
            )
        task_identity, initiator_identity = _filesystem_binding_identity(
            binding, task_vertices, task
        )
        attributes = tuple(
            sorted(
                {
                    ("binding-status", binding.status.value),
                    ("native-errno", str(operation.native_errno)),
                    *(("access-mode", item.value) for item in operation.access_modes),
                    *(
                        ()
                        if binding.task_vertex_id is None
                        else (("task-vertex-id", binding.task_vertex_id),)
                    ),
                }
            )
        )
        result.append(
            _authority_observation(
                source_operation_record_id=operation.envelope.record_id,
                run_id=operation.envelope.run_id,
                task_id=task_identity,
                source_host=operation.envelope.source_host,
                clock_domain_id=f"boot:{operation.initiator.boot_id}",
                observed_monotonic_time_ns=(
                    operation.envelope.observed_monotonic_time_ns
                ),
                operation=operation.operation.value,
                resource_type="file",
                initiator_canonical_identity=initiator_identity,
                resource_canonical_identity=operation.resource.canonical_identity,
                attributes=attributes,
                succeeded=(
                    operation.outcome is FilesystemOperationOutcome.SUCCEEDED
                ),
            )
        )
    return tuple(result)


def _network_binding_identity(
    binding: NetworkProcessBinding,
    task_vertex_ids: frozenset[str],
    contract_task_id: str,
) -> tuple[str | None, str | None]:
    process_confirmed = binding.status in {
        NetworkProcessBindingStatus.CONFIRMED_TASK_AND_PROCESS,
        NetworkProcessBindingStatus.CONFIRMED_PROCESS_ONLY,
    }
    exact_task = (
        binding.status is NetworkProcessBindingStatus.CONFIRMED_TASK_AND_PROCESS
        and binding.task_vertex_id in task_vertex_ids
    )
    return (
        contract_task_id if exact_task else None,
        binding.process_vertex_id if process_confirmed else None,
    )


def _network_resource(
    operation: NetworkCanonicalOperationRecord,
) -> tuple[str, str, tuple[tuple[str, str], ...]]:
    if isinstance(operation, NetworkNameResolutionOperationRecord):
        attributes = {
            ("resolver-code", str(operation.resolver_code)),
            ("query-truncated", str(operation.query_truncated).lower()),
            ("answers-truncated", str(operation.answers_truncated).lower()),
            *(
                ("answer-identity", item.observed_identity)
                for item in operation.answers
            ),
        }
        return (
            "network-name",
            operation.query.observed_identity,
            tuple(sorted(attributes)),
        )
    if not isinstance(operation, NetworkSocketOperationRecord):
        raise AuthorityObservationProjectionError("network operation type is invalid")
    endpoint = operation.remote_endpoint or operation.local_endpoint
    attributes = {
        ("native-errno", str(operation.native_errno)),
        ("socket-identity", operation.socket_identity),
        ("network-outcome-interpretation", NETWORK_OUTCOME_VERSION),
        ("syscall-outcome", operation.outcome.value),
        ("connection-outcome", interpret_socket_return(operation).connection_outcome),
    }
    if operation.bytes_transferred is not None:
        attributes.add(("bytes-transferred", str(operation.bytes_transferred)))
    if operation.local_endpoint is not None:
        attributes.add(
            ("local-endpoint", operation.local_endpoint.observed_identity)
        )
    if endpoint is None:
        return (
            "network-socket",
            operation.socket_identity,
            tuple(sorted(attributes)),
        )
    return "network-endpoint", endpoint.observed_identity, tuple(sorted(attributes))


def project_network_authority_observations(
    *,
    operations: Iterable[NetworkCanonicalOperationRecord],
    bindings: NetworkProcessBindingSet,
    contract_task_id: str,
    task_vertex_id: str,
) -> tuple[AuthorityObservation, ...]:
    """Project one task vertex while preserving the v0.1 public interface."""

    return project_network_authority_observations_for_task_vertices(
        operations=operations,
        bindings=bindings,
        contract_task_id=contract_task_id,
        task_vertex_ids=(task_vertex_id,),
    )


def project_network_authority_observations_for_task_vertices(
    *,
    operations: Iterable[NetworkCanonicalOperationRecord],
    bindings: NetworkProcessBindingSet,
    contract_task_id: str,
    task_vertex_ids: tuple[str, ...],
) -> tuple[AuthorityObservation, ...]:
    """Project every network operation without dropping unresolved initiators."""

    task = _text(contract_task_id, "contract_task_id")
    if (
        not isinstance(task_vertex_ids, tuple)
        or not task_vertex_ids
        or task_vertex_ids != tuple(sorted(set(task_vertex_ids)))
    ):
        raise AuthorityObservationProjectionError("task vertices are invalid")
    task_vertices = frozenset(
        _text(item, "task_vertex_id") for item in task_vertex_ids
    )
    values = tuple(operations)
    if any(
        not isinstance(
            item, (NetworkSocketOperationRecord, NetworkNameResolutionOperationRecord)
        )
        for item in values
    ):
        raise AuthorityObservationProjectionError("network operations are invalid")
    if not isinstance(bindings, NetworkProcessBindingSet):
        raise AuthorityObservationProjectionError("network bindings are invalid")
    operation_ids = tuple(item.envelope.record_id for item in values)
    binding_ids = tuple(item.operation_record_id for item in bindings.bindings)
    _binding_accounting(operation_ids, binding_ids)
    if any(item.envelope.run_id != bindings.run_id for item in values):
        raise AuthorityObservationProjectionError("network run identity disagrees")
    result: list[AuthorityObservation] = []
    for operation, binding in zip(values, bindings.bindings):
        if (
            operation.envelope.source_sequence != binding.operation_source_sequence
            or operation.envelope.observed_monotonic_time_ns
            != binding.operation_boot_ns
            or operation.initiator.observed_identity
            != binding.initiator_observed_identity
            or operation.initiator.boot_id != binding.boot_id
            or operation.initiator.tgid != binding.tgid
            or operation.initiator.tid != binding.tid
            or binding.boot_id != bindings.boot_id
        ):
            raise AuthorityObservationProjectionError(
                "network operation binding content disagrees"
            )
        task_identity, initiator_identity = _network_binding_identity(
            binding, task_vertices, task
        )
        resource_type, resource_identity, resource_attributes = _network_resource(
            operation
        )
        attributes = tuple(
            sorted(
                {
                    ("binding-status", binding.status.value),
                    *resource_attributes,
                    *(
                        ()
                        if binding.task_vertex_id is None
                        else (("task-vertex-id", binding.task_vertex_id),)
                    ),
                }
            )
        )
        result.append(
            _authority_observation(
                source_operation_record_id=operation.envelope.record_id,
                run_id=operation.envelope.run_id,
                task_id=task_identity,
                source_host=operation.envelope.source_host,
                clock_domain_id=f"boot:{operation.initiator.boot_id}",
                observed_monotonic_time_ns=(
                    operation.envelope.observed_monotonic_time_ns
                ),
                operation=operation.operation.value,
                resource_type=resource_type,
                initiator_canonical_identity=initiator_identity,
                resource_canonical_identity=resource_identity,
                attributes=attributes,
                succeeded=(interpret_socket_return(operation).succeeded
                    if isinstance(operation, NetworkSocketOperationRecord)
                    else operation.outcome is NetworkOperationOutcome.SUCCEEDED),
            )
        )
    return tuple(result)
