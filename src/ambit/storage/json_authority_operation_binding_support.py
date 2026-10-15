"""Canonical JSON codec for authority-operation binding support."""

from __future__ import annotations

import json

from ..schemas.authority_operation_binding_support import (
    AUTHORITY_OPERATION_BINDING_SUPPORT_SCHEMA_V01,
    AuthorityOperationBindingSupport,
    AuthorityOperationBindingSupportError,
    AuthorityOperationBindingSupportSet,
)


def encode_authority_operation_binding_support_set(
    value: AuthorityOperationBindingSupportSet,
) -> bytes:
    if not isinstance(value, AuthorityOperationBindingSupportSet):
        raise TypeError("value must be an AuthorityOperationBindingSupportSet")
    document = {
        "schema_version": value.schema_version,
        "run_id": value.run_id,
        "source_operation_stream_sha256": value.source_operation_stream_sha256,
        "source_task_projection_sha256": value.source_task_projection_sha256,
        "supports": [
            {
                "record_id": item.record_id,
                "operation_record_id": item.operation_record_id,
                "operation_source_sequence": item.operation_source_sequence,
                "task_vertex_id": item.task_vertex_id,
                "process_vertex_id": item.process_vertex_id,
                "source_task_id": item.source_task_id,
                "source_process_id": item.source_process_id,
                "reason": item.reason,
            }
            for item in value.supports
        ],
    }
    return (
        json.dumps(
            document,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def decode_authority_operation_binding_support_set(
    payload: bytes,
) -> AuthorityOperationBindingSupportSet:
    try:
        document = json.loads(payload)
        if not isinstance(document, dict) or set(document) != {
            "schema_version",
            "run_id",
            "source_operation_stream_sha256",
            "source_task_projection_sha256",
            "supports",
        }:
            raise ValueError("fields")
        supports = document["supports"]
        if not isinstance(supports, list):
            raise ValueError("supports")
        result = AuthorityOperationBindingSupportSet(
            schema_version=document["schema_version"],
            run_id=document["run_id"],
            source_operation_stream_sha256=document[
                "source_operation_stream_sha256"
            ],
            source_task_projection_sha256=document[
                "source_task_projection_sha256"
            ],
            supports=tuple(
                AuthorityOperationBindingSupport(**item)
                for item in supports
                if isinstance(item, dict)
            ),
        )
    except (
        AttributeError,
        KeyError,
        TypeError,
        ValueError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        AuthorityOperationBindingSupportError,
    ) as exc:
        raise AuthorityOperationBindingSupportError(
            "authority operation binding support is invalid"
        ) from exc
    if len(result.supports) != len(supports):
        raise AuthorityOperationBindingSupportError(
            "authority operation binding support is invalid"
        )
    if encode_authority_operation_binding_support_set(result) != payload:
        raise AuthorityOperationBindingSupportError(
            "authority operation binding support is noncanonical"
        )
    if result.schema_version != AUTHORITY_OPERATION_BINDING_SUPPORT_SCHEMA_V01:
        raise AuthorityOperationBindingSupportError(
            "unsupported binding-support schema"
        )
    return result
