from __future__ import annotations

from dataclasses import replace

import pytest

from src.ambit.pilot_process_parent_reconciliation import (
    PilotProcessParentReconciliationError,
    ProcessParentSupportStatus,
    reconcile_pilot_process_parents,
)
from src.ambit.pilot_process_scope_normalizer import normalize_pilot_process_scope
from src.ambit.pilot_task_ancestry_normalizer import (
    VerifiedProcessAnchor,
    VerifiedProcessParentLink,
    normalize_pilot_task_ancestry,
)
from src.ambit.pilot_task_process_projection import (
    ProjectionEndpointBindingStatus,
    project_pilot_tasks_and_processes,
)
from tests.ambit.test_pilot_process_scope_normalizer import (
    JOB_BATCH_ID,
    clean_stream,
    evidence,
)
from tests.ambit.test_pilot_task_ancestry_normalizer import fork, observed


SOURCE_SHA256 = "9" * 64


def projection():
    records = clean_stream(
        observed(1, 90, 90),
        fork(2, 90, 100, 90),
        observed(3, 100, 100),
        fork(4, 100, 300, 100),
        observed(5, 300, 300),
        observed(6, 200, 200),
        observed(7, 210, 210),
    )
    scope = normalize_pilot_process_scope(evidence(), records)
    ancestry = normalize_pilot_task_ancestry(
        boot_id=evidence().boot_id,
        records=records,
        scope_normalization=scope,
        verified_anchors=(
            VerifiedProcessAnchor(90, 9_000, JOB_BATCH_ID, "parent-a"),
            VerifiedProcessAnchor(100, 10_000, JOB_BATCH_ID, "child-a"),
            VerifiedProcessAnchor(200, 20_000, JOB_BATCH_ID, "parent-b"),
            VerifiedProcessAnchor(210, 21_000, JOB_BATCH_ID, "child-b"),
        ),
        verified_parent_links=(
            VerifiedProcessParentLink(100, 90, "corroborated-boundary"),
            VerifiedProcessParentLink(210, 200, "snapshot-boundary"),
        ),
    )
    return project_pilot_tasks_and_processes(
        ancestry=ancestry,
        source_task_ancestry_sha256=SOURCE_SHA256,
    )


def test_three_support_classes_produce_three_unique_logical_relationships() -> None:
    result = reconcile_pilot_process_parents(
        projection=projection(), source_projection_sha256=SOURCE_SHA256
    )

    assert len(result.relationships) == 3
    by_pair = {
        (item.parent_tgid, item.child_tgid): item
        for item in result.relationships
    }
    assert by_pair[(90, 100)].support_status is ProcessParentSupportStatus.CORROBORATED
    assert by_pair[(100, 300)].support_status is ProcessParentSupportStatus.EBPF_ONLY
    assert by_pair[(200, 210)].support_status is ProcessParentSupportStatus.SNAPSHOT_ONLY
    assert all(
        item.endpoint_binding_status is ProjectionEndpointBindingStatus.CONFIRMED
        for item in result.relationships
    )
    assert result.source_process_spawn_count == 2
    assert result.source_verified_parent_link_count == 2
    assert result.unresolved_process_spawns == ()


def test_duplicate_ebpf_source_for_one_identity_pair_fails_closed() -> None:
    value = projection()
    changed = replace(
        value,
        process_spawns=(*value.process_spawns, value.process_spawns[0]),
    )

    with pytest.raises(PilotProcessParentReconciliationError, match="duplicate"):
        reconcile_pilot_process_parents(
            projection=changed, source_projection_sha256=SOURCE_SHA256
        )


def test_source_digest_is_required() -> None:
    with pytest.raises(PilotProcessParentReconciliationError, match="digest"):
        reconcile_pilot_process_parents(
            projection=projection(), source_projection_sha256="not-a-digest"
        )
