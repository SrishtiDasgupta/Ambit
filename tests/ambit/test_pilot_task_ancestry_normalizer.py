from __future__ import annotations

from dataclasses import replace

import pytest

from src.ambit.pilot_task_ancestry_normalizer import (
    PilotTaskAncestryNormalizationError,
    ProcessIdentityKind,
    TaskClassification,
    VerifiedProcessAnchor,
    VerifiedProcessParentLink,
    normalize_pilot_task_ancestry,
)
from src.ambit.schemas.process_sensor_records import (
    ExecEvent,
    ProcessEventKind,
    ProcessLifecycleEvent,
)
from tests.ambit.test_pilot_process_scope_normalizer import (
    JOB_BATCH_ID,
    WORKLOAD_STEP_ID,
    clean_stream,
    event,
    evidence,
)
from src.ambit.pilot_process_scope_normalizer import normalize_pilot_process_scope


def normalize(*events: ProcessLifecycleEvent):
    records = clean_stream(*events)
    scope = normalize_pilot_process_scope(evidence(), records)
    anchors = (
        VerifiedProcessAnchor(100, 10_000, events[0].common.cgroup_id, "verified-root"),
    )
    return normalize_pilot_task_ancestry(
        boot_id=evidence().boot_id,
        records=records,
        scope_normalization=scope,
        verified_anchors=anchors,
    )


def fork(sequence: int, parent: int, child: int, tgid: int) -> ProcessLifecycleEvent:
    value = event(sequence, JOB_BATCH_ID, kind=ProcessEventKind.FORK)
    return replace(
        value,
        common=replace(value.common, pid=parent, tgid=tgid),
        event=replace(value.event, parent_pid=parent, child_pid=child),
    )


def observed(sequence: int, pid: int, tgid: int) -> ProcessLifecycleEvent:
    value = event(sequence, JOB_BATCH_ID, kind=ProcessEventKind.EXIT)
    return replace(
        value,
        common=replace(value.common, pid=pid, tgid=tgid),
        event=replace(value.event, pid=pid),
    )


def execute(
    sequence: int, pid: int, tgid: int, old_pid: int, filename: bytes
) -> ProcessLifecycleEvent:
    value = event(sequence, WORKLOAD_STEP_ID, kind=ProcessEventKind.EXEC)
    return replace(
        value,
        common=replace(value.common, pid=pid, tgid=tgid),
        event=ExecEvent(pid=pid, old_pid=old_pid, filename=filename, filename_truncated=False),
    )


def test_threads_are_not_promoted_to_processes_and_forked_leader_gets_parentage() -> None:
    result = normalize(
        fork(1, 100, 101, 100),
        observed(2, 101, 100),
        fork(3, 100, 200, 100),
        execute(4, 200, 200, 200, b"/bin/worker"),
    )

    tasks = {(item.pid, item.tgid): item for item in result.tasks}
    assert tasks[(100, 100)].classification is TaskClassification.PROCESS_LEADER
    assert tasks[(101, 100)].classification is TaskClassification.THREAD
    assert tasks[(200, 200)].classification is TaskClassification.PROCESS_LEADER
    processes = {item.tgid: item for item in result.processes}
    assert processes[100].identity_kind is ProcessIdentityKind.VERIFIED_ANCHOR
    assert processes[200].identity_kind is ProcessIdentityKind.FORK_BORN
    assert processes[200].parent_process_id == processes[100].process_id
    assert set(result.graph_process_candidates) == {processes[100].process_id, processes[200].process_id}


def test_child_with_no_later_tgid_observation_remains_an_unresolved_task() -> None:
    result = normalize(fork(1, 100, 101, 100))

    unresolved = [item for item in result.tasks if item.classification is TaskClassification.UNRESOLVED]
    assert len(unresolved) == 1
    assert unresolved[0].pid == 101
    assert unresolved[0].tgid is None
    assert unresolved[0].process_id is None


def test_nonleader_exec_keeps_old_pid_and_attaches_to_the_thread_group() -> None:
    result = normalize(
        fork(1, 100, 101, 100),
        observed(2, 101, 100),
        execute(3, 100, 100, 101, b"/usr/bin/apptainer"),
    )

    process = next(item for item in result.processes if item.tgid == 100)
    execution = process.executions[0]
    assert execution.calling_task_pid == 101
    assert execution.resulting_pid == 100
    assert execution.executable_path == "/usr/bin/apptainer"
    assert not hasattr(execution, "container_identity")


def test_truncated_or_nonabsolute_exec_is_observed_but_not_canonical() -> None:
    truncated = execute(1, 100, 100, 100, b"relative")
    truncated = replace(truncated, event=replace(truncated.event, filename_truncated=True))

    result = normalize(truncated)

    execution = result.processes[0].executions[0]
    assert execution.observed_filename == b"relative"
    assert execution.executable_path is None


def test_same_pid_under_multiple_tgids_fails_closed_for_v01() -> None:
    with pytest.raises(PilotTaskAncestryNormalizationError, match="PID reuse"):
        normalize(observed(1, 101, 100), observed(2, 101, 101))


def test_scope_normalization_must_account_for_the_same_event_stream() -> None:
    records = clean_stream(observed(1, 100, 100))
    scope = normalize_pilot_process_scope(evidence(), records)
    changed = replace(scope, events=(), event_count=0,
                      role_counts=tuple(replace(item, event_count=0) for item in scope.role_counts))

    with pytest.raises(PilotTaskAncestryNormalizationError, match="scope"):
        normalize_pilot_task_ancestry(
            boot_id=evidence().boot_id,
            records=records,
            scope_normalization=changed,
            verified_anchors=(),
        )


def test_verified_preexisting_parent_strengthens_root_without_inventing_fork() -> None:
    records = clean_stream(
        observed(1, 90, 90),
        observed(2, 100, 100),
    )
    scope = normalize_pilot_process_scope(evidence(), records)

    result = normalize_pilot_task_ancestry(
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

    processes = {item.tgid: item for item in result.processes}
    assert processes[90].identity_kind is ProcessIdentityKind.VERIFIED_ANCHOR
    assert processes[90].canonical_identity.endswith(":90:start:9000")
    assert processes[100].identity_kind is ProcessIdentityKind.VERIFIED_ANCHOR
    assert processes[100].parent_process_id is None
    assert len(result.verified_parent_links) == 1
    link = result.verified_parent_links[0]
    assert link.parent_process_id == processes[90].process_id
    assert link.child_process_id == processes[100].process_id
    assert link.parent_tgid == 90
    assert link.child_tgid == 100


def test_verified_parent_link_must_name_distinct_observed_anchors() -> None:
    records = clean_stream(observed(1, 100, 100))
    scope = normalize_pilot_process_scope(evidence(), records)

    with pytest.raises(PilotTaskAncestryNormalizationError, match="parent link"):
        normalize_pilot_task_ancestry(
            boot_id=evidence().boot_id,
            records=records,
            scope_normalization=scope,
            verified_anchors=(
                VerifiedProcessAnchor(100, 10_000, JOB_BATCH_ID, "verified-batch"),
            ),
            verified_parent_links=(
                VerifiedProcessParentLink(100, 90, "verified-batch-parent"),
            ),
        )


def test_verified_parent_link_may_corroborate_the_same_observed_fork() -> None:
    records = clean_stream(
        fork(1, 90, 100, 90),
        observed(2, 100, 100),
    )
    scope = normalize_pilot_process_scope(evidence(), records)

    result = normalize_pilot_task_ancestry(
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

    processes = {item.tgid: item for item in result.processes}
    assert processes[100].parent_process_id == processes[90].process_id
    assert len(result.verified_parent_links) == 1


def test_verified_parent_link_rejects_a_different_observed_fork_parent() -> None:
    records = clean_stream(
        observed(1, 80, 80),
        fork(2, 80, 100, 80),
        observed(3, 90, 90),
        observed(4, 100, 100),
    )
    scope = normalize_pilot_process_scope(evidence(), records)

    with pytest.raises(PilotTaskAncestryNormalizationError, match="disagrees"):
        normalize_pilot_task_ancestry(
            boot_id=evidence().boot_id,
            records=records,
            scope_normalization=scope,
            verified_anchors=(
                VerifiedProcessAnchor(80, 8_000, JOB_BATCH_ID, "verified-other"),
                VerifiedProcessAnchor(90, 9_000, JOB_BATCH_ID, "verified-batch-parent"),
                VerifiedProcessAnchor(100, 10_000, JOB_BATCH_ID, "verified-batch"),
            ),
            verified_parent_links=(
                VerifiedProcessParentLink(100, 90, "verified-batch-parent"),
            ),
        )


def test_same_verified_process_may_support_more_than_one_boundary_role() -> None:
    records = clean_stream(observed(1, 90, 90))
    scope = normalize_pilot_process_scope(evidence(), records)

    result = normalize_pilot_task_ancestry(
        boot_id=evidence().boot_id,
        records=records,
        scope_normalization=scope,
        verified_anchors=(
            VerifiedProcessAnchor(90, 9_000, JOB_BATCH_ID, "first-role"),
            VerifiedProcessAnchor(90, 9_000, JOB_BATCH_ID, "second-role"),
        ),
    )

    assert len(result.processes) == 1
    assert result.processes[0].identity_kind is ProcessIdentityKind.VERIFIED_ANCHOR


def test_normalized_parent_link_tgid_must_match_its_process_identity() -> None:
    records = clean_stream(observed(1, 90, 90), observed(2, 100, 100))
    scope = normalize_pilot_process_scope(evidence(), records)
    result = normalize_pilot_task_ancestry(
        boot_id=evidence().boot_id,
        records=records,
        scope_normalization=scope,
        verified_anchors=(
            VerifiedProcessAnchor(90, 9_000, JOB_BATCH_ID, "parent"),
            VerifiedProcessAnchor(100, 10_000, JOB_BATCH_ID, "child"),
        ),
        verified_parent_links=(VerifiedProcessParentLink(100, 90, "parent"),),
    )

    with pytest.raises(PilotTaskAncestryNormalizationError, match="identities"):
        replace(
            result,
            verified_parent_links=(
                replace(result.verified_parent_links[0], parent_tgid=999),
            ),
        )
