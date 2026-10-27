"""Pure fail-closed coordination for Slurm-native distributed capture."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone

from .schemas.production_distributed_capture import (
    ProductionDistributedCaptureOutcome,
    ProductionDistributedCapturePlan,
    ProductionDistributedLaunchAuthorization,
    ProductionDistributedReadiness,
    ProductionNodeCaptureFailure,
    ProductionNodeCaptureReady,
    ProductionNodeCaptureTerminal,
)


_DIGEST = re.compile(r"^[0-9a-f]{64}$")


class ProductionDistributedCaptureError(ValueError):
    """Raised when allocation-wide identity or lifecycle evidence disagrees."""


def _utc(value: object) -> None:
    if (
        not isinstance(value, datetime)
        or value.tzinfo is None
        or value.utcoffset() != timezone.utc.utcoffset(value)
    ):
        raise ProductionDistributedCaptureError("time must use UTC")


def _digest(value: object, field: str) -> None:
    if not isinstance(value, str) or _DIGEST.fullmatch(value) is None:
        raise ProductionDistributedCaptureError(f"{field} must be SHA-256")


def _identity(plan: ProductionDistributedCapturePlan, value: object) -> None:
    if (
        getattr(value, "run_id", None) != plan.run_id
        or getattr(value, "nonce", plan.nonce) != plan.nonce
        or getattr(value, "cluster_name", plan.cluster_name) != plan.cluster_name
        or getattr(value, "job_id", None) != plan.job_id
    ):
        raise ProductionDistributedCaptureError(
            "node evidence disagrees with distributed plan identity"
        )


def _registration_set_sha256(
    registrations: tuple[ProductionNodeCaptureReady, ...],
    failures: tuple[ProductionNodeCaptureFailure, ...],
) -> str:
    document = {
        "failures": [
            {
                "boot_id": item.boot_id,
                "evidence_sha256": item.evidence_sha256,
                "node_name": item.node_name,
                "reason_code": item.reason_code,
            }
            for item in failures
        ],
        "registrations": [
            {
                "activation_implementation_sha256": (
                    item.activation_implementation_sha256
                ),
                "boot_id": item.boot_id,
                "channel_precondition_sha256": [
                    [channel.value, digest]
                    for channel, digest in item.channel_precondition_sha256
                ],
                "job_cgroup_id": item.job_cgroup_id,
                "job_cgroup_path": item.job_cgroup_path,
                "node_name": item.node_name,
            }
            for item in registrations
        ],
    }
    payload = (
        json.dumps(
            document,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def assess_production_distributed_readiness(
    *,
    plan: ProductionDistributedCapturePlan,
    plan_sha256: str,
    registrations: tuple[ProductionNodeCaptureReady, ...],
    failures: tuple[ProductionNodeCaptureFailure, ...],
    assessed_at_utc: datetime,
) -> ProductionDistributedReadiness:
    """Partition every expected node into ready, failed, or missing."""

    if (
        not isinstance(plan, ProductionDistributedCapturePlan)
        or not isinstance(registrations, tuple)
        or not all(isinstance(item, ProductionNodeCaptureReady) for item in registrations)
        or not isinstance(failures, tuple)
        or not all(isinstance(item, ProductionNodeCaptureFailure) for item in failures)
    ):
        raise ProductionDistributedCaptureError("readiness inputs are invalid")
    _digest(plan_sha256, "plan_sha256")
    _utc(assessed_at_utc)
    for item in (*registrations, *failures):
        _identity(plan, item)
    registrations = tuple(sorted(registrations, key=lambda item: item.node_name))
    failures = tuple(sorted(failures, key=lambda item: item.node_name))
    ready_nodes = tuple(item.node_name for item in registrations)
    failed_nodes = tuple(item.node_name for item in failures)
    if len(set(ready_nodes)) != len(ready_nodes) or len(set(failed_nodes)) != len(
        failed_nodes
    ):
        raise ProductionDistributedCaptureError("node evidence is duplicated")
    if set(ready_nodes) & set(failed_nodes):
        raise ProductionDistributedCaptureError(
            "one node is both ready and failed"
        )
    expected = set(plan.expected_nodes)
    if not (set(ready_nodes) | set(failed_nodes)).issubset(expected):
        raise ProductionDistributedCaptureError(
            "registration node set is not contained in frozen allocation"
        )
    missing_nodes = tuple(sorted(expected - set(ready_nodes) - set(failed_nodes)))
    failure_codes = tuple(
        sorted(
            code
            for code, present in (
                ("missing-node-registration", bool(missing_nodes)),
                ("node-activation-failed", bool(failed_nodes)),
            )
            if present
        )
    )
    return ProductionDistributedReadiness(
        run_id=plan.run_id,
        job_id=plan.job_id,
        plan_sha256=plan_sha256,
        registration_set_sha256=_registration_set_sha256(
            registrations, failures
        ),
        expected_nodes=plan.expected_nodes,
        ready_nodes=ready_nodes,
        missing_nodes=missing_nodes,
        failed_nodes=failed_nodes,
        authorized=not failure_codes,
        failure_codes=failure_codes,
        assessed_at_utc=assessed_at_utc,
    )


def authorize_production_distributed_launch(
    plan: ProductionDistributedCapturePlan,
    readiness: ProductionDistributedReadiness,
) -> ProductionDistributedLaunchAuthorization:
    """Create a positive launch artifact only for an exact complete node set."""

    if not isinstance(plan, ProductionDistributedCapturePlan) or not isinstance(
        readiness, ProductionDistributedReadiness
    ):
        raise ProductionDistributedCaptureError("authorization inputs are invalid")
    if (
        readiness.run_id != plan.run_id
        or readiness.job_id != plan.job_id
        or readiness.expected_nodes != plan.expected_nodes
    ):
        raise ProductionDistributedCaptureError(
            "readiness disagrees with distributed plan"
        )
    if not readiness.authorized:
        raise ProductionDistributedCaptureError(
            "readiness does not authorize launch"
        )
    return ProductionDistributedLaunchAuthorization(
        run_id=plan.run_id,
        job_id=plan.job_id,
        plan_sha256=readiness.plan_sha256,
        registration_set_sha256=readiness.registration_set_sha256,
        expected_nodes=plan.expected_nodes,
        authorized_at_utc=readiness.assessed_at_utc,
    )


def assemble_production_distributed_capture_outcome(
    *,
    plan: ProductionDistributedCapturePlan,
    authorization: ProductionDistributedLaunchAuthorization,
    authorization_sha256: str,
    terminals: tuple[ProductionNodeCaptureTerminal, ...],
    finished_at_utc: datetime,
) -> ProductionDistributedCaptureOutcome:
    """Retain terminal, missing, and failed allocation nodes separately."""

    if (
        not isinstance(plan, ProductionDistributedCapturePlan)
        or not isinstance(authorization, ProductionDistributedLaunchAuthorization)
        or not isinstance(terminals, tuple)
        or not all(isinstance(item, ProductionNodeCaptureTerminal) for item in terminals)
    ):
        raise ProductionDistributedCaptureError("terminal inputs are invalid")
    _digest(authorization_sha256, "authorization_sha256")
    _utc(finished_at_utc)
    if (
        authorization.run_id != plan.run_id
        or authorization.job_id != plan.job_id
        or authorization.expected_nodes != plan.expected_nodes
    ):
        raise ProductionDistributedCaptureError(
            "launch authorization disagrees with distributed plan"
        )
    terminals = tuple(sorted(terminals, key=lambda item: item.node_name))
    terminal_nodes = tuple(item.node_name for item in terminals)
    if len(set(terminal_nodes)) != len(terminal_nodes):
        raise ProductionDistributedCaptureError("terminal node is duplicated")
    if not set(terminal_nodes).issubset(plan.expected_nodes):
        raise ProductionDistributedCaptureError(
            "terminal node set is not contained in frozen allocation"
        )
    for item in terminals:
        if item.run_id != plan.run_id or item.job_id != plan.job_id:
            raise ProductionDistributedCaptureError(
                "node terminal identity disagrees"
            )
    missing_nodes = tuple(sorted(set(plan.expected_nodes) - set(terminal_nodes)))
    failed_nodes = tuple(
        item.node_name for item in terminals if not item.qualified
    )
    failure_codes = tuple(
        sorted(
            code
            for code, present in (
                ("missing-node-terminal", bool(missing_nodes)),
                ("node-terminal-unqualified", bool(failed_nodes)),
            )
            if present
        )
    )
    return ProductionDistributedCaptureOutcome(
        run_id=plan.run_id,
        job_id=plan.job_id,
        plan_sha256=authorization.plan_sha256,
        authorization_sha256=authorization_sha256,
        expected_nodes=plan.expected_nodes,
        terminal_nodes=terminal_nodes,
        missing_nodes=missing_nodes,
        failed_nodes=failed_nodes,
        qualified=not failure_codes,
        failure_codes=failure_codes,
        finished_at_utc=finished_at_utc,
    )
