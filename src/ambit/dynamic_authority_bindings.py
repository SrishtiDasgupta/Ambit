"""Materialize workload-neutral authority bindings without observation feedback."""

from __future__ import annotations

import hashlib

from .schemas.dynamic_authority_bindings import (
    BindingProvenance,
    BindingResolutionPhase,
    BindingSourceKind,
    DynamicAuthorityBindingPlan,
    DynamicAuthorityBindings,
    DynamicAuthorityBindingValidationError,
    TrustedBindingInput,
    phase_order,
)
from .schemas.task_authority import (
    AuthorityBinding,
    AuthorityBindings,
    TaskAuthorityValidationError,
)
from .storage.json_dynamic_authority_bindings import (
    encode_dynamic_authority_binding_plan,
)


class DynamicAuthorityBindingError(ValueError):
    """Raised when trusted inputs cannot satisfy a frozen binding plan."""


_STATIC_KINDS = {
    BindingSourceKind.EXACT_IDENTITIES,
    BindingSourceKind.FILESYSTEM_POLICY,
    BindingSourceKind.NETWORK_POLICY,
    BindingSourceKind.EXECUTABLE_SET,
    BindingSourceKind.CONTAINER_IMAGE_SET,
}


def _plan_sha256(plan: DynamicAuthorityBindingPlan) -> str:
    return hashlib.sha256(encode_dynamic_authority_binding_plan(plan)).hexdigest()


def materialize_dynamic_authority_bindings(
    *,
    plan: DynamicAuthorityBindingPlan,
    run_id: str,
    contract_sha256: str,
    trusted_inputs: tuple[TrustedBindingInput, ...],
    contract_binding_names: tuple[str, ...] | None = None,
    require_complete: bool = True,
) -> DynamicAuthorityBindings:
    """Resolve a frozen plan from pre-operation trusted sources.

    Authority observations are deliberately not an admitted source kind. Dynamic
    inputs must resolve no later than the phase declared by the pre-run plan and
    never after execution.
    """

    if not isinstance(plan, DynamicAuthorityBindingPlan):
        raise DynamicAuthorityBindingError("binding plan is invalid")
    if not isinstance(run_id, str) or not run_id.strip() or run_id != run_id.strip():
        raise DynamicAuthorityBindingError("run identity is invalid")
    if contract_sha256 != plan.contract_sha256:
        raise DynamicAuthorityBindingError("contract digest disagrees with plan")
    planned_names = tuple(item.binding_name for item in plan.entries)
    contract_names = tuple(
        item.binding_name for item in plan.entries if item.contract_binding
    )
    if contract_binding_names is not None and (
        contract_binding_names != tuple(sorted(set(contract_binding_names)))
        or contract_binding_names != contract_names
    ):
        raise DynamicAuthorityBindingError("contract binding set disagrees with plan")
    if (
        not isinstance(trusted_inputs, tuple)
        or any(not isinstance(item, TrustedBindingInput) for item in trusted_inputs)
        or tuple(item.binding_name for item in trusted_inputs)
        != tuple(sorted({item.binding_name for item in trusted_inputs}))
    ):
        raise DynamicAuthorityBindingError("trusted inputs must be unique and ordered")
    inputs = {item.binding_name: item for item in trusted_inputs}
    if set(inputs) - set(planned_names):
        raise DynamicAuthorityBindingError("trusted input is not declared by the plan")
    static_input_names = tuple(
        entry.binding_name
        for entry in plan.entries
        if entry.source_kind in _STATIC_KINDS and entry.binding_name in inputs
    )
    if static_input_names:
        raise DynamicAuthorityBindingError(
            "trusted input cannot replace static plan values: "
            + ",".join(static_input_names)
        )

    plan_sha256 = _plan_sha256(plan)
    bindings: list[AuthorityBinding] = []
    provenance: list[BindingProvenance] = []
    unresolved: list[str] = []
    for entry in plan.entries:
        if entry.source_kind in _STATIC_KINDS:
            identities = entry.planned_identities
            source = BindingProvenance(
                binding_name=entry.binding_name,
                source_kind=entry.source_kind,
                resolution_phase=BindingResolutionPhase.PRE_RUN,
                source_artifact_id=plan.plan_id,
                source_sha256=(entry.policy_sha256 or plan_sha256),
                trust_domain="pre-registered-binding-plan",
                canonical_identities=identities,
                value_projection=None,
            )
        else:
            supplied = inputs.get(entry.binding_name)
            if supplied is None:
                unresolved.append(entry.binding_name)
                continue
            if supplied.source_kind is not entry.source_kind:
                raise DynamicAuthorityBindingError(
                    f"binding source kind disagrees: {entry.binding_name}"
                )
            if supplied.value_projection is not entry.value_projection:
                raise DynamicAuthorityBindingError(
                    f"binding value projection disagrees: {entry.binding_name}"
                )
            if (
                supplied.trust_domain == "authority-observation"
                or supplied.source_artifact_id.startswith("authority-observation")
            ):
                raise DynamicAuthorityBindingError(
                    f"observation-derived binding is forbidden: {entry.binding_name}"
                )
            if supplied.trust_domain not in entry.trusted_source_domains:
                raise DynamicAuthorityBindingError(
                    f"binding trust domain is not admitted: {entry.binding_name}"
                )
            if (
                supplied.resolution_phase is BindingResolutionPhase.POST_EXECUTION
                or phase_order(supplied.resolution_phase)
                > phase_order(entry.resolution_phase)
            ):
                raise DynamicAuthorityBindingError(
                    f"binding resolution phase is too late: {entry.binding_name}"
                )
            identities = supplied.canonical_identities
            source = BindingProvenance(
                binding_name=supplied.binding_name,
                source_kind=supplied.source_kind,
                resolution_phase=supplied.resolution_phase,
                source_artifact_id=supplied.source_artifact_id,
                source_sha256=supplied.source_sha256,
                trust_domain=supplied.trust_domain,
                canonical_identities=identities,
                value_projection=supplied.value_projection,
            )
        bindings.append(
            AuthorityBinding(
                binding_name=entry.binding_name,
                canonical_identities=identities,
            )
        )
        provenance.append(source)
    if require_complete and unresolved:
        raise DynamicAuthorityBindingError(
            "required bindings are unresolved: " + ",".join(unresolved)
        )
    try:
        return DynamicAuthorityBindings(
            run_id=run_id,
            task_id=plan.task_id,
            plan_sha256=plan_sha256,
            contract_sha256=contract_sha256,
            bindings=AuthorityBindings(run_id=run_id, values=tuple(bindings)),
            provenance=tuple(provenance),
            unresolved_binding_names=tuple(unresolved),
            complete=not unresolved,
        )
    except (
        DynamicAuthorityBindingValidationError,
        TaskAuthorityValidationError,
    ) as exc:
        raise DynamicAuthorityBindingError(
            "materialized authority bindings are invalid"
        ) from exc
