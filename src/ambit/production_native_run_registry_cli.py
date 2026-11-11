"""Trusted setup command for freezing one native measurement run plan."""

from __future__ import annotations

import hashlib
import json
import os
from argparse import Namespace
from datetime import datetime, timedelta, timezone

from .production_native_run_registry import (
    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V04,
    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V05,
    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V06,
    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V07,
    ProductionNativeRunAttempt,
    ProductionNativeRunPlan,
    ProductionNativeRunRegistry,
    encode_production_native_run_plan,
)


class ProductionNativeRunRegistryCliError(RuntimeError):
    """Raised when trusted preregistration arguments are incomplete."""


def _attempt(value: str, *, envelope: bool = False) -> ProductionNativeRunAttempt:
    try:
        fields = tuple(int(item) for item in value.split(","))
    except (AttributeError, ValueError) as exc:
        raise ProductionNativeRunRegistryCliError(
            "run attempt must contain six or seven decimal integers"
        ) from exc
    if len(fields) not in ({7} if envelope else {6, 7}):
        raise ProductionNativeRunRegistryCliError(
            "envelope requires seven integers; exact attempt requires six or seven"
        )
    return ProductionNativeRunAttempt(
        ordinal=fields[0],
        nodes=fields[1],
        mpi_ranks=fields[2],
        cpus_per_task=fields[3],
        memory_mib=fields[4] * fields[1] if envelope else fields[4],
        time_limit_seconds=fields[5],
        max_workload_steps=fields[6] if len(fields) == 7 else 1,
    )


def register_run(
    arguments: Namespace,
    *,
    now: datetime | None = None,
) -> str:
    """Freeze and register one plan without starting or modifying a Slurm job."""

    created = now or datetime.now(timezone.utc)
    if created.tzinfo is None:
        raise ProductionNativeRunRegistryCliError("registration clock is invalid")
    validity = arguments.valid_for_seconds
    if (
        isinstance(validity, bool)
        or not isinstance(validity, int)
        or validity < 60
        or validity > 2_147_483_647
    ):
        raise ProductionNativeRunRegistryCliError("run validity is invalid")
    raw_executable_digests = arguments.apptainer_executable_sha256
    executable_digests = tuple(sorted(set(
        (raw_executable_digests,)
        if isinstance(raw_executable_digests, str)
        else raw_executable_digests
    )))
    raw_command_digests = arguments.workload_command_argv_sha256
    command_digests = tuple(sorted(set(
        (raw_command_digests,)
        if isinstance(raw_command_digests, str)
        else raw_command_digests
    )))
    exact_attempts = getattr(arguments, "attempt", None)
    envelope_attempts = getattr(arguments, "attempt_envelope", None)
    if bool(exact_attempts) == bool(envelope_attempts):
        raise ProductionNativeRunRegistryCliError(
            "select exactly one of exact attempts or topology envelopes"
        )
    envelope = bool(envelope_attempts)
    executable_set = envelope or len(command_digests) > 1 or len(executable_digests) > 1
    plan = ProductionNativeRunPlan(
        schema_version=(
            PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V07
            if envelope
            else PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V06
            if len(command_digests) > 1
            else PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V05
            if len(executable_digests) > 1
            else PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V04
        ),
        run_id=arguments.run_id,
        cluster_name=arguments.cluster_name,
        execution_uid=arguments.execution_uid,
        task_id=arguments.task_id,
        task_contract_sha256=arguments.task_contract_sha256,
        task_authority_contract_sha256=(
            arguments.task_authority_contract_sha256
        ),
        workload_image_sha256=arguments.workload_image_sha256,
        workload_command_argv_sha256=(
            command_digests[0] if len(command_digests) == 1 and not envelope else None
        ),
        workload_command_argv_sha256s=(
            command_digests if len(command_digests) > 1 or envelope else None
        ),
        apptainer_executable_sha256=(
            executable_digests[0] if not executable_set else None
        ),
        apptainer_executable_sha256s=(
            executable_digests if executable_set else None
        ),
        created_at_utc=created,
        expires_at_utc=created + timedelta(seconds=validity),
        attempts=tuple(
            _attempt(value, envelope=envelope)
            for value in (envelope_attempts if envelope else exact_attempts)
        ),
    )
    registry = ProductionNativeRunRegistry(
        root=arguments.run_registry_root,
        trusted_uid=os.geteuid(),
    )
    frozen = registry.register(plan)
    payload = encode_production_native_run_plan(frozen)
    return json.dumps(
        {
            "run_id": frozen.run_id,
            "attempts": len(frozen.attempts),
            "plan_sha256": hashlib.sha256(payload).hexdigest(),
            "verification": "pass",
        },
        separators=(",", ":"),
        sort_keys=True,
    )
