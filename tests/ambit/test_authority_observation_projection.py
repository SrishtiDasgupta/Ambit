from __future__ import annotations

from dataclasses import replace

import pytest

from src.ambit.authority_observation_projection import (
    AuthorityObservationProjectionError,
    project_filesystem_authority_observations,
    project_network_authority_observations,
)
from src.ambit.schemas.filesystem_process_bindings import (
    FilesystemProcessBindingStatus,
)
from src.ambit.schemas.network_process_bindings import NetworkProcessBindingStatus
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
