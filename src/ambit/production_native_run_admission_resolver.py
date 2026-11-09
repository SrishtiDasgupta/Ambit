"""Resolve an explicit measurement selector against a frozen run registry."""

from __future__ import annotations

import hashlib
from typing import Protocol

from .production_native_launch_coordinator import ProductionNativeLaunchAdmission
from .production_native_run_registry import (
    ProductionNativeRunAttempt,
    ProductionNativeRunBinding,
    ProductionNativeRunPlan,
    ProductionNativeRunRegistry,
    ProductionNativeRunRegistryError,
    encode_production_native_run_plan,
)


class ProductionNativeRunAdmissionResolverError(RuntimeError):
    """Raised when a public run selector disagrees with trusted scheduler state."""


class ProductionNativeRunAllocationSystem(Protocol):
    def observe_allocation(
        self,
        *,
        plan: ProductionNativeRunPlan,
        attempt: ProductionNativeRunAttempt,
        job_id: int,
        step_number: int,
    ) -> ProductionNativeRunBinding: ...


class ProductionNativeRunAdmissionResolver:
    """Bind one registered attempt to Slurm's actual allocation exactly once."""

    def __init__(
        self,
        *,
        registry: ProductionNativeRunRegistry,
        system: ProductionNativeRunAllocationSystem,
    ) -> None:
        if not isinstance(registry, ProductionNativeRunRegistry) or not hasattr(
            system, "observe_allocation"
        ):
            raise ProductionNativeRunAdmissionResolverError(
                "run admission resolver is invalid"
            )
        self._registry = registry
        self._system = system

    def resolve(
        self,
        job_id: int,
        step_number: int,
        *,
        run_id: str | None = None,
        attempt_ordinal: int | None = None,
    ) -> ProductionNativeLaunchAdmission | None:
        if run_id is None and attempt_ordinal is None:
            return None
        if run_id is None or attempt_ordinal is None:
            raise ProductionNativeRunAdmissionResolverError(
                "measurement selector is incomplete"
            )
        try:
            plan = self._registry.load(run_id)
            attempts = tuple(
                item for item in plan.attempts if item.ordinal == attempt_ordinal
            )
            if len(attempts) != 1:
                raise ProductionNativeRunAdmissionResolverError(
                    "measurement attempt is not registered"
                )
            observed = self._system.observe_allocation(
                plan=plan,
                attempt=attempts[0],
                job_id=job_id,
                step_number=step_number,
            )
            bound = self._registry.bind(
                run_id=run_id,
                attempt_ordinal=attempt_ordinal,
                cluster_name=observed.cluster_name,
                job_id=observed.job_id,
                step_number=observed.step_number,
                execution_uid=observed.execution_uid,
                allocated_nodes=observed.allocated_nodes,
                expected_task_count=observed.expected_task_count,
                allocated_node_addresses=observed.allocated_node_addresses,
                allocated_node_address_selectors=(
                    observed.allocated_node_address_selectors
                ),
                allocated_node_address_values=(
                    observed.allocated_node_address_values
                ),
                address_resolver_sha256=observed.address_resolver_sha256,
            )
        except ProductionNativeRunRegistryError as exc:
            raise ProductionNativeRunAdmissionResolverError(
                "measurement selector or allocation disagrees"
            ) from exc
        if bound != observed:
            raise ProductionNativeRunAdmissionResolverError(
                "scheduler allocation observation changed"
            )
        return ProductionNativeLaunchAdmission(
            run_id=plan.run_id,
            cluster_name=plan.cluster_name,
            job_id=bound.job_id,
            step_number=bound.step_number,
            request_sha256=hashlib.sha256(
                encode_production_native_run_plan(plan)
            ).hexdigest(),
            allocated_nodes=bound.allocated_nodes,
            expected_task_count=bound.expected_task_count,
            plan_created_at_utc=plan.created_at_utc.isoformat(
                timespec="microseconds"
            ).replace("+00:00", "Z"),
            attempt_ordinal=bound.attempt_ordinal,
            workload_image_sha256=plan.workload_image_sha256,
            workload_command_argv_sha256=plan.workload_command_argv_sha256,
            workload_command_argv_sha256s=plan.workload_command_argv_sha256s,
            apptainer_executable_sha256=plan.apptainer_executable_sha256,
            apptainer_executable_sha256s=plan.apptainer_executable_sha256s,
        )
