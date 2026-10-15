from __future__ import annotations

from dataclasses import replace

import pytest

from src.ambit.schemas.authority_operation_bindings import (
    AuthorityOperationBinding,
    AuthorityOperationBindingError,
    AuthorityOperationBindingSet,
    AuthorityOperationBindingStatus,
)
from tests.ambit.test_jsonl_canonical_records import IDS, RUN_ID


SOURCE_DIGEST = "a" * 64
PROJECTION_DIGEST = "b" * 64


def binding(**changes: object) -> AuthorityOperationBinding:
    values = {
        "operation_record_id": IDS["operation"],
        "operation_source_sequence": 7,
        "operation_monotonic_time_ns": 100,
        "source_host": "compute-01",
        "clock_domain_id": "boot:11111111-1111-1111-1111-111111111111",
        "status": AuthorityOperationBindingStatus.CONFIRMED_TASK,
        "task_vertex_id": "task-vertex:worker",
        "supporting_record_ids": ("record-sha256:" + "e" * 64,),
        "reason": "confirmed by source-bound task projection",
    }
    values.update(changes)
    return AuthorityOperationBinding(**values)  # type: ignore[arg-type]


def binding_set(
    *values: AuthorityOperationBinding,
) -> AuthorityOperationBindingSet:
    return AuthorityOperationBindingSet(
        run_id=RUN_ID,
        source_operation_stream_sha256=SOURCE_DIGEST,
        source_task_projection_sha256=PROJECTION_DIGEST,
        bindings=values or (binding(),),
    )


def test_confirmed_binding_requires_task_and_support() -> None:
    with pytest.raises(AuthorityOperationBindingError):
        binding(task_vertex_id=None)
    with pytest.raises(AuthorityOperationBindingError):
        binding(supporting_record_ids=())


def test_unresolved_binding_forbids_task_identity() -> None:
    value = binding(
        status=AuthorityOperationBindingStatus.UNRESOLVED_TASK,
        task_vertex_id=None,
        supporting_record_ids=(),
        reason="task attribution is unavailable",
    )
    assert value.task_vertex_id is None
    with pytest.raises(AuthorityOperationBindingError):
        replace(value, task_vertex_id="task-vertex:worker")
    with pytest.raises(AuthorityOperationBindingError, match="support"):
        replace(value, supporting_record_ids=("record-sha256:" + "f" * 64,))


def test_binding_set_requires_unique_operation_accounting() -> None:
    with pytest.raises(AuthorityOperationBindingError, match="unique"):
        binding_set(binding(), binding())

