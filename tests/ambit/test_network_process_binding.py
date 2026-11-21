from __future__ import annotations

from dataclasses import replace
import json

import pytest

from src.ambit.network_operation_normalizer import normalize_network_operations
from src.ambit.network_process_binding import (
    bind_network_operations_to_processes, bind_selected_network_operations_to_processes,
)
from src.ambit.schemas.network_process_bindings import NetworkProcessBindingStatus
from src.ambit.schemas.network_sensor_records import (
    NetworkOperation,
    NetworkOperationOutcome,
    NetworkSocketEvent,
)
from src.ambit.schemas.process_sensor_records import ProcessEventKind
from src.ambit.storage.json_network_process_bindings import (
    NetworkProcessBindingDecodeError,
    decode_network_process_binding_set,
    encode_network_process_binding_set,
    read_network_process_binding_set,
    write_network_process_binding_set,
)
from tests.ambit.test_filesystem_process_binding import (
    BOOT_ID,
    PROCESS_ID,
    TASK_ID,
    process_stream,
    projection,
)
from tests.ambit.test_network_operation_normalizer import (
    _common,
    _context,
    _endpoint,
    _health,
    _started,
)
from tests.ambit.test_pilot_process_scope_normalizer import event


def operations(*, tid: int = 1001):
    context = replace(_context(), boot_id=BOOT_ID)
    common = replace(_common(1), pid=tid, tgid=1001)
    socket = NetworkSocketEvent(
        common, 7, 99, NetworkOperation.CONNECT,
        NetworkOperationOutcome.SUCCEEDED, 0, None,
        _endpoint(b"192.0.2.10", 443), None, "sys_connect",
    )
    return normalize_network_operations(
        run_id=projection().run_id,
        artifact_id="network-stream-sha256:" + "a" * 64,
        records=(context, _started(), socket, _health(1)),
    )


def bind(values, process_events=(), *, process_projection=None):
    return bind_network_operations_to_processes(
        operations=values,
        process_projection=process_projection or projection(),
        process_records=process_stream(*process_events),
        source_operation_stream_sha256="b" * 64,
        source_process_projection_sha256="c" * 64,
        source_process_stream_sha256="d" * 64,
    )


def test_exact_network_initiator_binds_to_task_and_process() -> None:
    observed = event(1, 23_741, kind=ProcessEventKind.EXEC)
    observed = replace(
        observed,
        common=replace(observed.common, pid=1001, tgid=1001, boot_ns=105),
    )
    result = bind(operations(), (observed,))
    binding = result.bindings[0]
    assert binding.status is NetworkProcessBindingStatus.CONFIRMED_TASK_AND_PROCESS
    assert binding.process_vertex_id == PROCESS_ID
    assert binding.task_vertex_id == TASK_ID


def test_unobserved_network_thread_is_process_only() -> None:
    result = bind(
        operations(tid=1002),
        process_projection=projection(include_task=False),
    )
    binding = result.bindings[0]
    assert binding.status is NetworkProcessBindingStatus.CONFIRMED_PROCESS_ONLY
    assert binding.process_vertex_id == PROCESS_ID
    assert binding.task_vertex_id is None


def test_no_strong_process_is_retained_as_unresolved() -> None:
    candidate = projection()
    candidate = replace(candidate, strong_process_candidates=())
    result = bind(operations(), process_projection=candidate)
    binding = result.bindings[0]
    assert binding.status is NetworkProcessBindingStatus.UNRESOLVED_PROCESS
    assert binding.process_vertex_id is None
    assert binding.candidate_process_vertex_ids == ()


def test_multiple_strong_process_lifetimes_are_retained_as_ambiguous() -> None:
    candidate = projection(include_task=False)
    first = candidate.process_vertices[0]
    second_id = f"linux-process:{BOOT_ID}:1001:start:11"
    second = replace(
        first,
        process_vertex_id=second_id,
        source_process_id=f"linux-process-source:{BOOT_ID}:1001:start:11",
    )
    candidate = replace(
        candidate,
        process_vertices=(first, second),
        strong_process_candidates=(first.process_vertex_id, second_id),
    )

    binding = bind(operations(), process_projection=candidate).bindings[0]

    assert binding.status is NetworkProcessBindingStatus.AMBIGUOUS_PROCESS
    assert binding.process_vertex_id is None
    assert binding.candidate_process_vertex_ids == tuple(sorted((PROCESS_ID, second_id)))


def test_collected_empty_network_stream_has_complete_empty_binding_set() -> None:
    result = bind(())
    assert result.bindings == ()
    assert result.source_operation_stream_sha256 == "b" * 64


def test_selected_network_operation_keeps_its_native_source_sequence():
    from src.ambit.network_operation_normalizer import normalize_network_event

    context = replace(_context(), boot_id=BOOT_ID)
    event = NetworkSocketEvent(replace(_common(7), pid=1001, tgid=1001), 7, 99,
        NetworkOperation.CONNECT, NetworkOperationOutcome.SUCCEEDED, 0, None,
        _endpoint(b"192.0.2.10", 443), None, "sys_connect")
    operation = normalize_network_event(run_id=projection().run_id, artifact_id='retained',
                                        context=context, event=event)
    with pytest.raises(ValueError, match="operation stream is invalid"):
        bind((operation,))
    def bind_selected(records):
        return bind_selected_network_operations_to_processes(
            operations=records, process_projection=projection(), process_records=process_stream())

    binding, = bind_selected((operation,))
    assert binding.operation_source_sequence == 7
    assert binding.process_vertex_id == PROCESS_ID
    with pytest.raises(ValueError, match="operation stream is invalid"):
        bind_selected((operation, operation))


def test_network_binding_storage_is_canonical_and_write_once(tmp_path) -> None:
    result = bind(operations())
    payload = encode_network_process_binding_set(result)
    destination = tmp_path / "network-process-bindings.json"
    assert decode_network_process_binding_set(payload) == result
    write_network_process_binding_set(destination, result)
    assert read_network_process_binding_set(destination) == result
    with pytest.raises(FileExistsError):
        write_network_process_binding_set(destination, result)
    noncanonical = (json.dumps(json.loads(payload), indent=2) + "\n").encode()
    with pytest.raises(NetworkProcessBindingDecodeError, match="not canonical"):
        decode_network_process_binding_set(noncanonical)
    with pytest.raises(NetworkProcessBindingDecodeError, match="invalid"):
        decode_network_process_binding_set(b"\xff")
