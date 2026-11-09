"""Derive workload-neutral binding inputs from trusted native platform facts."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass

from .production_native_run_registry import (
    PRODUCTION_NATIVE_RUN_BINDING_SCHEMA_V03,
    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V03,
    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V04,
    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V05,
    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V06,
    ProductionNativeRunRegistryError,
    decode_production_native_run_binding,
    decode_production_native_run_plan,
)
from .schemas.dynamic_authority_bindings import (
    BindingResolutionPhase,
    BindingSourceKind,
    BindingValueProjection,
    DynamicAuthorityBindingPlan,
    TrustedBindingInput,
    TrustedBindingInputSet,
    phase_order,
)
from .schemas.network_operation_records import derive_network_name_identity
from .storage.json_dynamic_authority_bindings import (
    encode_dynamic_authority_binding_plan,
)


_SHA = re.compile(r"^[0-9a-f]{64}$")
NATIVE_IDENTITY_EVIDENCE_SET_SCHEMA_V01 = (
    "ambit.production-native-identity-evidence-set/v0.1"
)


class ProductionNativeAuthorityBindingInputError(ValueError):
    """Raised when native platform facts cannot satisfy a frozen binding plan."""


@dataclass(frozen=True)
class NativeIdentityEvidence:
    projection: BindingValueProjection
    canonical_identities: tuple[str, ...]
    source_artifact_id: str
    source_sha256: str
    trust_domain: str
    resolution_phase: BindingResolutionPhase

    def __post_init__(self) -> None:
        if self.projection not in {
            BindingValueProjection.CONTROLLER_IDENTITIES,
            BindingValueProjection.ALLOCATED_NODE_ADDRESSES,
            BindingValueProjection.RUNTIME_PROCESS_IDENTITIES,
        }:
            raise ProductionNativeAuthorityBindingInputError(
                "supplemental evidence projection is unsupported"
            )
        if (
            not isinstance(self.canonical_identities, tuple)
            or not self.canonical_identities
            or self.canonical_identities
            != tuple(sorted(set(self.canonical_identities)))
            or any(
                not isinstance(item, str)
                or not item.strip()
                or item != item.strip()
                for item in self.canonical_identities
            )
        ):
            raise ProductionNativeAuthorityBindingInputError(
                "supplemental canonical identities are invalid"
            )
        if (
            not isinstance(self.source_artifact_id, str)
            or not self.source_artifact_id.strip()
            or self.source_artifact_id != self.source_artifact_id.strip()
            or not isinstance(self.source_sha256, str)
            or _SHA.fullmatch(self.source_sha256) is None
            or not isinstance(self.trust_domain, str)
            or not self.trust_domain.strip()
            or self.trust_domain != self.trust_domain.strip()
            or not isinstance(self.resolution_phase, BindingResolutionPhase)
            or self.resolution_phase is BindingResolutionPhase.POST_EXECUTION
        ):
            raise ProductionNativeAuthorityBindingInputError(
                "supplemental evidence provenance is invalid"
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


def encode_native_identity_evidence_set(
    evidence: tuple[NativeIdentityEvidence, ...],
) -> bytes:
    _require_canonical_evidence(evidence)
    return _canonical(
        {
            "schema_version": NATIVE_IDENTITY_EVIDENCE_SET_SCHEMA_V01,
            "evidence": [
                {
                    "projection": item.projection.value,
                    "canonical_identities": list(item.canonical_identities),
                    "source_artifact_id": item.source_artifact_id,
                    "source_sha256": item.source_sha256,
                    "trust_domain": item.trust_domain,
                    "resolution_phase": item.resolution_phase.value,
                }
                for item in evidence
            ],
        }
    )


def decode_native_identity_evidence_set(
    payload: bytes,
) -> tuple[NativeIdentityEvidence, ...]:
    fields = {
        "projection",
        "canonical_identities",
        "source_artifact_id",
        "source_sha256",
        "trust_domain",
        "resolution_phase",
    }
    try:
        data = json.loads(payload)
        if (
            not isinstance(data, dict)
            or set(data) != {"schema_version", "evidence"}
            or data["schema_version"]
            != NATIVE_IDENTITY_EVIDENCE_SET_SCHEMA_V01
            or not isinstance(data["evidence"], list)
        ):
            raise ValueError("fields")
        result = tuple(
            NativeIdentityEvidence(
                projection=BindingValueProjection(item["projection"]),
                canonical_identities=tuple(item["canonical_identities"]),
                source_artifact_id=item["source_artifact_id"],
                source_sha256=item["source_sha256"],
                trust_domain=item["trust_domain"],
                resolution_phase=BindingResolutionPhase(
                    item["resolution_phase"]
                ),
            )
            for item in data["evidence"]
            if isinstance(item, dict) and set(item) == fields
        )
        if len(result) != len(data["evidence"]):
            raise ValueError("entry")
        _require_canonical_evidence(result)
    except (
        UnicodeDecodeError,
        json.JSONDecodeError,
        KeyError,
        TypeError,
        ValueError,
    ) as exc:
        raise ProductionNativeAuthorityBindingInputError(
            "native identity evidence set is invalid"
        ) from exc
    if encode_native_identity_evidence_set(result) != payload:
        raise ProductionNativeAuthorityBindingInputError(
            "native identity evidence set is noncanonical"
        )
    return result


def _require_canonical_evidence(
    evidence: tuple[NativeIdentityEvidence, ...],
) -> None:
    if (
        not isinstance(evidence, tuple)
        or any(not isinstance(item, NativeIdentityEvidence) for item in evidence)
        or tuple(item.projection.value for item in evidence)
        != tuple(sorted({item.projection.value for item in evidence}))
    ):
        raise ProductionNativeAuthorityBindingInputError(
            "supplemental evidence must be unique and ordered"
        )


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _source_kind(projection: BindingValueProjection) -> BindingSourceKind:
    if projection is BindingValueProjection.CONTROLLER_IDENTITIES:
        return BindingSourceKind.CONTROLLER_ATTESTATION
    if projection in {
        BindingValueProjection.SLURM_JOB_IDENTITY,
        BindingValueProjection.ALLOCATED_NODE_NAMES,
        BindingValueProjection.ALLOCATED_NODE_ADDRESSES,
    }:
        return BindingSourceKind.SCHEDULER_ALLOCATION
    if projection is BindingValueProjection.RUNTIME_PROCESS_IDENTITIES:
        return BindingSourceKind.RUNTIME_PROCESS_SET
    raise ProductionNativeAuthorityBindingInputError(
        "binding projection is unsupported"
    )


def derive_production_native_authority_binding_inputs(
    *,
    plan: DynamicAuthorityBindingPlan,
    run_plan_payload: bytes,
    run_plan_sha256: str,
    run_binding_payload: bytes,
    run_binding_source_artifact_id: str,
    run_binding_sha256: str,
    run_binding_trust_domain: str,
    supplemental_evidence: tuple[NativeIdentityEvidence, ...],
    run_binding_address_trust_domain: str | None = None,
) -> TrustedBindingInputSet:
    """Project trusted native facts exactly as declared by a frozen plan."""

    if not isinstance(plan, DynamicAuthorityBindingPlan):
        raise ProductionNativeAuthorityBindingInputError("binding plan is invalid")
    if (
        not isinstance(run_binding_payload, bytes)
        or not run_binding_payload
        or not isinstance(run_plan_payload, bytes)
        or not run_plan_payload
        or not isinstance(run_plan_sha256, str)
        or _SHA.fullmatch(run_plan_sha256) is None
        or _sha(run_plan_payload) != run_plan_sha256
        or not isinstance(run_binding_sha256, str)
        or _SHA.fullmatch(run_binding_sha256) is None
        or _sha(run_binding_payload) != run_binding_sha256
        or not isinstance(run_binding_source_artifact_id, str)
        or not run_binding_source_artifact_id.strip()
        or run_binding_source_artifact_id
        != run_binding_source_artifact_id.strip()
        or not isinstance(run_binding_trust_domain, str)
        or not run_binding_trust_domain.strip()
        or run_binding_trust_domain != run_binding_trust_domain.strip()
        or (
            run_binding_address_trust_domain is not None
            and (
                not isinstance(run_binding_address_trust_domain, str)
                or not run_binding_address_trust_domain.strip()
                or run_binding_address_trust_domain
                != run_binding_address_trust_domain.strip()
            )
        )
    ):
        raise ProductionNativeAuthorityBindingInputError(
            "native run binding provenance is invalid"
        )
    try:
        run_plan = decode_production_native_run_plan(run_plan_payload)
        run_binding = decode_production_native_run_binding(run_binding_payload)
    except ProductionNativeRunRegistryError as exc:
        raise ProductionNativeAuthorityBindingInputError(
            "native run binding is invalid"
        ) from exc
    authority_plan_schemas = {
        PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V03,
        PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V04,
        PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V05,
        PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V06,
    }
    attempts = {
        item.ordinal: item
        for item in run_plan.attempts
    }
    attempt = attempts.get(run_binding.attempt_ordinal)
    if (
        run_plan.schema_version not in authority_plan_schemas
        or run_plan.run_id != run_binding.run_id
        or run_plan.cluster_name != run_binding.cluster_name
        or run_plan.execution_uid != run_binding.execution_uid
        or run_plan.task_id != plan.task_id
        or run_plan.task_authority_contract_sha256 != plan.contract_sha256
        or attempt is None
        or attempt.nodes != len(run_binding.allocated_nodes)
        or attempt.mpi_ranks != run_binding.expected_task_count
    ):
        raise ProductionNativeAuthorityBindingInputError(
            "native run plan, binding, task, or contract disagrees"
        )
    _require_canonical_evidence(supplemental_evidence)
    supplemental = {item.projection: item for item in supplemental_evidence}
    used_supplemental: set[BindingValueProjection] = set()
    plan_sha256 = _sha(encode_dynamic_authority_binding_plan(plan))
    values: list[TrustedBindingInput] = []
    for entry in plan.entries:
        projection = entry.value_projection
        if projection is None:
            continue
        expected_kind = _source_kind(projection)
        if entry.source_kind is not expected_kind:
            raise ProductionNativeAuthorityBindingInputError(
                f"binding projection source disagrees: {entry.binding_name}"
            )
        if projection is BindingValueProjection.SLURM_JOB_IDENTITY:
            identities = (
                f"slurm-job:{run_binding.cluster_name}:{run_binding.job_id}",
            )
            phase = BindingResolutionPhase.POST_ALLOCATION
            artifact_id = run_binding_source_artifact_id
            source_sha256 = run_binding_sha256
            trust_domain = run_binding_trust_domain
        elif projection is BindingValueProjection.ALLOCATED_NODE_NAMES:
            identities = tuple(
                sorted(
                    derive_network_name_identity(node.encode("utf-8"))
                    for node in run_binding.allocated_nodes
                )
            )
            phase = BindingResolutionPhase.POST_ALLOCATION
            artifact_id = run_binding_source_artifact_id
            source_sha256 = run_binding_sha256
            trust_domain = run_binding_trust_domain
        elif projection is BindingValueProjection.ALLOCATED_NODE_ADDRESSES:
            if (
                run_binding.schema_version
                != PRODUCTION_NATIVE_RUN_BINDING_SCHEMA_V03
                or run_binding_address_trust_domain is None
            ):
                raise ProductionNativeAuthorityBindingInputError(
                    "scheduler node address binding is absent"
                )
            identities = tuple(
                sorted(
                    identity
                    for _, identity in run_binding.allocated_node_addresses
                )
            )
            phase = BindingResolutionPhase.POST_ALLOCATION
            artifact_id = run_binding_source_artifact_id
            source_sha256 = run_binding_sha256
            trust_domain = run_binding_address_trust_domain
        else:
            evidence = supplemental.get(projection)
            if evidence is None:
                raise ProductionNativeAuthorityBindingInputError(
                    f"required native binding evidence is absent: {entry.binding_name}"
                )
            used_supplemental.add(projection)
            identities = evidence.canonical_identities
            phase = evidence.resolution_phase
            artifact_id = evidence.source_artifact_id
            source_sha256 = evidence.source_sha256
            trust_domain = evidence.trust_domain
        if trust_domain not in entry.trusted_source_domains:
            raise ProductionNativeAuthorityBindingInputError(
                f"native binding trust domain is not admitted: {entry.binding_name}"
            )
        if phase_order(phase) > phase_order(entry.resolution_phase):
            raise ProductionNativeAuthorityBindingInputError(
                "native binding resolved after its declared phase: "
                f"{entry.binding_name}"
            )
        values.append(
            TrustedBindingInput(
                binding_name=entry.binding_name,
                source_kind=entry.source_kind,
                resolution_phase=phase,
                canonical_identities=identities,
                source_artifact_id=artifact_id,
                source_sha256=source_sha256,
                trust_domain=trust_domain,
                value_projection=projection,
            )
        )
    if set(supplemental) != used_supplemental:
        raise ProductionNativeAuthorityBindingInputError(
            "supplemental evidence is not declared by the binding plan"
        )
    return TrustedBindingInputSet(
        run_id=run_binding.run_id,
        task_id=plan.task_id,
        plan_sha256=plan_sha256,
        contract_sha256=plan.contract_sha256,
        inputs=tuple(values),
    )
