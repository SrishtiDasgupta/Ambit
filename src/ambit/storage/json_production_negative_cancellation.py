"""Canonical JSON codec for N05 pre-release cancellation evidence."""

from __future__ import annotations

import json

from ..schemas.production_negative_cancellation import (
    PRODUCTION_NEGATIVE_CANCELLATION_EVIDENCE_SCHEMA_V01,
    ProductionNegativeCancellationEvidence,
    ProductionNegativeCancellationValidationError,
)


class ProductionNegativeCancellationDecodeError(ValueError):
    """Raised when an N05 receipt is invalid or noncanonical."""


_FIELDS = {
    "schema_version",
    "run_id",
    "job_id",
    "step_id",
    "workload_ready_sha256",
    "cleanup_reason",
    "owner_order",
    "stopped_owners",
    "already_inactive_owners",
    "failed_owners",
    "trusted_release_absent",
    "barrier_release_absent",
    "scancel_path",
    "scancel_sha256",
    "scancel_argv",
    "scancel_exit_code",
    "scancel_stdout_sha256",
    "scancel_stdout_size_bytes",
    "scancel_stderr_sha256",
    "scancel_stderr_size_bytes",
    "terminal_accounting_sha256",
    "terminal_native_states",
}


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def encode_production_negative_cancellation_evidence(
    value: ProductionNegativeCancellationEvidence,
) -> bytes:
    if not isinstance(value, ProductionNegativeCancellationEvidence):
        raise TypeError("value must be ProductionNegativeCancellationEvidence")
    return _canonical(
        {
            "schema_version": value.schema_version,
            "run_id": value.run_id,
            "job_id": value.job_id,
            "step_id": value.step_id,
            "workload_ready_sha256": value.workload_ready_sha256,
            "cleanup_reason": value.cleanup_reason,
            "owner_order": list(value.owner_order),
            "stopped_owners": list(value.stopped_owners),
            "already_inactive_owners": list(value.already_inactive_owners),
            "failed_owners": list(value.failed_owners),
            "trusted_release_absent": value.trusted_release_absent,
            "barrier_release_absent": value.barrier_release_absent,
            "scancel_path": value.scancel_path,
            "scancel_sha256": value.scancel_sha256,
            "scancel_argv": list(value.scancel_argv),
            "scancel_exit_code": value.scancel_exit_code,
            "scancel_stdout_sha256": value.scancel_stdout_sha256,
            "scancel_stdout_size_bytes": value.scancel_stdout_size_bytes,
            "scancel_stderr_sha256": value.scancel_stderr_sha256,
            "scancel_stderr_size_bytes": value.scancel_stderr_size_bytes,
            "terminal_accounting_sha256": value.terminal_accounting_sha256,
            "terminal_native_states": list(value.terminal_native_states),
        }
    )


def decode_production_negative_cancellation_evidence(
    payload: bytes,
) -> ProductionNegativeCancellationEvidence:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        document = json.loads(payload)
        if (
            not isinstance(document, dict)
            or set(document) != _FIELDS
            or document["schema_version"]
            != PRODUCTION_NEGATIVE_CANCELLATION_EVIDENCE_SCHEMA_V01
        ):
            raise ValueError("field set")
        result = ProductionNegativeCancellationEvidence(
            run_id=document["run_id"],
            job_id=document["job_id"],
            step_id=document["step_id"],
            workload_ready_sha256=document["workload_ready_sha256"],
            cleanup_reason=document["cleanup_reason"],
            owner_order=tuple(document["owner_order"]),
            stopped_owners=tuple(document["stopped_owners"]),
            already_inactive_owners=tuple(document["already_inactive_owners"]),
            failed_owners=tuple(document["failed_owners"]),
            trusted_release_absent=document["trusted_release_absent"],
            barrier_release_absent=document["barrier_release_absent"],
            scancel_path=document["scancel_path"],
            scancel_sha256=document["scancel_sha256"],
            scancel_argv=tuple(document["scancel_argv"]),
            scancel_exit_code=document["scancel_exit_code"],
            scancel_stdout_sha256=document["scancel_stdout_sha256"],
            scancel_stdout_size_bytes=document["scancel_stdout_size_bytes"],
            scancel_stderr_sha256=document["scancel_stderr_sha256"],
            scancel_stderr_size_bytes=document["scancel_stderr_size_bytes"],
            terminal_accounting_sha256=document["terminal_accounting_sha256"],
            terminal_native_states=tuple(document["terminal_native_states"]),
            schema_version=document["schema_version"],
        )
    except (
        KeyError,
        TypeError,
        ValueError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        ProductionNegativeCancellationValidationError,
    ) as exc:
        raise ProductionNegativeCancellationDecodeError(
            "production negative cancellation evidence is invalid"
        ) from exc
    if encode_production_negative_cancellation_evidence(result) != payload:
        raise ProductionNegativeCancellationDecodeError(
            "production negative cancellation evidence is noncanonical"
        )
    return result
