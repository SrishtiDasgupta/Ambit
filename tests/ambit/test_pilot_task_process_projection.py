from __future__ import annotations

from dataclasses import replace

import pytest

from src.ambit.pilot_task_process_projection import (
    ExecutableVertexDisposition,
    PilotTaskProcessProjectionError,
    ProjectionScopeClassificationStatus,
    ProjectionEndpointBindingStatus,
    ProjectionIdentityStatus,
    ProjectionObservationStatus,
    ProjectedVerifiedProcessParentLink,
    project_pilot_tasks_and_processes,
)
from src.ambit.schemas.process_sensor_records import ProcessEventKind
from src.ambit.pilot_process_scope_normalizer import normalize_pilot_process_scope
from src.ambit.pilot_task_ancestry_normalizer import (
    VerifiedProcessAnchor,
    VerifiedProcessParentLink,
    normalize_pilot_task_ancestry,
)
from tests.ambit.test_pilot_task_ancestry_normalizer import (
    execute,
    fork,
    normalize,
    observed,
)
from tests.ambit.test_pilot_process_scope_normalizer import (
    JOB_BATCH_ID,
    clean_stream,
    evidence,
)


SOURCE_SHA256 = "9" * 64


def project(*events):
    ancestry = normalize(*events)
    return project_pilot_tasks_and_processes(
        ancestry=ancestry,
        source_task_ancestry_sha256=SOURCE_SHA256,
    )


def test_every_task_and_process_receives_one_identity_status() -> None:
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
        item.identity_status is not ProjectionIdentityStatus.BIRTH_NOT_OBSERVED
        for item in (*result.task_vertices, *result.process_vertices)
    )
    assert all(
        item.observation_status is ProjectionObservationStatus.DIRECTLY_OBSERVED
        and item.endpoint_binding_status
        is ProjectionEndpointBindingStatus.CONFIRMED
        for item in result.memberships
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
    assert spawn.observation_status is ProjectionObservationStatus.DERIVED
    assert (
        spawn.endpoint_binding_status
        is ProjectionEndpointBindingStatus.CONFIRMED
    )


def test_observed_only_task_is_retained_but_not_upgraded_to_strong_identity() -> None:
    result = project(
        observed(1, 100, 100),
        observed(2, 101, 100),
    )

    thread = next(item for item in result.task_vertices if item.pid == 101)
    assert (
        thread.identity_status
        is ProjectionIdentityStatus.BIRTH_NOT_OBSERVED
    )
    membership = next(
        item for item in result.memberships
        if item.task_vertex_id == thread.task_vertex_id
    )
    assert (
        membership.observation_status
        is ProjectionObservationStatus.DIRECTLY_OBSERVED
    )
    assert (
        membership.endpoint_binding_status
        is ProjectionEndpointBindingStatus.PROVISIONAL
    )
    assert "endpoint identity" in membership.reason


def test_unresolved_process_root_is_retained_as_provisional_not_silently_dropped() -> None:
    unknown_descendant = observed(2, 300, 300)
    unknown_descendant = replace(
        unknown_descendant,
        common=replace(unknown_descendant.common, cgroup_id=999_999),
    )
    result = project(observed(1, 100, 100), unknown_descendant)

    root = next(item for item in result.process_vertices if item.tgid == 300)
    assert (
        root.identity_status
        is ProjectionIdentityStatus.BIRTH_NOT_OBSERVED
    )
    assert (
        root.scope_classification_status
        is ProjectionScopeClassificationStatus.UNCLASSIFIED
    )
    assert root.source_process_id not in result.strong_process_candidates


def test_direct_fork_remains_observed_when_parent_identity_birth_is_missing() -> None:
    result = project(
        observed(1, 100, 100),
        observed(2, 300, 300),
        fork(3, 300, 400, 300),
        observed(4, 400, 400),
    )

    relationship = next(item for item in result.task_forks if item.child_pid == 400)
    assert (
        relationship.observation_status
        is ProjectionObservationStatus.DIRECTLY_OBSERVED
    )
    assert (
        relationship.endpoint_binding_status
        is ProjectionEndpointBindingStatus.PROVISIONAL
    )


def test_entity_crossing_verified_and_unclassified_scopes_is_mixed() -> None:
    unknown_fork = fork(2, 100, 200, 100)
    unknown_fork = replace(
        unknown_fork,
        common=replace(unknown_fork.common, cgroup_id=999_999),
    )
    result = project(
        observed(1, 100, 100),
        unknown_fork,
        execute(3, 200, 200, 200, b"/bin/worker"),
    )

    process = next(item for item in result.process_vertices if item.tgid == 200)
    assert (
        process.scope_classification_status
        is ProjectionScopeClassificationStatus.MIXED
    )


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
    assert (
        result.task_forks[0].observation_status
        is ProjectionObservationStatus.DIRECTLY_OBSERVED
    )
    assert (
        result.task_forks[0].endpoint_binding_status
        is ProjectionEndpointBindingStatus.UNRESOLVED
    )
    assert result.task_forks[0].parent_task_vertex_id is None


def test_projection_values_reject_invalid_identity_and_evidence_combinations() -> None:
    result = project(observed(1, 100, 100), observed(2, 300, 300))
    provisional = next(
        item for item in result.process_vertices
        if item.identity_status is ProjectionIdentityStatus.BIRTH_NOT_OBSERVED
    )

    with pytest.raises(PilotTaskProcessProjectionError):
        replace(provisional, identity_status="observed-birth")
    with pytest.raises(PilotTaskProcessProjectionError):
        replace(result.task_vertices[0], pid=True)
    with pytest.raises(PilotTaskProcessProjectionError):
        replace(
            result.memberships[0],
            process_vertex_id=result.process_vertices[0].process_vertex_id,
            endpoint_binding_status=ProjectionEndpointBindingStatus.UNRESOLVED,
        )
    with pytest.raises(PilotTaskProcessProjectionError):
        replace(
            result,
            strong_process_candidates=(provisional.process_vertex_id,),
        )
    provisional_membership = next(
        item for item in result.memberships
        if item.process_vertex_id == provisional.process_vertex_id
    )
    changed_memberships = tuple(
        replace(
            item,
            endpoint_binding_status=ProjectionEndpointBindingStatus.CONFIRMED,
        )
        if item is provisional_membership
        else item
        for item in result.memberships
    )
    with pytest.raises(PilotTaskProcessProjectionError):
        replace(result, memberships=changed_memberships)


def test_verified_snapshot_parent_link_is_not_mislabeled_as_process_spawn() -> None:
    records = clean_stream(observed(1, 90, 90), observed(2, 100, 100))
    scope = normalize_pilot_process_scope(evidence(), records)
    ancestry = normalize_pilot_task_ancestry(
        boot_id=evidence().boot_id,
        records=records,
        scope_normalization=scope,
        verified_anchors=(
            VerifiedProcessAnchor(90, 9_000, JOB_BATCH_ID, "verified-batch-parent"),
            VerifiedProcessAnchor(100, 10_000, JOB_BATCH_ID, "verified-batch"),
        ),
        verified_parent_links=(
            VerifiedProcessParentLink(100, 90, "verified-batch-parent"),
        ),
    )

    result = project_pilot_tasks_and_processes(
        ancestry=ancestry,
        source_task_ancestry_sha256=SOURCE_SHA256,
    )

    assert result.process_spawns == ()
    assert len(result.verified_parent_links) == 1
    relationship = result.verified_parent_links[0]
    assert isinstance(relationship, ProjectedVerifiedProcessParentLink)
    assert relationship.parent_tgid == 90
    assert relationship.child_tgid == 100
    assert relationship.observation_status is ProjectionObservationStatus.DIRECTLY_OBSERVED
    assert relationship.endpoint_binding_status is ProjectionEndpointBindingStatus.CONFIRMED
    with pytest.raises(PilotTaskProcessProjectionError, match="TGID"):
        replace(
            result,
            verified_parent_links=(replace(relationship, parent_tgid=999),),
        )
