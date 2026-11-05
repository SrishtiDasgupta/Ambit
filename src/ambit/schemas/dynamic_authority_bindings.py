"""Workload-neutral plans and provenance for dynamic authority bindings."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass

from .task_authority import AuthorityBindings


DYNAMIC_AUTHORITY_BINDING_PLAN_SCHEMA_V01 = (
    "ambit.dynamic-authority-binding-plan/v0.1"
)
DYNAMIC_AUTHORITY_BINDINGS_SCHEMA_V01 = "ambit.dynamic-authority-bindings/v0.1"
TRUSTED_BINDING_INPUT_SET_SCHEMA_V01 = "ambit.trusted-binding-input-set/v0.1"
DYNAMIC_AUTHORITY_BINDING_PLAN_SCHEMA_V02 = (
    "ambit.dynamic-authority-binding-plan/v0.2"
)
DYNAMIC_AUTHORITY_BINDINGS_SCHEMA_V02 = "ambit.dynamic-authority-bindings/v0.2"
TRUSTED_BINDING_INPUT_SET_SCHEMA_V02 = "ambit.trusted-binding-input-set/v0.2"
_SHA = re.compile(r"^[0-9a-f]{64}$")
_TOKEN = re.compile(r"^[a-z][a-z0-9_.:-]*$")


class DynamicAuthorityBindingValidationError(ValueError):
    """Raised when a binding plan or materialization is ambiguous."""


class BindingResolutionPhase(str, enum.Enum):
    PRE_RUN = "pre-run"
    POST_ALLOCATION = "post-allocation"
    PRE_EXECUTION = "pre-execution"
    POST_EXECUTION = "post-execution"


class BindingSourceKind(str, enum.Enum):
    EXACT_IDENTITIES = "exact-identities"
    FILESYSTEM_POLICY = "filesystem-policy"
    NETWORK_POLICY = "network-policy"
    EXECUTABLE_SET = "executable-set"
    CONTAINER_IMAGE_SET = "container-image-set"
    CONTROLLER_ATTESTATION = "controller-attestation"
    SCHEDULER_ALLOCATION = "scheduler-allocation"
    RUNTIME_PROCESS_SET = "runtime-process-set"


class BindingValueProjection(str, enum.Enum):
    CONTROLLER_IDENTITIES = "controller-identities"
    SLURM_JOB_IDENTITY = "slurm-job-identity"
    ALLOCATED_NODE_NAMES = "allocated-node-names"
    ALLOCATED_NODE_ADDRESSES = "allocated-node-addresses"
    RUNTIME_PROCESS_IDENTITIES = "runtime-process-identities"


_PHASE_ORDER = {
    BindingResolutionPhase.PRE_RUN: 0,
    BindingResolutionPhase.POST_ALLOCATION: 1,
    BindingResolutionPhase.PRE_EXECUTION: 2,
    BindingResolutionPhase.POST_EXECUTION: 3,
}


_PROJECTIONS_BY_SOURCE = {
    BindingSourceKind.CONTROLLER_ATTESTATION: {
        BindingValueProjection.CONTROLLER_IDENTITIES,
    },
    BindingSourceKind.SCHEDULER_ALLOCATION: {
        BindingValueProjection.SLURM_JOB_IDENTITY,
        BindingValueProjection.ALLOCATED_NODE_NAMES,
        BindingValueProjection.ALLOCATED_NODE_ADDRESSES,
    },
    BindingSourceKind.RUNTIME_PROCESS_SET: {
        BindingValueProjection.RUNTIME_PROCESS_IDENTITIES,
    },
}


def phase_order(value: BindingResolutionPhase) -> int:
    if not isinstance(value, BindingResolutionPhase):
        raise DynamicAuthorityBindingValidationError("resolution phase is invalid")
    return _PHASE_ORDER[value]


def _text(value: object, field: str) -> None:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise DynamicAuthorityBindingValidationError(
            f"{field} must be canonical text"
        )


def _token(value: object, field: str) -> None:
    if not isinstance(value, str) or _TOKEN.fullmatch(value) is None:
        raise DynamicAuthorityBindingValidationError(
            f"{field} must be a canonical token"
        )


def _sha(value: object, field: str) -> None:
    if not isinstance(value, str) or _SHA.fullmatch(value) is None:
        raise DynamicAuthorityBindingValidationError(f"{field} must be SHA-256")


def _identities(value: tuple[str, ...], *, allow_empty: bool) -> None:
    if (
        not isinstance(value, tuple)
        or (not allow_empty and not value)
        or value != tuple(sorted(set(value)))
    ):
        raise DynamicAuthorityBindingValidationError(
            "canonical identities must be unique and ordered"
        )
    for item in value:
        _text(item, "canonical identity")


@dataclass(frozen=True)
class DynamicAuthorityBindingPlanEntry:
    binding_name: str
    contract_binding: bool
    source_kind: BindingSourceKind
    resolution_phase: BindingResolutionPhase
    planned_identities: tuple[str, ...]
    policy_sha256: str | None
    trusted_source_domains: tuple[str, ...]
    value_projection: BindingValueProjection | None

    def __post_init__(self) -> None:
        _token(self.binding_name, "binding_name")
        if not isinstance(self.contract_binding, bool):
            raise DynamicAuthorityBindingValidationError(
                "contract_binding must be boolean"
            )
        if not isinstance(self.source_kind, BindingSourceKind):
            raise DynamicAuthorityBindingValidationError("source kind is invalid")
        if self.value_projection is not None and not isinstance(
            self.value_projection, BindingValueProjection
        ):
            raise DynamicAuthorityBindingValidationError(
                "binding value projection is invalid"
            )
        phase_order(self.resolution_phase)
        _identities(self.planned_identities, allow_empty=True)
        policy_kind = self.source_kind in {
            BindingSourceKind.FILESYSTEM_POLICY,
            BindingSourceKind.NETWORK_POLICY,
        }
        static_kind = self.source_kind in {
            BindingSourceKind.EXACT_IDENTITIES,
            BindingSourceKind.FILESYSTEM_POLICY,
            BindingSourceKind.NETWORK_POLICY,
            BindingSourceKind.EXECUTABLE_SET,
            BindingSourceKind.CONTAINER_IMAGE_SET,
        }
        if static_kind and not self.planned_identities:
            raise DynamicAuthorityBindingValidationError(
                "static binding requires planned identities"
            )
        if not static_kind and self.planned_identities:
            raise DynamicAuthorityBindingValidationError(
                "dynamic binding forbids planned identities"
            )
        if policy_kind:
            if self.policy_sha256 is None:
                raise DynamicAuthorityBindingValidationError(
                    "policy binding requires a policy digest"
                )
            _sha(self.policy_sha256, "policy_sha256")
        elif self.policy_sha256 is not None:
            raise DynamicAuthorityBindingValidationError(
                "non-policy binding forbids a policy digest"
            )
        if static_kind and self.resolution_phase is not BindingResolutionPhase.PRE_RUN:
            raise DynamicAuthorityBindingValidationError(
                "static binding must resolve before the run"
            )
        if (
            not isinstance(self.trusted_source_domains, tuple)
            or self.trusted_source_domains
            != tuple(sorted(set(self.trusted_source_domains)))
            or any(
                not isinstance(item, str)
                or not item.strip()
                or item != item.strip()
                for item in self.trusted_source_domains
            )
        ):
            raise DynamicAuthorityBindingValidationError(
                "trusted source domains must be unique and ordered"
            )
        if static_kind and self.trusted_source_domains:
            raise DynamicAuthorityBindingValidationError(
                "static binding forbids trusted source domains"
            )
        if not static_kind and not self.trusted_source_domains:
            raise DynamicAuthorityBindingValidationError(
                "dynamic binding requires trusted source domains"
            )
        if static_kind and self.value_projection is not None:
            raise DynamicAuthorityBindingValidationError(
                "static binding forbids a value projection"
            )
        if not static_kind and self.value_projection not in _PROJECTIONS_BY_SOURCE[
            self.source_kind
        ]:
            raise DynamicAuthorityBindingValidationError(
                "binding value projection disagrees with source kind"
            )
        if self.resolution_phase is BindingResolutionPhase.POST_EXECUTION:
            raise DynamicAuthorityBindingValidationError(
                "binding plans cannot authorize post-execution resolution"
            )


@dataclass(frozen=True)
class DynamicAuthorityBindingPlan:
    plan_id: str
    task_id: str
    contract_sha256: str
    profile_id: str
    entries: tuple[DynamicAuthorityBindingPlanEntry, ...]
    schema_version: str = DYNAMIC_AUTHORITY_BINDING_PLAN_SCHEMA_V02

    def __post_init__(self) -> None:
        for value, field in (
            (self.plan_id, "plan_id"),
            (self.task_id, "task_id"),
            (self.profile_id, "profile_id"),
        ):
            _text(value, field)
        _sha(self.contract_sha256, "contract_sha256")
        if (
            not isinstance(self.entries, tuple)
            or not self.entries
            or any(
                not isinstance(item, DynamicAuthorityBindingPlanEntry)
                for item in self.entries
            )
            or tuple(item.binding_name for item in self.entries)
            != tuple(sorted({item.binding_name for item in self.entries}))
        ):
            raise DynamicAuthorityBindingValidationError(
                "binding plan entries must be unique and ordered"
            )
        if self.schema_version != DYNAMIC_AUTHORITY_BINDING_PLAN_SCHEMA_V02:
            raise DynamicAuthorityBindingValidationError("unsupported plan schema")


@dataclass(frozen=True)
class TrustedBindingInput:
    binding_name: str
    source_kind: BindingSourceKind
    resolution_phase: BindingResolutionPhase
    canonical_identities: tuple[str, ...]
    source_artifact_id: str
    source_sha256: str
    trust_domain: str
    value_projection: BindingValueProjection

    def __post_init__(self) -> None:
        _token(self.binding_name, "binding_name")
        if not isinstance(self.source_kind, BindingSourceKind):
            raise DynamicAuthorityBindingValidationError("source kind is invalid")
        if self.value_projection not in _PROJECTIONS_BY_SOURCE.get(
            self.source_kind, set()
        ):
            raise DynamicAuthorityBindingValidationError(
                "trusted input projection disagrees with source kind"
            )
        phase_order(self.resolution_phase)
        _identities(self.canonical_identities, allow_empty=False)
        _text(self.source_artifact_id, "source_artifact_id")
        _sha(self.source_sha256, "source_sha256")
        _text(self.trust_domain, "trust_domain")


@dataclass(frozen=True)
class TrustedBindingInputSet:
    run_id: str
    task_id: str
    plan_sha256: str
    contract_sha256: str
    inputs: tuple[TrustedBindingInput, ...]
    schema_version: str = TRUSTED_BINDING_INPUT_SET_SCHEMA_V02

    def __post_init__(self) -> None:
        _text(self.run_id, "run_id")
        _text(self.task_id, "task_id")
        _sha(self.plan_sha256, "plan_sha256")
        _sha(self.contract_sha256, "contract_sha256")
        if (
            not isinstance(self.inputs, tuple)
            or any(not isinstance(item, TrustedBindingInput) for item in self.inputs)
            or tuple(item.binding_name for item in self.inputs)
            != tuple(sorted({item.binding_name for item in self.inputs}))
        ):
            raise DynamicAuthorityBindingValidationError(
                "trusted binding inputs must be unique and ordered"
            )
        if self.schema_version != TRUSTED_BINDING_INPUT_SET_SCHEMA_V02:
            raise DynamicAuthorityBindingValidationError(
                "unsupported trusted binding input schema"
            )


@dataclass(frozen=True)
class BindingProvenance:
    binding_name: str
    source_kind: BindingSourceKind
    resolution_phase: BindingResolutionPhase
    source_artifact_id: str
    source_sha256: str
    trust_domain: str
    canonical_identities: tuple[str, ...]
    value_projection: BindingValueProjection | None

    def __post_init__(self) -> None:
        _token(self.binding_name, "binding_name")
        if not isinstance(self.source_kind, BindingSourceKind):
            raise DynamicAuthorityBindingValidationError("source kind is invalid")
        phase_order(self.resolution_phase)
        _identities(self.canonical_identities, allow_empty=False)
        _text(self.source_artifact_id, "source_artifact_id")
        _sha(self.source_sha256, "source_sha256")
        _text(self.trust_domain, "trust_domain")
        expected = _PROJECTIONS_BY_SOURCE.get(self.source_kind)
        if (expected is None and self.value_projection is not None) or (
            expected is not None and self.value_projection not in expected
        ):
            raise DynamicAuthorityBindingValidationError(
                "binding provenance projection disagrees with source kind"
            )


@dataclass(frozen=True)
class DynamicAuthorityBindings:
    run_id: str
    task_id: str
    plan_sha256: str
    contract_sha256: str
    bindings: AuthorityBindings
    provenance: tuple[BindingProvenance, ...]
    unresolved_binding_names: tuple[str, ...]
    complete: bool
    schema_version: str = DYNAMIC_AUTHORITY_BINDINGS_SCHEMA_V02

    def __post_init__(self) -> None:
        _text(self.run_id, "run_id")
        _text(self.task_id, "task_id")
        _sha(self.plan_sha256, "plan_sha256")
        _sha(self.contract_sha256, "contract_sha256")
        if not isinstance(self.bindings, AuthorityBindings) or (
            self.bindings.run_id != self.run_id
        ):
            raise DynamicAuthorityBindingValidationError("bindings disagree with run")
        if (
            not isinstance(self.provenance, tuple)
            or any(not isinstance(item, BindingProvenance) for item in self.provenance)
            or tuple(item.binding_name for item in self.provenance)
            != tuple(sorted({item.binding_name for item in self.provenance}))
        ):
            raise DynamicAuthorityBindingValidationError(
                "binding provenance must be unique and ordered"
            )
        bound_names = tuple(item.binding_name for item in self.bindings.values)
        provenance_names = tuple(item.binding_name for item in self.provenance)
        if bound_names != provenance_names:
            raise DynamicAuthorityBindingValidationError(
                "bindings and provenance disagree"
            )
        if (
            not isinstance(self.unresolved_binding_names, tuple)
            or self.unresolved_binding_names
            != tuple(sorted(set(self.unresolved_binding_names)))
            or set(self.unresolved_binding_names) & set(bound_names)
        ):
            raise DynamicAuthorityBindingValidationError(
                "unresolved binding names are invalid"
            )
        if not isinstance(self.complete, bool) or self.complete != (
            not self.unresolved_binding_names
        ):
            raise DynamicAuthorityBindingValidationError(
                "binding completeness disagrees"
            )
        if self.schema_version != DYNAMIC_AUTHORITY_BINDINGS_SCHEMA_V02:
            raise DynamicAuthorityBindingValidationError("unsupported result schema")
