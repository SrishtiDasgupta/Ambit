from __future__ import annotations

from dataclasses import replace

import pytest

from src.ambit.schemas.authority_operation_binding_support import (
    AuthorityOperationBindingSupport,
    AuthorityOperationBindingSupportError,
    AuthorityOperationBindingSupportSet,
)


def support(index: int = 1) -> AuthorityOperationBindingSupport:
    return AuthorityOperationBindingSupport(
        record_id=f"record-sha256:{index:064x}",
        operation_record_id=f"record-sha256:{index + 100:064x}",
        operation_source_sequence=index,
        task_vertex_id=f"task:{index}",
        process_vertex_id=f"process:{index}",
        source_task_id=f"source-task:{index}",
        source_process_id=f"source-process:{index}",
        reason="exact corroborated projection",
    )


def support_set(
    *values: AuthorityOperationBindingSupport,
) -> AuthorityOperationBindingSupportSet:
    return AuthorityOperationBindingSupportSet(
        run_id="production-run-001",
        source_operation_stream_sha256="a" * 64,
        source_task_projection_sha256="b" * 64,
        supports=tuple(values),
    )


def test_support_set_accepts_complete_unique_records() -> None:
    value = support_set(support(1), support(2))
    assert len(value.supports) == 2


def test_support_record_cannot_self_support() -> None:
    value = support()
    with pytest.raises(AuthorityOperationBindingSupportError, match="independent"):
        replace(value, operation_record_id=value.record_id)


def test_support_set_rejects_duplicate_operation_or_support_identity() -> None:
    first = support(1)
    with pytest.raises(AuthorityOperationBindingSupportError, match="unique"):
        support_set(first, first)
    with pytest.raises(AuthorityOperationBindingSupportError, match="at most one"):
        support_set(
            first,
            replace(support(2), operation_record_id=first.operation_record_id),
        )
