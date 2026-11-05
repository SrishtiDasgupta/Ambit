"""Pre-run validation for workload-neutral authority binding profiles."""

from __future__ import annotations

import hashlib

from .schemas.authority_resource_policy import (
    AuthorityResourcePolicyValidationError,
)
from .schemas.dynamic_authority_bindings import (
    BindingSourceKind,
    DynamicAuthorityBindingValidationError,
)
from .schemas.task_authority import TaskAuthorityValidationError
from .storage.json_authority_resource_policy import (
    decode_authority_resource_policy,
)
from .storage.json_dynamic_authority_bindings import (
    decode_dynamic_authority_binding_plan,
)
from .storage.json_task_authority import decode_task_authority_contract


STATUS = "dynamic-authority-binding-profile-qualified"


class DynamicAuthorityBindingProfileError(ValueError):
    """Raised when a pre-run binding profile is incomplete or inconsistent."""


def _leaf_cause(value: BaseException) -> BaseException:
    while value.__cause__ is not None:
        value = value.__cause__
    return value


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _contract_binding_names(contract: object) -> tuple[str, ...]:
    return tuple(
        sorted(
            {
                selector.binding_name
                for rule in contract.rules  # type: ignore[attr-defined]
                for selector in (rule.initiator, rule.resource)
                if selector.binding_name is not None
            }
        )
    )


def validate_dynamic_authority_binding_profile(
    *,
    binding_plan_payload: bytes,
    resource_policy_payload: bytes,
    task_contract_payload: bytes,
) -> dict[str, object]:
    """Validate one complete required-authority profile before execution."""

    try:
        plan = decode_dynamic_authority_binding_plan(binding_plan_payload)
    except DynamicAuthorityBindingValidationError as exc:
        raise DynamicAuthorityBindingProfileError(
            f"authority binding plan is invalid: {exc}"
        ) from exc
    try:
        policy = decode_authority_resource_policy(resource_policy_payload)
    except AuthorityResourcePolicyValidationError as exc:
        cause = _leaf_cause(exc)
        raise DynamicAuthorityBindingProfileError(
            "authority resource policy is invalid: "
            f"{type(cause).__name__}: {cause}"
        ) from exc
    try:
        contract = decode_task_authority_contract(task_contract_payload)
    except TaskAuthorityValidationError as exc:
        raise DynamicAuthorityBindingProfileError(
            f"task authority contract is invalid: {exc}"
        ) from exc

    contract_sha256 = _sha(task_contract_payload)
    policy_sha256 = _sha(resource_policy_payload)
    if (
        plan.task_id != contract.task_id
        or policy.task_id != contract.task_id
        or plan.contract_sha256 != contract_sha256
        or policy.contract_sha256 != contract_sha256
    ):
        raise DynamicAuthorityBindingProfileError(
            "authority binding profile identities disagree"
        )

    contract_binding_names = _contract_binding_names(contract)
    planned_contract_names = tuple(
        entry.binding_name for entry in plan.entries if entry.contract_binding
    )
    if planned_contract_names != contract_binding_names:
        raise DynamicAuthorityBindingProfileError(
            "authority contract binding coverage is incomplete"
        )

    policy_values: dict[str, set[str]] = {}
    for item in (*policy.filesystem_policies, *policy.network_policies):
        policy_values.setdefault(item.binding_name, set()).add(item.logical_identity)
    plan_entries = {entry.binding_name: entry for entry in plan.entries}
    policy_names = {
        entry.binding_name
        for entry in plan.entries
        if entry.source_kind
        in {BindingSourceKind.FILESYSTEM_POLICY, BindingSourceKind.NETWORK_POLICY}
    }
    if set(policy_values) != policy_names:
        raise DynamicAuthorityBindingProfileError(
            "resource policy and binding plan coverage disagree"
        )
    for name in policy_names:
        entry = plan_entries[name]
        if (
            entry.policy_sha256 != policy_sha256
            or set(entry.planned_identities) != policy_values[name]
        ):
            raise DynamicAuthorityBindingProfileError(
                "resource policy and planned binding disagree"
            )

    dependencies = tuple(
        sorted(
            {
                item.peer_address_binding_name
                for item in policy.network_policies
                if item.peer_address_binding_name is not None
            }
        )
    )
    if any(
        name not in plan_entries
        or plan_entries[name].contract_binding
        or plan_entries[name].source_kind
        is not BindingSourceKind.SCHEDULER_ALLOCATION
        for name in dependencies
    ):
        raise DynamicAuthorityBindingProfileError(
            "network policy dependency is not a supplemental scheduler binding"
        )

    return {
        "status": STATUS,
        "task_id": contract.task_id,
        "plan_id": plan.plan_id,
        "binding_plan_sha256": _sha(binding_plan_payload),
        "resource_policy_sha256": policy_sha256,
        "task_contract_sha256": contract_sha256,
        "contract_binding_names": list(contract_binding_names),
        "supplemental_binding_names": [
            entry.binding_name for entry in plan.entries if not entry.contract_binding
        ],
        "static_bindings": {
            entry.binding_name: list(entry.planned_identities)
            for entry in plan.entries
            if entry.source_kind
            in {
                BindingSourceKind.EXACT_IDENTITIES,
                BindingSourceKind.EXECUTABLE_SET,
                BindingSourceKind.CONTAINER_IMAGE_SET,
                BindingSourceKind.FILESYSTEM_POLICY,
                BindingSourceKind.NETWORK_POLICY,
            }
        },
        "verification": "pass",
    }
