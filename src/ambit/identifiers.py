"""Opaque run IDs and deterministic identities for derived AMBIT artifacts."""

from __future__ import annotations

import hashlib
import json
import math
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any


class IdentityValidationError(ValueError):
    """Raised when identity input cannot be represented canonically."""


def _require_text(field_name: str, value: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise IdentityValidationError(f"{field_name} must be a non-empty string")


@dataclass(frozen=True, order=True)
class RawEvidenceReference:
    """Exact native record location within one sealed raw artifact."""

    artifact_id: str
    record_locator: str

    def __post_init__(self) -> None:
        _require_text("artifact_id", self.artifact_id)
        _require_text("record_locator", self.record_locator)


def new_run_id() -> str:
    """Return a canonical random UUID4 for a newly created run."""

    return str(uuid.uuid4())


def _validate_json_value(value: Any, location: str = "content") -> None:
    if value is None or isinstance(value, (str, bool, int)):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise IdentityValidationError(f"{location} contains a non-finite float")
        return
    if isinstance(value, Mapping):
        for key, child in value.items():
            if not isinstance(key, str):
                raise IdentityValidationError(
                    f"{location} contains a non-string mapping key"
                )
            _validate_json_value(child, f"{location}.{key}")
        return
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        for index, child in enumerate(value):
            _validate_json_value(child, f"{location}[{index}]")
        return
    raise IdentityValidationError(
        f"{location} contains unsupported value type {type(value).__name__}"
    )


def _identity(prefix: str, payload: Mapping[str, Any]) -> str:
    _validate_json_value(payload)
    try:
        encoded = json.dumps(
            payload,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise IdentityValidationError("identity input is not canonical JSON") from exc
    return f"{prefix}-sha256:{hashlib.sha256(encoded).hexdigest()}"


def _evidence_payload(
    evidence: tuple[RawEvidenceReference, ...],
) -> list[dict[str, str]]:
    if not evidence:
        raise IdentityValidationError(
            "canonical record identity requires raw evidence"
        )
    if len(evidence) != len(set(evidence)):
        raise IdentityValidationError("duplicate raw evidence reference")
    return [
        {
            "artifact_id": item.artifact_id,
            "record_locator": item.record_locator,
        }
        for item in sorted(evidence)
    ]


def canonical_record_id(
    *,
    schema_version: str,
    producer_version: str,
    content: Mapping[str, Any],
    evidence: tuple[RawEvidenceReference, ...],
) -> str:
    """Derive a reproducible identity for one canonical record."""

    _require_text("schema_version", schema_version)
    _require_text("producer_version", producer_version)
    if not isinstance(content, Mapping):
        raise IdentityValidationError("content must be a mapping")
    return _identity(
        "record",
        {
            "schema_version": schema_version,
            "producer_version": producer_version,
            "content": content,
            "evidence": _evidence_payload(evidence),
        },
    )


def classification_id(
    *,
    operation_record_id: str,
    contract_version: str,
    state_reconstructor_version: str,
    classifier_version: str,
    decision: str,
    matched_rule: str | None,
) -> str:
    """Derive an identity for one versioned interpretation of an operation."""

    for field_name, value in (
        ("operation_record_id", operation_record_id),
        ("contract_version", contract_version),
        ("state_reconstructor_version", state_reconstructor_version),
        ("classifier_version", classifier_version),
        ("decision", decision),
    ):
        _require_text(field_name, value)
    if matched_rule is not None:
        _require_text("matched_rule", matched_rule)
    return _identity(
        "classification",
        {
            "operation_record_id": operation_record_id,
            "contract_version": contract_version,
            "state_reconstructor_version": state_reconstructor_version,
            "classifier_version": classifier_version,
            "decision": decision,
            "matched_rule": matched_rule,
        },
    )


def graph_vertex_id(
    *,
    run_id: str,
    vertex_type: str,
    canonical_identity: str,
    graph_builder_version: str,
    certainty: str,
    derivation_rule: str,
    support_references: tuple[str, ...],
) -> str:
    """Derive a run-scoped graph vertex identity."""

    for field_name, value in (
        ("run_id", run_id),
        ("vertex_type", vertex_type),
        ("canonical_identity", canonical_identity),
        ("graph_builder_version", graph_builder_version),
        ("certainty", certainty),
        ("derivation_rule", derivation_rule),
    ):
        _require_text(field_name, value)
    if not support_references:
        raise IdentityValidationError("graph vertex requires support references")
    for reference in support_references:
        _require_text("support_reference", reference)
    if len(support_references) != len(set(support_references)):
        raise IdentityValidationError("duplicate graph vertex support reference")
    return _identity(
        "vertex",
        {
            "run_id": run_id,
            "vertex_type": vertex_type,
            "canonical_identity": canonical_identity,
            "graph_builder_version": graph_builder_version,
            "certainty": certainty,
            "derivation_rule": derivation_rule,
            "support_references": sorted(support_references),
        },
    )


def graph_edge_id(
    *,
    run_id: str,
    source_vertex_id: str,
    relationship: str,
    target_vertex_id: str,
    graph_builder_version: str,
    certainty: str,
    derivation_rule: str,
    support_references: tuple[str, ...],
) -> str:
    """Derive a graph edge identity from endpoints and explicit provenance."""

    for field_name, value in (
        ("run_id", run_id),
        ("source_vertex_id", source_vertex_id),
        ("relationship", relationship),
        ("target_vertex_id", target_vertex_id),
        ("graph_builder_version", graph_builder_version),
        ("certainty", certainty),
        ("derivation_rule", derivation_rule),
    ):
        _require_text(field_name, value)
    if not support_references:
        raise IdentityValidationError("graph edge requires support references")
    for reference in support_references:
        _require_text("support_reference", reference)
    if len(support_references) != len(set(support_references)):
        raise IdentityValidationError("duplicate graph edge support reference")
    return _identity(
        "edge",
        {
            "run_id": run_id,
            "source_vertex_id": source_vertex_id,
            "relationship": relationship,
            "target_vertex_id": target_vertex_id,
            "graph_builder_version": graph_builder_version,
            "certainty": certainty,
            "derivation_rule": derivation_rule,
            "support_references": sorted(support_references),
        },
    )
