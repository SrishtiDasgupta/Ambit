"""Source-neutral interpretation of replayed controller scheduler evidence.

This is decision logic, not a source verifier or an admission API. Production
callers must independently replay sources and join their exact capture identities
first. The supported sources establish selected facts, not a complete scheduler
request inventory. Native exec/transport success never supplies RPC semantics.
"""
from __future__ import annotations

from dataclasses import dataclass
import re


SCHEMA = "ambit.scheduler-evidence-coverage/v0.2"
_OPERATIONS = ("submit", "query", "cancel")
_OUTCOMES = ("succeeded", "failed", "unknown")
_NATIVE_SCOPES = {
    "native-executable-capture": "captured-successful-executions",
    "native-network-capture": "captured-dns-and-socket-operations",
}


@dataclass(frozen=True)
class NativeSchedulerEvidence:
    """Supporting capture facts; no assertion of scheduler-operation identity."""

    source_kind: str
    manifest_sha256: str
    observation_count: int
    channel_clean: bool
    unresolved_identity_count: int | None

    def __post_init__(self) -> None:
        if self.source_kind not in _NATIVE_SCOPES:
            raise ValueError("unsupported scheduler evidence source kind")
        if (not isinstance(self.manifest_sha256, str)
                or re.fullmatch(r"[0-9a-f]{64}", self.manifest_sha256) is None):
            raise ValueError("scheduler evidence source digest is invalid")
        if type(self.observation_count) is not int or self.observation_count < 0:
            raise ValueError("scheduler evidence observation count is invalid")
        if type(self.channel_clean) is not bool:
            raise ValueError("scheduler evidence source health is invalid")
        if self.unresolved_identity_count is not None and (
            type(self.unresolved_identity_count) is not int
            or not 0 <= self.unresolved_identity_count <= self.observation_count
        ):
            raise ValueError("scheduler evidence unresolved identity count is invalid")

    def document(self) -> dict[str, object]:
        return {
            "source_kind": self.source_kind,
            "manifest_sha256": self.manifest_sha256,
            "scope": _NATIVE_SCOPES[self.source_kind],
            "observation_count": self.observation_count,
            "channel_clean": self.channel_clean,
            "unresolved_identity_count": self.unresolved_identity_count,
            "scheduler_operation_semantics": "not-established",
            "scheduler_outcome_semantics": "not-established",
            "complete_scheduler_inventory": False,
        }


def _gateway_operations(gateway: dict[str, object]) -> list[dict[str, object]]:
    if (not isinstance(gateway, dict)
            or gateway.get("schema_version") != "ambit.controller-scheduler-coverage/v0.2"
            or gateway.get("scope") != "selected-controller-gateway-operations"
            or gateway.get("operation_inventory_complete") is not False
            or gateway.get("not_applicable_established") is not False):
        raise ValueError("scheduler gateway adapter scope is unsupported")
    operations = gateway.get("operations")
    if not isinstance(operations, list):
        raise ValueError("scheduler gateway adapter operations are invalid")
    seen: set[tuple[str, object]] = set()
    for row in operations:
        if (not isinstance(row, dict) or row.get("operation") not in _OPERATIONS
                or row.get("outcome") not in _OUTCOMES
                or row.get("status") not in ("confirmed", "unresolved")):
            raise ValueError("scheduler gateway adapter operation semantics are invalid")
        for key in ("operation_id", "source_sequence", "source_operation_record_id", "bound_operation_record_id"):
            value = row.get(key)
            if ((key == "source_sequence" and (type(value) is not int or value < 1))
                    or (key != "source_sequence" and (not isinstance(value, str) or not value))):
                raise ValueError("scheduler gateway adapter operation identity is invalid")
            identity = (key, value)
            if identity in seen:
                raise ValueError("duplicate scheduler evidence operation")
            seen.add(identity)
    return [dict(row) for row in operations]


def assess_scheduler_evidence(
    *, native_sources: tuple[NativeSchedulerEvidence, ...] = (),
    gateway: dict[str, object] | None = None,
    native_rpc: dict[str, object] | None = None,
) -> dict[str, object]:
    """Describe proven facts and missing capabilities without requiring a gateway.

    Empty captures, absence of registrations and absence of selected executables
    cannot establish non-applicability. No current adapter proves all request paths,
    including rejected requests and library calls; those gaps remain explicit for
    each operation. New evidence adapters need semantic replay and qualification,
    not a caller-supplied completeness flag.
    """
    if (not isinstance(native_sources, tuple)
            or any(not isinstance(item, NativeSchedulerEvidence) for item in native_sources)):
        raise ValueError("scheduler native source inventory is invalid")
    if len({item.source_kind for item in native_sources}) != len(native_sources):
        raise ValueError("duplicate scheduler native evidence source")
    sources = [item.document() for item in sorted(native_sources, key=lambda item: item.source_kind)]
    operations = [] if gateway is None else _gateway_operations(gateway)
    adapter = None
    blockers = set()
    rpc_applicable = False
    if native_rpc is not None:
        if (native_rpc.get('schema_version') != 'ambit.controller-scheduler-rpc/v0.1'
                or native_rpc.get('scope') != 'pinned-slurm-library-decoded-requests'
                or native_rpc.get('operation_inventory_complete') is not False
                or not isinstance(native_rpc.get('operations'), list)):
            raise ValueError('scheduler RPC adapter scope is unsupported')
        rows = native_rpc['operations']
        if (len(rows) != native_rpc['observation_count']
                or len({row['observation_id'] for row in rows}) != len(rows)):
            raise ValueError('scheduler RPC observation inventory disagrees')
        rpc_applicable = any(row['workflow_attribution'] == 'confirmed'
                             and row['operation'] != 'unknown' for row in rows)
        if native_rpc['unresolved_observation_count']:
            blockers.add('scheduler-rpc-workflow-attribution-unresolved')
        if native_rpc['unknown_outcome_count']:
            blockers.add('scheduler-rpc-outcome-unknown')
        if any(row['operation'] == 'unknown' for row in rows):
            blockers.add('scheduler-rpc-operation-unknown')
        if native_rpc['client_transport_failures']:
            blockers.add('scheduler-rpc-transport-failure-semantics-unresolved')
        sources.append({'source_kind': 'native-scheduler-rpc', 'scope': native_rpc['scope'],
                        'manifest_sha256': native_rpc['manifest_sha256'],
                        'observation_count': len(rows), 'complete_scheduler_inventory': False})
    if any(not item.channel_clean or (item.unresolved_identity_count or 0) > 0 for item in native_sources):
        blockers.add("scheduler-supporting-source-incomplete")
    if gateway is not None:
        # Registration checks describe only this optional adapter's selected
        # inventory. Their absence is never a universal admission failure.
        adapter = {key: gateway[key] for key in (
            "scope", "registered_inventory_closed", "registered_attempt_count",
            "pending_registered_attempt_count", "omitted_registered_sequences",
            "registered_attempts_reconciled",
        )}
        if adapter["registered_inventory_closed"] is True and (
            adapter["pending_registered_attempt_count"] != 0
            or adapter["omitted_registered_sequences"]
            or adapter["registered_attempts_reconciled"] is not True
        ):
            blockers.add("gateway-adapter-incomplete")
        sources.append({
            "source_kind": "reconciled-scheduler-operations",
            "scope": gateway["scope"],
            "manifest_sha256s": sorted({row["reconciliation_manifest_sha256"] for row in operations}),
            "observation_count": len(operations),
            "scheduler_operation_semantics": "selected-operations-only",
            "scheduler_outcome_semantics": "selected-operations-only",
            "complete_scheduler_inventory": False,
        })
    per_operation = []
    for name in _OPERATIONS:
        rows = [row for row in operations if row["operation"] == name]
        confirmed = sum(row["status"] == "confirmed" for row in rows)
        per_operation.append({
            "operation": name, "selected_operation_count": len(rows),
            "confirmed_operation_count": confirmed,
            "unresolved_operation_count": len(rows) - confirmed,
            "outcome_counts": {outcome: sum(row["outcome"] == outcome for row in rows) for outcome in _OUTCOMES},
            "complete_attempt_inventory": False,
            "complete_actor_attribution": False,
            "complete_outcome_coverage": False,
            "missing_capabilities": [
                "all-request-paths-attempt-inventory",
                "all-request-paths-actor-binding",
                "all-request-paths-result-evidence",
            ],
        })
    confirmed_count = sum(row["status"] == "confirmed" for row in operations)
    unresolved_count = len(operations) - confirmed_count
    if not sources:
        blockers.add("scheduler-evidence-unavailable")
    if not confirmed_count and not rpc_applicable:
        blockers.add("scheduler-applicability-unresolved")
    if unresolved_count:
        blockers.add("scheduler-operation-binding-unresolved")
    if any(row["outcome"] == "unknown" for row in operations):
        blockers.add("scheduler-operation-outcome-unknown")
    blockers.add("scheduler-operation-inventory-incomplete")
    return {
        "schema_version": SCHEMA, "scope": "controller-scheduler-source-capabilities",
        "evidence_state": "present" if sources else "unavailable",
        "gateway_required": False, "gateway_adapter": adapter,
        # Do not add these counts to gateway counts: both may observe one action.
        # Cross-adapter deduplication requires an independent operation identity.
        "native_rpc_adapter": native_rpc, "cross_adapter_union_established": False,
        "sources": sources, "operations": operations, "operation_coverage": per_operation,
        "selected_operation_count": len(operations), "confirmed_operation_count": confirmed_count,
        "unresolved_operation_count": unresolved_count,
        "applicability": "observed-applicable" if confirmed_count or rpc_applicable else "unresolved",
        "not_applicable_established": False, "operation_inventory_complete": False,
        "scheduler_coverage_admitted": False, "admission_blockers": sorted(blockers),
        "full_workflow_qualified": False, "verification": "pass",
    }
