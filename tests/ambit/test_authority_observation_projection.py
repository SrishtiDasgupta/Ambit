from __future__ import annotations

from dataclasses import replace

import pytest

from src.ambit.authority_observation_projection import (
    AuthorityObservationProjectionError,
    project_canonical_authority_observations,
    project_canonical_authority_observations_for_task_vertices,
    project_filesystem_authority_observations,
    project_filesystem_authority_observations_for_task_vertices,
    project_network_authority_observations,
    project_network_authority_observations_for_task_vertices,
)
from src.ambit.schemas.authority_operation_bindings import (
    AuthorityOperationBindingSet,
    AuthorityOperationBindingStatus,
)
from src.ambit.schemas.filesystem_process_bindings import (
    FilesystemProcessBindingStatus,
)
from src.ambit.schemas.network_process_bindings import NetworkProcessBindingStatus
from src.ambit.schemas.network_operation_records import CanonicalNetworkOperation
from src.ambit.schemas.operation_records import OperationOutcome
from tests.ambit.test_authority_operation_bindings import (
    PROJECTION_DIGEST,
    binding as authority_binding,
)
from tests.ambit.test_filesystem_process_binding import (
    PROCESS_ID,
    TASK_ID,
    bind as bind_filesystem,
    operations as filesystem_operations,
)
from tests.ambit.test_network_process_binding import (
    bind as bind_network,
    operations as network_operations,
)
from tests.ambit.test_task_authority import TASK_ID as CONTRACT_TASK_ID
from tests.ambit.test_jsonl_canonical_records import operation as canonical_operation


def test_projects_every_exact_filesystem_operation_with_source_identity() -> None:
    operations = filesystem_operations()
    result = project_filesystem_authority_observations(
        operations=operations,
        bindings=bind_filesystem(operations, ()),
        contract_task_id=CONTRACT_TASK_ID,
        task_vertex_id=TASK_ID,
    )

    assert len(result) == 1
    projected = result[0]
    assert projected.source_operation_record_id == operations[0].envelope.record_id
    assert projected.task_id == CONTRACT_TASK_ID
    assert projected.initiator_canonical_identity == PROCESS_ID
    assert projected.resource_canonical_identity == (
        operations[0].resource.canonical_identity
    )
    assert projected.operation == "filesystem.open"
    assert projected.clock_domain_id == f"boot:{operations[0].initiator.boot_id}"


def test_unresolved_filesystem_task_is_preserved_without_task_claim() -> None:
    operations = filesystem_operations()
    bindings = bind_filesystem(operations, ())
    item = replace(
        bindings.bindings[0],
        status=FilesystemProcessBindingStatus.CONFIRMED_PROCESS_ONLY,
        task_vertex_id=None,
        reason="process exact but task not independently bound",
    )
    result = project_filesystem_authority_observations(
        operations=operations,
        bindings=replace(bindings, bindings=(item,)),
        contract_task_id=CONTRACT_TASK_ID,
        task_vertex_id=TASK_ID,
    )
    assert result[0].task_id is None
    assert result[0].initiator_canonical_identity == PROCESS_ID


def test_filesystem_projection_accepts_one_of_many_verified_task_vertices() -> None:
    operations = filesystem_operations()
    result = project_filesystem_authority_observations_for_task_vertices(
        operations=operations,
        bindings=bind_filesystem(operations, ()),
        contract_task_id=CONTRACT_TASK_ID,
        task_vertex_ids=tuple(sorted(("task:other", TASK_ID))),
    )

    assert result[0].task_id == CONTRACT_TASK_ID


def test_projects_every_exact_network_operation_with_typed_resource() -> None:
    operations = network_operations()
    result = project_network_authority_observations(
        operations=operations,
        bindings=bind_network(operations),
        contract_task_id=CONTRACT_TASK_ID,
        task_vertex_id=TASK_ID,
    )
    assert len(result) == 1
    projected = result[0]
    assert projected.source_operation_record_id == operations[0].envelope.record_id
    assert projected.task_id == CONTRACT_TASK_ID
    assert projected.initiator_canonical_identity == PROCESS_ID
    assert projected.resource_canonical_identity == (
        operations[0].remote_endpoint.observed_identity
    )
    assert projected.operation == "network.connect"
    assert projected.resource_type == "network-endpoint"


def test_projects_receive_without_observed_endpoint_to_exact_socket() -> None:
    operation = replace(
        network_operations()[0],
        operation=CanonicalNetworkOperation.RECEIVE,
        local_endpoint=None,
        remote_endpoint=None,
        bytes_transferred=12,
    )
    operations = (operation,)

    result = project_network_authority_observations(
        operations=operations,
        bindings=bind_network(operations),
        contract_task_id=CONTRACT_TASK_ID,
        task_vertex_id=TASK_ID,
    )

    assert len(result) == 1
    assert result[0].operation == "network.receive"
    assert result[0].resource_type == "network-socket"
    assert result[0].resource_canonical_identity == operation.socket_identity
    assert ("bytes-transferred", "12") in result[0].attributes


def test_unresolved_network_binding_retains_operation_as_unresolved() -> None:
    operations = network_operations()
    bindings = bind_network(operations)
    item = replace(
        bindings.bindings[0],
        status=NetworkProcessBindingStatus.UNRESOLVED_PROCESS,
        process_vertex_id=None,
        task_vertex_id=None,
        candidate_process_vertex_ids=(),
        reason="no strong process identity",
    )
    result = project_network_authority_observations(
        operations=operations,
        bindings=replace(bindings, bindings=(item,)),
        contract_task_id=CONTRACT_TASK_ID,
        task_vertex_id=TASK_ID,
    )
    assert result[0].task_id is None
    assert result[0].initiator_canonical_identity is None


def test_network_projection_accepts_one_of_many_verified_task_vertices() -> None:
    operations = network_operations()
    result = project_network_authority_observations_for_task_vertices(
        operations=operations,
        bindings=bind_network(operations),
        contract_task_id=CONTRACT_TASK_ID,
        task_vertex_ids=tuple(sorted(("task:other", TASK_ID))),
    )

    assert result[0].task_id == CONTRACT_TASK_ID


@pytest.mark.parametrize(
    "project",
    (
        project_filesystem_authority_observations_for_task_vertices,
        project_network_authority_observations_for_task_vertices,
    ),
)
def test_multi_vertex_projection_rejects_empty_or_duplicate_vertices(project) -> None:
    operations = (
        filesystem_operations()
        if project is project_filesystem_authority_observations_for_task_vertices
        else network_operations()
    )
    operation_bindings = (
        bind_filesystem(operations, ())
        if project is project_filesystem_authority_observations_for_task_vertices
        else bind_network(operations)
    )
    for task_vertices in ((), (TASK_ID, TASK_ID)):
        with pytest.raises(AuthorityObservationProjectionError, match="task vertices"):
            project(
                operations=operations,
                bindings=operation_bindings,
                contract_task_id=CONTRACT_TASK_ID,
                task_vertex_ids=task_vertices,
            )


def test_projection_rejects_missing_duplicate_or_cross_wired_binding() -> None:
    operations = filesystem_operations()
    bindings = bind_filesystem(operations, ())
    with pytest.raises(AuthorityObservationProjectionError, match="accounting"):
        project_filesystem_authority_observations(
            operations=(),
            bindings=bindings,
            contract_task_id=CONTRACT_TASK_ID,
            task_vertex_id=TASK_ID,
        )

    changed = replace(
        bindings.bindings[0],
        operation_record_id="record-sha256:" + "f" * 64,
    )
    with pytest.raises(AuthorityObservationProjectionError, match="accounting"):
        project_filesystem_authority_observations(
            operations=operations,
            bindings=replace(bindings, bindings=(changed,)),
            contract_task_id=CONTRACT_TASK_ID,
            task_vertex_id=TASK_ID,
        )


def test_projects_canonical_scheduler_operation_with_explicit_task_binding() -> None:
    operation = canonical_operation()
    bindings = AuthorityOperationBindingSet(
        run_id=operation.envelope.run_id,
        source_operation_stream_sha256="a" * 64,
        source_task_projection_sha256=PROJECTION_DIGEST,
        bindings=(authority_binding(),),
    )
    result = project_canonical_authority_observations(
        operations=(operation,),
        bindings=bindings,
        contract_task_id=CONTRACT_TASK_ID,
        task_vertex_id="task-vertex:worker",
    )
    assert len(result) == 1
    assert result[0].source_operation_record_id == operation.envelope.record_id
    assert result[0].task_id == CONTRACT_TASK_ID
    assert result[0].operation == "scheduler.submit"
    assert result[0].resource_type == "scheduler"
    assert result[0].succeeded is True
    assert ("decision-source-type", "deterministic-rule") in result[0].attributes


def test_canonical_projection_accepts_one_of_many_verified_task_vertices() -> None:
    operation = canonical_operation()
    bindings = AuthorityOperationBindingSet(
        run_id=operation.envelope.run_id,
        source_operation_stream_sha256="a" * 64,
        source_task_projection_sha256=PROJECTION_DIGEST,
        bindings=(authority_binding(),),
    )

    result = project_canonical_authority_observations_for_task_vertices(
        operations=(operation,),
        bindings=bindings,
        contract_task_id=CONTRACT_TASK_ID,
        task_vertex_ids=("task-vertex:other", "task-vertex:worker"),
    )

    assert result[0].task_id == CONTRACT_TASK_ID


def test_canonical_projection_preserves_unknown_outcome_and_unresolved_task() -> None:
    operation = replace(canonical_operation(), outcome=OperationOutcome.UNKNOWN)
    unresolved = authority_binding(
        status=AuthorityOperationBindingStatus.UNRESOLVED_TASK,
        task_vertex_id=None,
        supporting_record_ids=(),
        reason="task attribution is unavailable",
    )
    bindings = AuthorityOperationBindingSet(
        run_id=operation.envelope.run_id,
        source_operation_stream_sha256="a" * 64,
        source_task_projection_sha256=PROJECTION_DIGEST,
        bindings=(unresolved,),
    )
    result = project_canonical_authority_observations(
        operations=(operation,),
        bindings=bindings,
        contract_task_id=CONTRACT_TASK_ID,
        task_vertex_id="task-vertex:worker",
    )
    assert result[0].task_id is None
    assert result[0].succeeded is None


def test_canonical_projection_rejects_missing_clock_evidence() -> None:
    operation = canonical_operation()
    operation = replace(
        operation,
        envelope=replace(operation.envelope, observed_monotonic_time_ns=None),
    )
    bindings = AuthorityOperationBindingSet(
        run_id=operation.envelope.run_id,
        source_operation_stream_sha256="a" * 64,
        source_task_projection_sha256=PROJECTION_DIGEST,
        bindings=(authority_binding(),),
    )
    with pytest.raises(AuthorityObservationProjectionError, match="clock"):
        project_canonical_authority_observations(
            operations=(operation,),
            bindings=bindings,
            contract_task_id=CONTRACT_TASK_ID,
            task_vertex_id="task-vertex:worker",
        )
