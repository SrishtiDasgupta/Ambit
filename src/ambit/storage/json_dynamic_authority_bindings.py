"""Canonical JSON codecs for dynamic authority binding plans and results."""

from __future__ import annotations

import json

from ..schemas.dynamic_authority_bindings import (
    BindingProvenance,
    BindingResolutionPhase,
    BindingSourceKind,
    BindingValueProjection,
    DynamicAuthorityBindingPlan,
    DynamicAuthorityBindingPlanEntry,
    DynamicAuthorityBindings,
    DynamicAuthorityBindingValidationError,
    TrustedBindingInput,
    TrustedBindingInputSet,
)
from .json_task_authority import (
    decode_authority_bindings,
    encode_authority_bindings,
)


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def _exact(value: object, fields: set[str], context: str) -> dict[str, object]:
    if not isinstance(value, dict) or set(value) != fields:
        raise DynamicAuthorityBindingValidationError(f"{context} fields are invalid")
    return value


def encode_dynamic_authority_binding_plan(
    value: DynamicAuthorityBindingPlan,
) -> bytes:
    if not isinstance(value, DynamicAuthorityBindingPlan):
        raise TypeError("value must be a DynamicAuthorityBindingPlan")
    return _canonical(
        {
            "schema_version": value.schema_version,
            "plan_id": value.plan_id,
            "task_id": value.task_id,
            "contract_sha256": value.contract_sha256,
            "profile_id": value.profile_id,
            "entries": [
                {
                    "binding_name": item.binding_name,
                    "contract_binding": item.contract_binding,
                    "source_kind": item.source_kind.value,
                    "resolution_phase": item.resolution_phase.value,
                    "planned_identities": list(item.planned_identities),
                    "policy_sha256": item.policy_sha256,
                    "trusted_source_domains": list(item.trusted_source_domains),
                    "value_projection": (
                        None
                        if item.value_projection is None
                        else item.value_projection.value
                    ),
                }
                for item in value.entries
            ],
        }
    )


def decode_dynamic_authority_binding_plan(
    payload: bytes,
) -> DynamicAuthorityBindingPlan:
    try:
        data = _exact(
            json.loads(payload),
            {
                "schema_version",
                "plan_id",
                "task_id",
                "contract_sha256",
                "profile_id",
                "entries",
            },
            "binding plan",
        )
        entries = data["entries"]
        if not isinstance(entries, list):
            raise DynamicAuthorityBindingValidationError("plan entries are invalid")
        fields = {
            "binding_name",
            "contract_binding",
            "source_kind",
            "resolution_phase",
            "planned_identities",
            "policy_sha256",
            "trusted_source_domains",
            "value_projection",
        }
        result = DynamicAuthorityBindingPlan(
            plan_id=data["plan_id"],  # type: ignore[arg-type]
            task_id=data["task_id"],  # type: ignore[arg-type]
            contract_sha256=data["contract_sha256"],  # type: ignore[arg-type]
            profile_id=data["profile_id"],  # type: ignore[arg-type]
            entries=tuple(
                DynamicAuthorityBindingPlanEntry(
                    binding_name=item["binding_name"],
                    contract_binding=item["contract_binding"],
                    source_kind=BindingSourceKind(item["source_kind"]),
                    resolution_phase=BindingResolutionPhase(
                        item["resolution_phase"]
                    ),
                    planned_identities=tuple(item["planned_identities"]),
                    policy_sha256=item["policy_sha256"],
                    trusted_source_domains=tuple(item["trusted_source_domains"]),
                    value_projection=(
                        None
                        if item["value_projection"] is None
                        else BindingValueProjection(item["value_projection"])
                    ),
                )
                for raw in entries
                for item in [_exact(raw, fields, "plan entry")]
            ),
            schema_version=data["schema_version"],  # type: ignore[arg-type]
        )
    except (
        UnicodeDecodeError,
        json.JSONDecodeError,
        KeyError,
        TypeError,
        ValueError,
    ) as exc:
        raise DynamicAuthorityBindingValidationError(
            "dynamic authority binding plan is invalid"
        ) from exc
    if encode_dynamic_authority_binding_plan(result) != payload:
        raise DynamicAuthorityBindingValidationError(
            "dynamic authority binding plan is noncanonical"
        )
    return result


def encode_dynamic_authority_bindings(value: DynamicAuthorityBindings) -> bytes:
    if not isinstance(value, DynamicAuthorityBindings):
        raise TypeError("value must be DynamicAuthorityBindings")
    return _canonical(
        {
            "schema_version": value.schema_version,
            "run_id": value.run_id,
            "task_id": value.task_id,
            "plan_sha256": value.plan_sha256,
            "contract_sha256": value.contract_sha256,
            "bindings": json.loads(encode_authority_bindings(value.bindings)),
            "provenance": [
                {
                    "binding_name": item.binding_name,
                    "source_kind": item.source_kind.value,
                    "resolution_phase": item.resolution_phase.value,
                    "source_artifact_id": item.source_artifact_id,
                    "source_sha256": item.source_sha256,
                    "trust_domain": item.trust_domain,
                    "canonical_identities": list(item.canonical_identities),
                    "value_projection": (
                        None
                        if item.value_projection is None
                        else item.value_projection.value
                    ),
                }
                for item in value.provenance
            ],
            "unresolved_binding_names": list(value.unresolved_binding_names),
            "complete": value.complete,
        }
    )


def decode_dynamic_authority_bindings(payload: bytes) -> DynamicAuthorityBindings:
    try:
        data = _exact(
            json.loads(payload),
            {
                "schema_version",
                "run_id",
                "task_id",
                "plan_sha256",
                "contract_sha256",
                "bindings",
                "provenance",
                "unresolved_binding_names",
                "complete",
            },
            "dynamic bindings",
        )
        provenance = data["provenance"]
        unresolved = data["unresolved_binding_names"]
        if not isinstance(provenance, list) or not isinstance(unresolved, list):
            raise DynamicAuthorityBindingValidationError(
                "dynamic binding arrays are invalid"
            )
        fields = {
            "binding_name",
            "source_kind",
            "resolution_phase",
            "source_artifact_id",
            "source_sha256",
            "trust_domain",
            "canonical_identities",
            "value_projection",
        }
        result = DynamicAuthorityBindings(
            run_id=data["run_id"],  # type: ignore[arg-type]
            task_id=data["task_id"],  # type: ignore[arg-type]
            plan_sha256=data["plan_sha256"],  # type: ignore[arg-type]
            contract_sha256=data["contract_sha256"],  # type: ignore[arg-type]
            bindings=decode_authority_bindings(_canonical(data["bindings"])),
            provenance=tuple(
                BindingProvenance(
                    binding_name=item["binding_name"],
                    source_kind=BindingSourceKind(item["source_kind"]),
                    resolution_phase=BindingResolutionPhase(
                        item["resolution_phase"]
                    ),
                    source_artifact_id=item["source_artifact_id"],
                    source_sha256=item["source_sha256"],
                    trust_domain=item["trust_domain"],
                    canonical_identities=tuple(item["canonical_identities"]),
                    value_projection=(
                        None
                        if item["value_projection"] is None
                        else BindingValueProjection(item["value_projection"])
                    ),
                )
                for raw in provenance
                for item in [_exact(raw, fields, "binding provenance")]
            ),
            unresolved_binding_names=tuple(unresolved),
            complete=data["complete"],  # type: ignore[arg-type]
            schema_version=data["schema_version"],  # type: ignore[arg-type]
        )
    except (
        UnicodeDecodeError,
        json.JSONDecodeError,
        KeyError,
        TypeError,
        ValueError,
    ) as exc:
        raise DynamicAuthorityBindingValidationError(
            "dynamic authority bindings are invalid"
        ) from exc
    if encode_dynamic_authority_bindings(result) != payload:
        raise DynamicAuthorityBindingValidationError(
            "dynamic authority bindings are noncanonical"
        )
    return result


def encode_trusted_binding_input_set(value: TrustedBindingInputSet) -> bytes:
    if not isinstance(value, TrustedBindingInputSet):
        raise TypeError("value must be a TrustedBindingInputSet")
    return _canonical(
        {
            "schema_version": value.schema_version,
            "run_id": value.run_id,
            "task_id": value.task_id,
            "plan_sha256": value.plan_sha256,
            "contract_sha256": value.contract_sha256,
            "inputs": [
                {
                    "binding_name": item.binding_name,
                    "source_kind": item.source_kind.value,
                    "resolution_phase": item.resolution_phase.value,
                    "canonical_identities": list(item.canonical_identities),
                    "source_artifact_id": item.source_artifact_id,
                    "source_sha256": item.source_sha256,
                    "trust_domain": item.trust_domain,
                    "value_projection": item.value_projection.value,
                }
                for item in value.inputs
            ],
        }
    )


def decode_trusted_binding_input_set(payload: bytes) -> TrustedBindingInputSet:
    try:
        data = _exact(
            json.loads(payload),
            {
                "schema_version",
                "run_id",
                "task_id",
                "plan_sha256",
                "contract_sha256",
                "inputs",
            },
            "trusted binding input set",
        )
        inputs = data["inputs"]
        if not isinstance(inputs, list):
            raise DynamicAuthorityBindingValidationError(
                "trusted binding inputs are invalid"
            )
        fields = {
            "binding_name",
            "source_kind",
            "resolution_phase",
            "canonical_identities",
            "source_artifact_id",
            "source_sha256",
            "trust_domain",
            "value_projection",
        }
        result = TrustedBindingInputSet(
            run_id=data["run_id"],  # type: ignore[arg-type]
            task_id=data["task_id"],  # type: ignore[arg-type]
            plan_sha256=data["plan_sha256"],  # type: ignore[arg-type]
            contract_sha256=data["contract_sha256"],  # type: ignore[arg-type]
            inputs=tuple(
                TrustedBindingInput(
                    binding_name=item["binding_name"],
                    source_kind=BindingSourceKind(item["source_kind"]),
                    resolution_phase=BindingResolutionPhase(item["resolution_phase"]),
                    canonical_identities=tuple(item["canonical_identities"]),
                    source_artifact_id=item["source_artifact_id"],
                    source_sha256=item["source_sha256"],
                    trust_domain=item["trust_domain"],
                    value_projection=BindingValueProjection(
                        item["value_projection"]
                    ),
                )
                for raw in inputs
                for item in [_exact(raw, fields, "trusted binding input")]
            ),
            schema_version=data["schema_version"],  # type: ignore[arg-type]
        )
    except (
        UnicodeDecodeError,
        json.JSONDecodeError,
        KeyError,
        TypeError,
        ValueError,
    ) as exc:
        raise DynamicAuthorityBindingValidationError(
            "trusted binding input set is invalid"
        ) from exc
    if encode_trusted_binding_input_set(result) != payload:
        raise DynamicAuthorityBindingValidationError(
            "trusted binding input set is noncanonical"
        )
    return result
