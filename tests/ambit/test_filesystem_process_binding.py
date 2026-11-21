from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.filesystem_operation_normalizer import (
    normalize_filesystem_open_operations,
)
from src.ambit.filesystem_process_binding import (
    bind_filesystem_operations_to_processes,
    bind_selected_filesystem_operations_to_processes,
)
from src.ambit.pilot_process_scope_normalizer import ProcessScopeRole
from src.ambit.pilot_task_process_projection import (
    PILOT_TASK_PROCESS_PROJECTION_SCHEMA_V03,
    PilotTaskProcessProjection,
    ProjectedProcessVertex,
    ProjectedTaskProcessMembership,
    ProjectedTaskVertex,
    ProjectionEndpointBindingStatus,
    ProjectionIdentityStatus,
    ProjectionObservationStatus,
    ProjectionScopeClassificationStatus,
)
from src.ambit.pilot_task_ancestry_normalizer import TaskClassification
from src.ambit.schemas.filesystem_process_bindings import (
    FilesystemProcessBindingStatus,
)
from src.ambit.schemas.process_sensor_records import ProcessEventKind
from src.ambit.storage.json_filesystem_process_bindings import (
    FilesystemProcessBindingDecodeError,
    decode_filesystem_process_binding_set,
    encode_filesystem_process_binding_set,
    read_filesystem_process_binding_set,
    write_filesystem_process_binding_set,
)
from tests.ambit.test_filesystem_operation_normalizer import ARTIFACT, RUN_ID, stream
from tests.ambit.test_filesystem_sensor_records import context as filesystem_context
from tests.ambit.test_filesystem_sensor_records import open_event
from tests.ambit.test_pilot_process_scope_normalizer import (
    clean_stream,
    context as process_context,
    event,
)


BOOT_ID = filesystem_context().boot_id
PROCESS_ID = f"linux-process:{BOOT_ID}:1001:start:10"
TASK_ID = f"linux-task:{BOOT_ID}:1001:start:10"


def projection(*, include_task: bool = True) -> PilotTaskProcessProjection:
    process = ProjectedProcessVertex(
        PROCESS_ID,
        f"linux-process-source:{BOOT_ID}:1001:start:10",
        1001,
        ProjectionIdentityStatus.VERIFIED_START,
        ProjectionScopeClassificationStatus.VERIFIED,
        "verified process start",
        (ProcessScopeRole.VERIFIED_WORKLOAD_STEP,),
    )
    tasks = ()
    memberships = ()
    if include_task:
        task = ProjectedTaskVertex(
            TASK_ID,
            f"linux-task-source:{BOOT_ID}:1001:start:10",
            1001,
            1001,
            TaskClassification.PROCESS_LEADER,
            ProjectionIdentityStatus.VERIFIED_START,
            ProjectionScopeClassificationStatus.VERIFIED,
            "verified task start",
            1,
            1,
            (ProcessScopeRole.VERIFIED_WORKLOAD_STEP,),
        )
        tasks = (task,)
        memberships = (
            ProjectedTaskProcessMembership(
                TASK_ID,
                PROCESS_ID,
                ProjectionObservationStatus.DIRECTLY_OBSERVED,
                ProjectionEndpointBindingStatus.CONFIRMED,
                "verified task belongs to verified process",
            ),
        )
    return PilotTaskProcessProjection(
        RUN_ID,
        BOOT_ID,
        "a" * 64,
        tasks,
        (process,),
        memberships,
        (),
        (),
        (),
        (),
        (PROCESS_ID,),
        PILOT_TASK_PROCESS_PROJECTION_SCHEMA_V03,
    )


def process_stream(*events):
    base = clean_stream(*events)
    return (
        replace(base[0], boot_id=BOOT_ID, started_boot_ns=100),
        *base[1:],
    )


def bind(operations, process_events, *, process_projection=None):
    return bind_filesystem_operations_to_processes(
        operations=operations,
        process_projection=process_projection or projection(),
        process_records=process_stream(*process_events),
        source_operation_stream_sha256="b" * 64,
        source_process_projection_sha256="c" * 64,
        source_process_stream_sha256="d" * 64,
    )


def operations(event_value=None):
    return normalize_filesystem_open_operations(
        run_id=RUN_ID,
        artifact_id=ARTIFACT,
        records=stream(event_value),
    )


def test_selected_filesystem_operation_keeps_its_native_source_sequence():
    from src.ambit.filesystem_operation_normalizer import normalize_filesystem_open_event

    record = open_event()
    record = replace(record, common=replace(record.common, sequence=9))
    operation = normalize_filesystem_open_event(run_id=RUN_ID, artifact_id=ARTIFACT,
                                                context=filesystem_context(), record=record)
    with pytest.raises(ValueError, match="operation stream is invalid"):
        bind((operation,), ())
    def bind_selected(records):
        return bind_selected_filesystem_operations_to_processes(
            operations=records, process_projection=projection(), process_records=process_stream())

    binding, = bind_selected((operation,))
    assert binding.operation_source_sequence == 9
    with pytest.raises(ValueError, match="operation stream is invalid"):
        bind_selected((operation, operation))


def test_exact_task_and_process_join_is_confirmed() -> None:
    observed = event(1, 23_741, kind=ProcessEventKind.EXEC)
    observed = replace(
        observed,
        common=replace(
            observed.common, pid=1001, tgid=1001, boot_ns=105
        ),
    )

    result = bind(operations(), (observed,))

    assert len(result.bindings) == 1
    binding = result.bindings[0]
    assert (
        binding.status
        is FilesystemProcessBindingStatus.CONFIRMED_TASK_AND_PROCESS
    )
    assert binding.process_vertex_id == PROCESS_ID
    assert binding.task_vertex_id == TASK_ID


def test_unobserved_thread_retains_confirmed_process_without_inventing_task() -> None:
    raw = open_event()
    raw = replace(raw, common=replace(raw.common, pid=1002, tgid=1001))

    result = bind(operations(raw), (), process_projection=projection(include_task=False))

    binding = result.bindings[0]
    assert binding.status is FilesystemProcessBindingStatus.CONFIRMED_PROCESS_ONLY
    assert binding.process_vertex_id == PROCESS_ID
    assert binding.task_vertex_id is None
    assert "thread was not independently observed" in binding.reason


def test_leader_task_exit_does_not_falsely_end_the_thread_group() -> None:
    exited = event(1, 23_741, kind=ProcessEventKind.EXIT)
    exited = replace(
        exited,
        common=replace(exited.common, pid=1001, tgid=1001, boot_ns=109),
        event=replace(exited.event, pid=1001),
    )

    result = bind(operations(), (exited,))

    binding = result.bindings[0]
    assert binding.status is FilesystemProcessBindingStatus.CONFIRMED_PROCESS_ONLY
    assert binding.process_vertex_id == PROCESS_ID
    assert binding.task_vertex_id is None


def test_every_operation_receives_exactly_one_binding_record() -> None:
    result = bind(operations(), ())

    assert [item.operation_source_sequence for item in result.bindings] == [1]
    assert result.source_operation_stream_sha256 == "b" * 64
    assert result.source_process_projection_sha256 == "c" * 64
    assert result.source_process_stream_sha256 == "d" * 64


def test_canonical_binding_storage_round_trip_and_no_replace(tmp_path: Path) -> None:
    result = bind(operations(), ())
    encoded = encode_filesystem_process_binding_set(result)
    destination = tmp_path / "filesystem-process-bindings.json"

    assert decode_filesystem_process_binding_set(encoded) == result
    write_filesystem_process_binding_set(destination, result)
    assert read_filesystem_process_binding_set(destination) == result
    assert destination.stat().st_mode & 0o777 == 0o600
    with pytest.raises(FileExistsError):
        write_filesystem_process_binding_set(destination, result)


def test_binding_storage_rejects_reordered_noncanonical_content() -> None:
    result = bind(operations(), ())
    value = json.loads(encode_filesystem_process_binding_set(result))
    changed = (json.dumps(value, indent=2) + "\n").encode()

    with pytest.raises(FilesystemProcessBindingDecodeError, match="not canonical"):
        decode_filesystem_process_binding_set(changed)
