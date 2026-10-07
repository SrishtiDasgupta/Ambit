from __future__ import annotations

from dataclasses import replace

import pytest

from src.ambit.pilot_task_process_projection import (
    ExecutableVertexDisposition,
    PilotTaskProcessProjectionError,
    ProjectionDisposition,
    ProjectionIdentityBasis,
    project_pilot_tasks_and_processes,
)
from src.ambit.schemas.process_sensor_records import ProcessEventKind
from tests.ambit.test_pilot_task_ancestry_normalizer import (
    execute,
    fork,
    normalize,
    observed,
)


SOURCE_SHA256 = "9" * 64


def project(*events):
    ancestry = normalize(*events)
    return project_pilot_tasks_and_processes(
        ancestry=ancestry,
        source_task_ancestry_sha256=SOURCE_SHA256,
    )


def test_every_task_and_process_receives_one_vertex_disposition() -> None:
    result = project(
        fork(1, 100, 101, 100),
        observed(2, 101, 100),
        fork(3, 100, 200, 100),
        execute(4, 200, 200, 200, b"/bin/worker"),
    )

    assert len(result.task_vertices) == 3
    assert len(result.process_vertices) == 2
    assert {item.pid for item in result.task_vertices} == {100, 101, 200}
    assert {item.tgid for item in result.process_vertices} == {100, 200}
    assert len(result.memberships) == 3
    assert all(
        item.disposition is ProjectionDisposition.CONFIRMED
        for item in (*result.task_vertices, *result.process_vertices, *result.memberships)
    )
    assert len({item.source_task_id for item in result.task_vertices}) == 3
    assert len({item.source_process_id for item in result.process_vertices}) == 2


def test_task_forks_and_process_spawns_remain_distinct_relationships() -> None:
    result = project(
        fork(1, 100, 101, 100),
        observed(2, 101, 100),
        fork(3, 100, 200, 100),
        execute(4, 200, 200, 200, b"/bin/worker"),
    )

    assert len(result.task_forks) == 2
    assert {item.child_pid for item in result.task_forks} == {101, 200}
    assert len(result.process_spawns) == 1
    spawn = result.process_spawns[0]
    assert spawn.parent_tgid == 100
    assert spawn.child_tgid == 200
    assert spawn.disposition is ProjectionDisposition.CONFIRMED


def test_observed_only_task_is_retained_but_not_upgraded_to_strong_identity() -> None:
    result = project(
        observed(1, 100, 100),
        observed(2, 101, 100),
    )

    thread = next(item for item in result.task_vertices if item.pid == 101)
    assert thread.identity_basis is ProjectionIdentityBasis.OBSERVED_SPAN
    assert thread.disposition is ProjectionDisposition.PROVISIONAL
    membership = next(
        item for item in result.memberships
        if item.task_vertex_id == thread.task_vertex_id
    )
    assert membership.disposition is ProjectionDisposition.PROVISIONAL
    assert "PID reuse" in membership.reason


def test_unresolved_process_root_is_retained_as_provisional_not_silently_dropped() -> None:
    result = project(observed(1, 100, 100), observed(2, 300, 300))

    root = next(item for item in result.process_vertices if item.tgid == 300)
    assert root.identity_basis is ProjectionIdentityBasis.OBSERVED_SPAN
    assert root.disposition is ProjectionDisposition.PROVISIONAL
    assert root.source_process_id not in result.strong_process_candidates


def test_exec_is_bound_to_calling_task_but_does_not_invent_executable_vertex() -> None:
    result = project(
        fork(1, 100, 101, 100),
        observed(2, 101, 100),
        execute(3, 100, 100, 101, b"/usr/bin/apptainer"),
    )

    execution = result.exec_observations[0]
    calling_task = next(
        item for item in result.task_vertices if item.task_vertex_id == execution.task_vertex_id
    )
    assert calling_task.pid == 101
    assert execution.executable_path == "/usr/bin/apptainer"
    assert execution.executable_vertex_id is None
    assert (
        execution.executable_vertex_disposition
        is ExecutableVertexDisposition.NOT_PROJECTED_INSUFFICIENT_IDENTITY
    )
    assert "path" in execution.reason


def test_all_ancestry_items_are_accounted_for_even_when_relationship_is_unresolved() -> None:
    ancestry = normalize(fork(1, 100, 101, 100))
    changed_task = replace(
        ancestry.tasks[1], parent_pid=999,
    )
    changed = replace(ancestry, tasks=(ancestry.tasks[0], changed_task))

    result = project_pilot_tasks_and_processes(
        ancestry=changed,
        source_task_ancestry_sha256=SOURCE_SHA256,
    )

    assert len(result.task_vertices) == len(changed.tasks)
    assert len(result.process_vertices) == len(changed.processes)
    assert len(result.task_forks) == 1
    assert result.task_forks[0].disposition is ProjectionDisposition.UNRESOLVED
    assert result.task_forks[0].parent_task_vertex_id is None


def test_projection_values_reject_invalid_identity_and_disposition_combinations() -> None:
    result = project(observed(1, 100, 100), observed(2, 300, 300))
    provisional = next(
        item for item in result.process_vertices
        if item.identity_basis is ProjectionIdentityBasis.OBSERVED_SPAN
    )

    with pytest.raises(PilotTaskProcessProjectionError):
        replace(provisional, disposition=ProjectionDisposition.CONFIRMED)
    with pytest.raises(PilotTaskProcessProjectionError):
        replace(result.task_vertices[0], pid=True)
    with pytest.raises(PilotTaskProcessProjectionError):
        replace(
            result.memberships[0],
            process_vertex_id=result.process_vertices[0].process_vertex_id,
            disposition=ProjectionDisposition.UNRESOLVED,
        )
    with pytest.raises(PilotTaskProcessProjectionError):
        replace(
            result,
            strong_process_candidates=(provisional.process_vertex_id,),
        )
