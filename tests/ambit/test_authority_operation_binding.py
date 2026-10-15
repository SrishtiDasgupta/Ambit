from __future__ import annotations

import hashlib
from dataclasses import replace

import pytest

from src.ambit.authority_operation_binding import (
    AuthorityOperationBindingProjectionError,
    bind_authority_operations,
)
from src.ambit.production_operation_normalizer import (
    normalize_production_operations,
)
from src.ambit.schemas.authority_operation_bindings import (
    AuthorityOperationBindingStatus,
)
from src.ambit.schemas.operation_records import (
    Operation,
    ResourceReference,
    ResourceType,
)
from src.ambit.storage.json_authority_operation_binding_support import (
    decode_authority_operation_binding_support_set,
    encode_authority_operation_binding_support_set,
)
from src.ambit.storage.json_pilot_task_process_projection import (
    encode_pilot_task_process_projection,
)
from src.ambit.storage.jsonl_canonical_records import encode_canonical_record
from tests.ambit.test_json_pilot_task_process_projection import value as projection
from tests.ambit.test_production_operation_normalizer import (
    invocation,
    process_stream,
)


def inputs():
    projected = projection()
    operations = normalize_production_operations(
        run_id=projected.run_id,
        process_records=process_stream(),
        process_projection=projected,
        apptainer_invocations=(invocation(),),
        process_artifact_id="process-lifecycle-stream",
        projection_artifact_id="task-process-projection",
        apptainer_artifact_id="apptainer-invocation-observation",
    )
    operation_payload = b"".join(encode_canonical_record(item) for item in operations)
    projection_payload = encode_pilot_task_process_projection(projected)
    return (
        operations,
        projected,
        hashlib.sha256(operation_payload).hexdigest(),
        hashlib.sha256(projection_payload).hexdigest(),
    )


def test_binds_every_normalized_operation_to_exact_projection_support() -> None:
    operations, projected, operation_sha256, projection_sha256 = inputs()

    bindings, support = bind_authority_operations(
        operations=operations,
        task_projection=projected,
        source_operation_stream_sha256=operation_sha256,
        source_task_projection_sha256=projection_sha256,
    )

    expected_task = projected.exec_observations[0].task_vertex_id
    assert [item.status for item in bindings.bindings] == [
        AuthorityOperationBindingStatus.CONFIRMED_TASK,
        AuthorityOperationBindingStatus.CONFIRMED_TASK,
    ]
    assert all(item.task_vertex_id == expected_task for item in bindings.bindings)
    assert len(support.supports) == 2
    assert {item.operation_record_id for item in support.supports} == {
        item.envelope.record_id for item in operations
    }
    assert {
        item.supporting_record_ids[0] for item in bindings.bindings
    } == {item.record_id for item in support.supports}
    payload = encode_authority_operation_binding_support_set(support)
    assert decode_authority_operation_binding_support_set(payload) == support


def test_missing_projection_reference_remains_explicitly_unresolved() -> None:
    operations, projected, operation_sha256, projection_sha256 = inputs()
    changed = replace(
        operations[0],
        envelope=replace(
            operations[0].envelope,
            raw_evidence_references=tuple(
                item
                for item in operations[0].envelope.raw_evidence_references
                if item.artifact_id != "task-process-projection"
            ),
        ),
    )

    bindings, support = bind_authority_operations(
        operations=(changed, operations[1]),
        task_projection=projected,
        source_operation_stream_sha256=operation_sha256,
        source_task_projection_sha256=projection_sha256,
    )

    assert bindings.bindings[0].status is (
        AuthorityOperationBindingStatus.UNRESOLVED_TASK
    )
    assert bindings.bindings[0].task_vertex_id is None
    assert bindings.bindings[0].reason == "task-projection-reference-missing"
    assert len(support.supports) == 1


def test_rejects_unsupported_scheduler_operation_in_process_binding_source() -> None:
    operations, projected, operation_sha256, projection_sha256 = inputs()
    unsupported = replace(
        operations[0],
        operation=Operation.SCHEDULER_SUBMIT,
        resource=ResourceReference(
            resource_type=ResourceType.SCHEDULER,
            observed_identity="slurm:white-lion",
            canonical_identity="slurm:white-lion",
        ),
    )

    with pytest.raises(
        AuthorityOperationBindingProjectionError,
        match="unsupported operation",
    ):
        bind_authority_operations(
            operations=(unsupported,),
            task_projection=projected,
            source_operation_stream_sha256=operation_sha256,
            source_task_projection_sha256=projection_sha256,
        )
