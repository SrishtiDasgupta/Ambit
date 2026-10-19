from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.network_operation_graph import (
    NetworkOperationGraphProjectionError,
    project_network_operation_graph,
)
from src.ambit.network_operation_normalizer import normalize_network_operations
from src.ambit.schemas.network_operation_graph import NetworkGraphResourceKind
from src.ambit.schemas.network_process_bindings import NetworkProcessBindingStatus
from src.ambit.schemas.network_sensor_records import (
    NetworkAddressFamily,
    NetworkNameResolutionEvent,
    NetworkOperation,
    NetworkOperationOutcome,
    NetworkResolvedAddress,
    NetworkSocketEvent,
)
from src.ambit.storage.json_network_operation_graph import (
    NetworkOperationGraphDecodeError,
    decode_network_operation_graph_projection,
    encode_network_operation_graph_projection,
    read_network_operation_graph_projection,
    write_network_operation_graph_projection,
)
from src.ambit.storage.json_network_process_bindings import (
    encode_network_process_binding_set,
)
from tests.ambit.test_network_operation_normalizer import (
    _common,
    _context,
    _health,
    _started,
)
from tests.ambit.test_network_process_binding import bind, operations


def digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def test_socket_projection_retains_assertion_socket_and_endpoint_support() -> None:
    operation_stream = operations()
    binding_set = bind(operation_stream)

    result = project_network_operation_graph(
        operations=operation_stream,
        bindings=binding_set,
        source_binding_set_sha256=digest(
            encode_network_process_binding_set(binding_set)
        ),
    )

    assert len(result.assertions) == 1
    assert len(result.resources) == 2
    assertion = result.assertions[0]
    kinds = {item.kind for item in result.resources}
    assert kinds == {
        NetworkGraphResourceKind.SOCKET,
        NetworkGraphResourceKind.ENDPOINT,
    }
    assert assertion.binding_status is NetworkProcessBindingStatus.CONFIRMED_TASK_AND_PROCESS
    assert assertion.process_vertex_id is not None
    assert assertion.task_vertex_id is not None
    assert assertion.socket_vertex_id is not None
    assert assertion.remote_endpoint_vertex_id is not None
    assert assertion.query_vertex_id is None
    assert all(
        assertion.operation_record_id in item.supporting_operation_record_ids
        for item in result.resources
    )


def test_receive_projection_preserves_explicitly_absent_remote_endpoint() -> None:
    baseline = operations()
    binding_run = bind(baseline).run_id
    context = replace(_context(), boot_id=baseline[0].initiator.boot_id)
    event = NetworkSocketEvent(
        _common(1), 7, 99, NetworkOperation.RECEIVE,
        NetworkOperationOutcome.SUCCEEDED, 0,
        None, None, 12, "security_socket_recvmsg+sys_exit_recvfrom",
    )
    operation_stream = normalize_network_operations(
        run_id=binding_run,
        artifact_id="network-stream-sha256:" + "a" * 64,
        records=(context, _started(), event, _health(1)),
    )
    binding_set = bind(operation_stream)

    result = project_network_operation_graph(
        operations=operation_stream,
        bindings=binding_set,
        source_binding_set_sha256="e" * 64,
    )

    assertion = result.assertions[0]
    assert assertion.remote_endpoint_vertex_id is None
    assert [item.kind for item in result.resources] == [
        NetworkGraphResourceKind.SOCKET
    ]


def test_resolution_projection_retains_query_answer_order_and_truncation() -> None:
    context = replace(_context(), boot_id=operations()[0].initiator.boot_id)
    event = NetworkNameResolutionEvent(
        _common(1),
        b"service.ambit.test",
        NetworkOperationOutcome.SUCCEEDED,
        0,
        (
            NetworkResolvedAddress(NetworkAddressFamily.IPV4, b"192.0.2.10"),
            NetworkResolvedAddress(NetworkAddressFamily.IPV4, b"192.0.2.11"),
        ),
        "cgroup_skb_dns_v01",
        False,
        True,
    )
    operation_stream = normalize_network_operations(
        run_id=bind(operations()).run_id,
        artifact_id="network-stream-sha256:" + "a" * 64,
        records=(context, _started(), event, _health(1, names=1)),
    )
    binding_set = bind(operation_stream)

    result = project_network_operation_graph(
        operations=operation_stream,
        bindings=binding_set,
        source_binding_set_sha256="e" * 64,
    )

    assertion = result.assertions[0]
    assert [item.kind for item in result.resources].count(
        NetworkGraphResourceKind.NAME
    ) == 1
    assert [item.kind for item in result.resources].count(
        NetworkGraphResourceKind.ADDRESS
    ) == 2
    assert assertion.query_vertex_id is not None
    assert len(assertion.answer_vertex_ids) == 2
    assert assertion.answers_truncated is True


def test_ambiguous_binding_candidates_are_not_discarded() -> None:
    operation_stream = operations()
    exact = bind(operation_stream)
    ambiguous = replace(
        exact.bindings[0],
        status=NetworkProcessBindingStatus.AMBIGUOUS_PROCESS,
        process_vertex_id=None,
        task_vertex_id=None,
        candidate_process_vertex_ids=("process-a", "process-b"),
        reason="multiple strong lifetimes",
    )
    binding_set = replace(exact, bindings=(ambiguous,))

    result = project_network_operation_graph(
        operations=operation_stream,
        bindings=binding_set,
        source_binding_set_sha256="e" * 64,
    )

    assertion = result.assertions[0]
    assert assertion.binding_status is NetworkProcessBindingStatus.AMBIGUOUS_PROCESS
    assert assertion.process_vertex_id is None
    assert assertion.candidate_process_vertex_ids == ("process-a", "process-b")


def test_collected_empty_projection_is_explicit() -> None:
    binding_set = bind(())
    result = project_network_operation_graph(
        operations=(), bindings=binding_set, source_binding_set_sha256="e" * 64
    )
    assert result.resources == ()
    assert result.assertions == ()


def test_projection_rejects_binding_for_different_operation() -> None:
    operation_stream = operations()
    binding_set = bind(operation_stream)
    changed = replace(
        binding_set.bindings[0], operation_record_id="record-sha256:" + "f" * 64
    )
    with pytest.raises(NetworkOperationGraphProjectionError, match="disagree"):
        project_network_operation_graph(
            operations=operation_stream,
            bindings=replace(binding_set, bindings=(changed,)),
            source_binding_set_sha256="e" * 64,
        )


def test_network_graph_storage_is_canonical_and_write_once(tmp_path: Path) -> None:
    operation_stream = operations()
    binding_set = bind(operation_stream)
    result = project_network_operation_graph(
        operations=operation_stream,
        bindings=binding_set,
        source_binding_set_sha256="e" * 64,
    )
    payload = encode_network_operation_graph_projection(result)
    destination = tmp_path / "network-operation-graph.json"

    assert decode_network_operation_graph_projection(payload) == result
    write_network_operation_graph_projection(destination, result)
    assert read_network_operation_graph_projection(destination) == result
    with pytest.raises(FileExistsError):
        write_network_operation_graph_projection(destination, result)
    noncanonical = (json.dumps(json.loads(payload), indent=2) + "\n").encode()
    with pytest.raises(NetworkOperationGraphDecodeError, match="not canonical"):
        decode_network_operation_graph_projection(noncanonical)

    substituted = json.loads(payload)
    original_id = substituted["resources"][0]["vertex_id"]
    replacement_id = "network-resource-vertex-sha256:" + "f" * 64
    substituted["resources"][0]["vertex_id"] = replacement_id
    for field in (
        "socket_vertex_id",
        "local_endpoint_vertex_id",
        "remote_endpoint_vertex_id",
        "query_vertex_id",
    ):
        if substituted["assertions"][0][field] == original_id:
            substituted["assertions"][0][field] = replacement_id
    changed = (json.dumps(substituted, sort_keys=True, separators=(",", ":")) + "\n").encode()
    with pytest.raises(NetworkOperationGraphDecodeError, match="invalid"):
        decode_network_operation_graph_projection(changed)
