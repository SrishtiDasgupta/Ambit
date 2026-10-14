"""Canonical JSON codec for authority-operation task and clock bindings."""

from __future__ import annotations

import json

from ..schemas.authority_operation_bindings import (
    AUTHORITY_OPERATION_BINDING_SCHEMA_V01,
    AuthorityOperationBinding,
    AuthorityOperationBindingError,
    AuthorityOperationBindingSet,
    AuthorityOperationBindingStatus,
)


def encode_authority_operation_binding_set(
    value: AuthorityOperationBindingSet,
) -> bytes:
    if not isinstance(value, AuthorityOperationBindingSet):
        raise TypeError("value must be an AuthorityOperationBindingSet")
    return (
        json.dumps(
            {
                "schema_version": value.schema_version,
                "run_id": value.run_id,
                "source_operation_stream_sha256": (
                    value.source_operation_stream_sha256
                ),
                "source_task_projection_sha256": (
                    value.source_task_projection_sha256
                ),
                "bindings": [
                    {
                        "operation_record_id": item.operation_record_id,
                        "operation_source_sequence": (
                            item.operation_source_sequence
                        ),
                        "operation_monotonic_time_ns": (
                            item.operation_monotonic_time_ns
                        ),
                        "source_host": item.source_host,
                        "clock_domain_id": item.clock_domain_id,
                        "status": item.status.value,
                        "task_vertex_id": item.task_vertex_id,
                        "supporting_record_ids": list(
                            item.supporting_record_ids
                        ),
                        "reason": item.reason,
                    }
                    for item in value.bindings
                ],
            },
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def decode_authority_operation_binding_set(
    payload: bytes,
) -> AuthorityOperationBindingSet:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    root_fields = {
        "schema_version",
        "run_id",
        "source_operation_stream_sha256",
        "source_task_projection_sha256",
        "bindings",
    }
    binding_fields = {
        "operation_record_id",
        "operation_source_sequence",
        "operation_monotonic_time_ns",
        "source_host",
        "clock_domain_id",
        "status",
        "task_vertex_id",
        "supporting_record_ids",
        "reason",
    }
    try:
        document = json.loads(payload)
        if not isinstance(document, dict) or set(document) != root_fields:
            raise ValueError("root fields")
        if document["schema_version"] != AUTHORITY_OPERATION_BINDING_SCHEMA_V01:
            raise ValueError("schema")
        entries = document["bindings"]
        if not isinstance(entries, list):
            raise ValueError("bindings")
        bindings = []
        for value in entries:
            if not isinstance(value, dict) or set(value) != binding_fields:
                raise ValueError("binding fields")
            support = value["supporting_record_ids"]
            if not isinstance(support, list):
                raise ValueError("supporting record IDs")
            bindings.append(
                AuthorityOperationBinding(
                    operation_record_id=value["operation_record_id"],
                    operation_source_sequence=value["operation_source_sequence"],
                    operation_monotonic_time_ns=value[
                        "operation_monotonic_time_ns"
                    ],
                    source_host=value["source_host"],
                    clock_domain_id=value["clock_domain_id"],
                    status=AuthorityOperationBindingStatus(value["status"]),
                    task_vertex_id=value["task_vertex_id"],
                    supporting_record_ids=tuple(support),
                    reason=value["reason"],
                )
            )
        result = AuthorityOperationBindingSet(
            run_id=document["run_id"],
            source_operation_stream_sha256=document[
                "source_operation_stream_sha256"
            ],
            source_task_projection_sha256=document[
                "source_task_projection_sha256"
            ],
            bindings=tuple(bindings),
            schema_version=document["schema_version"],
        )
    except (
        UnicodeDecodeError,
        json.JSONDecodeError,
        KeyError,
        TypeError,
        ValueError,
        AuthorityOperationBindingError,
    ) as exc:
        raise AuthorityOperationBindingError(
            "authority operation binding set is invalid"
        ) from exc
    if encode_authority_operation_binding_set(result) != payload:
        raise AuthorityOperationBindingError(
            "authority operation binding set is noncanonical"
        )
    return result
