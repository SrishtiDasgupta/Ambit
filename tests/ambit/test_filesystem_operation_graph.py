from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.filesystem_operation_graph import (
    FilesystemOperationGraphProjectionError,
    project_filesystem_operation_graph,
)
from src.ambit.schemas.filesystem_operation_graph import (
    FilesystemResourceIdentityStrength,
)
from src.ambit.schemas.filesystem_process_bindings import (
    FilesystemProcessBindingStatus,
)
from src.ambit.storage.json_filesystem_process_bindings import (
    encode_filesystem_process_binding_set,
)
from src.ambit.storage.json_filesystem_operation_graph import (
    FilesystemOperationGraphDecodeError,
    decode_filesystem_operation_graph_projection,
    encode_filesystem_operation_graph_projection,
    read_filesystem_operation_graph_projection,
    write_filesystem_operation_graph_projection,
)
from tests.ambit.test_filesystem_process_binding import bind, operations


def digest(payload: bytes) -> str:
    import hashlib

    return hashlib.sha256(payload).hexdigest()


def test_projection_retains_one_assertion_and_resource_support() -> None:
    operation_stream = operations()
    binding_set = bind(operation_stream, ())

    result = project_filesystem_operation_graph(
        operations=operation_stream,
        bindings=binding_set,
        source_binding_set_sha256=digest(
            encode_filesystem_process_binding_set(binding_set)
        ),
    )

    assert len(result.assertions) == 1
    assert len(result.resources) == 1
    assertion = result.assertions[0]
    resource = result.resources[0]
    assert assertion.operation_record_id == operation_stream[0].envelope.record_id
    assert assertion.binding_status is FilesystemProcessBindingStatus.CONFIRMED_TASK_AND_PROCESS
    assert assertion.process_vertex_id is not None
    assert assertion.task_vertex_id is not None
    assert assertion.resource_vertex_id == resource.vertex_id
    assert resource.supporting_operation_record_ids == (assertion.operation_record_id,)
    assert resource.identity_strength is FilesystemResourceIdentityStrength.KERNEL_OBJECT


def test_process_only_binding_is_not_upgraded_to_a_task() -> None:
    operation_stream = operations()
    exact = bind(operation_stream, ())
    weaker = replace(
        exact.bindings[0],
        status=FilesystemProcessBindingStatus.CONFIRMED_PROCESS_ONLY,
        task_vertex_id=None,
        reason="exact task is not independently supported",
    )
    binding_set = replace(exact, bindings=(weaker,))

    result = project_filesystem_operation_graph(
        operations=operation_stream,
        bindings=binding_set,
        source_binding_set_sha256="e" * 64,
    )

    assert result.assertions[0].process_vertex_id is not None
    assert result.assertions[0].task_vertex_id is None


def test_projection_rejects_binding_for_different_operation() -> None:
    operation_stream = operations()
    binding_set = bind(operation_stream, ())
    changed = replace(
        binding_set.bindings[0], operation_record_id="record-sha256:" + "f" * 64
    )

    with pytest.raises(
        FilesystemOperationGraphProjectionError,
        match="operation and initiator binding disagree",
    ):
        project_filesystem_operation_graph(
            operations=operation_stream,
            bindings=replace(binding_set, bindings=(changed,)),
            source_binding_set_sha256="e" * 64,
        )


def test_projection_storage_is_canonical_and_write_once(tmp_path: Path) -> None:
    operation_stream = operations()
    binding_set = bind(operation_stream, ())
    result = project_filesystem_operation_graph(
        operations=operation_stream,
        bindings=binding_set,
        source_binding_set_sha256="e" * 64,
    )
    payload = encode_filesystem_operation_graph_projection(result)
    destination = tmp_path / "filesystem-operation-graph.json"

    assert decode_filesystem_operation_graph_projection(payload) == result
    write_filesystem_operation_graph_projection(destination, result)
    assert read_filesystem_operation_graph_projection(destination) == result
    assert destination.stat().st_mode & 0o777 == 0o600
    with pytest.raises(FileExistsError):
        write_filesystem_operation_graph_projection(destination, result)

    changed = (json.dumps(json.loads(payload), indent=2) + "\n").encode()
    with pytest.raises(FilesystemOperationGraphDecodeError, match="not canonical"):
        decode_filesystem_operation_graph_projection(changed)
