"""Fail-closed admission for the currently supportable distributed network scope."""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone

from .schemas.production_distributed_capture import (
    ProductionChannelCaptureScope,
    ProductionDistributedCapturePlan,
)
from .schemas.production_distributed_network_scope import (
    PRODUCTION_DISTRIBUTED_NETWORK_SCOPE_MODE_V01,
    ProductionDistributedNetworkScopeAdmission,
    ProductionNetworkStepRegistration,
)
from .schemas.sensor_bundle import SensorChannel
from .storage.json_production_distributed_capture import (
    production_distributed_capture_sha256,
)
from .storage.json_production_distributed_network_scope import (
    encode_production_distributed_network_scope_record,
)


class ProductionDistributedNetworkScopeError(ValueError):
    """Raised when exact per-step registrations cannot establish full coverage."""


def admit_production_distributed_network_scope(
    *,
    plan: ProductionDistributedCapturePlan,
    plan_sha256: str,
    step_id: str,
    registrations: tuple[ProductionNetworkStepRegistration, ...],
    admitted_at_utc: datetime,
) -> ProductionDistributedNetworkScopeAdmission:
    """Admit one exact step only with one strong local subject on every node.

    This deliberately rejects job-root descendant claims and multiple local tasks.
    The currently admitted DNS runtime binds one subject, so accepting either would
    overstate network coverage.
    """

    if not isinstance(plan, ProductionDistributedCapturePlan):
        raise ProductionDistributedNetworkScopeError("plan is invalid")
    if production_distributed_capture_sha256(plan) != plan_sha256:
        raise ProductionDistributedNetworkScopeError("plan digest disagrees")
    network_scope = next(
        (
            item.scope
            for item in plan.channel_scopes
            if item.channel is SensorChannel.NETWORK_SERVICE
        ),
        None,
    )
    if network_scope is not ProductionChannelCaptureScope.EXACT_CGROUP:
        raise ProductionDistributedNetworkScopeError(
            "network descendant scope is not production-qualified"
        )
    if (
        not isinstance(registrations, tuple)
        or not registrations
        or not all(
            isinstance(item, ProductionNetworkStepRegistration)
            for item in registrations
        )
    ):
        raise ProductionDistributedNetworkScopeError(
            "network step registrations are invalid"
        )
    ordered = tuple(sorted(registrations, key=lambda item: item.node_name))
    nodes = tuple(item.node_name for item in ordered)
    if nodes != plan.expected_nodes or len(set(nodes)) != len(nodes):
        raise ProductionDistributedNetworkScopeError(
            "network step registrations do not cover the allocation"
        )
    for item in ordered:
        if (
            item.run_id != plan.run_id
            or item.job_id != plan.job_id
            or item.step_id != step_id
        ):
            raise ProductionDistributedNetworkScopeError(
                "network step registration identity disagrees"
            )
        if item.local_task_count != 1:
            raise ProductionDistributedNetworkScopeError(
                "network exact-step mode requires one local task per node"
            )
    if (
        not isinstance(admitted_at_utc, datetime)
        or admitted_at_utc.tzinfo is None
        or admitted_at_utc.utcoffset()
        != timezone.utc.utcoffset(admitted_at_utc)
    ):
        raise ProductionDistributedNetworkScopeError(
            "admission time must use UTC"
        )
    digest = hashlib.sha256()
    for item in ordered:
        digest.update(encode_production_distributed_network_scope_record(item))
    return ProductionDistributedNetworkScopeAdmission(
        run_id=plan.run_id,
        job_id=plan.job_id,
        step_id=step_id,
        plan_sha256=plan_sha256,
        expected_nodes=plan.expected_nodes,
        registered_nodes=nodes,
        registration_set_sha256=digest.hexdigest(),
        scope_mode=PRODUCTION_DISTRIBUTED_NETWORK_SCOPE_MODE_V01,
        admitted_at_utc=admitted_at_utc,
    )
