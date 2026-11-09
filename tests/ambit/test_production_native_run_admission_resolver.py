from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

from src.ambit.production_native_run_admission_resolver import (
    ProductionNativeRunAdmissionResolver,
)
from src.ambit.production_native_run_registry import (
    PRODUCTION_NATIVE_RUN_BINDING_SCHEMA_V03,
    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V04,
    ProductionNativeRunAttempt,
    ProductionNativeRunBinding,
    ProductionNativeRunPlan,
    ProductionNativeRunRegistry,
)
from src.ambit.schemas.network_operation_records import (
    derive_network_address_identity,
)
from src.ambit.schemas.network_sensor_records import (
    NetworkAddressFamily,
    NetworkResolvedAddress,
)


def test_resolves_explicit_selector_from_frozen_plan_and_actual_allocation(
    tmp_path,
) -> None:
    root = tmp_path / "registry"
    root.mkdir(mode=0o700)
    registry = ProductionNativeRunRegistry(root=root, trusted_uid=os.getuid())
    created = datetime.now(timezone.utc) - timedelta(minutes=1)
    plan = ProductionNativeRunPlan(
        schema_version=PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V04,
        run_id="lammps-run-001",
        cluster_name="white-lion",
        execution_uid=os.getuid(),
        task_id="task:lammps-lj-recovery:v2",
        task_contract_sha256="a" * 64,
        task_authority_contract_sha256="b" * 64,
        workload_image_sha256="c" * 64,
        workload_command_argv_sha256="d" * 64,
        apptainer_executable_sha256="e" * 64,
        created_at_utc=created,
        expires_at_utc=created + timedelta(days=7),
        attempts=(ProductionNativeRunAttempt(
            ordinal=1,
            nodes=4,
            mpi_ranks=8,
            cpus_per_task=1,
            memory_mib=4096,
            time_limit_seconds=172800,
            max_workload_steps=2,
        ),),
    )
    registry.register(plan)

    class System:
        def observe_allocation(self, *, plan, attempt, job_id, step_number):
            assert attempt == plan.attempts[0]
            return ProductionNativeRunBinding(
                schema_version=PRODUCTION_NATIVE_RUN_BINDING_SCHEMA_V03,
                run_id=plan.run_id,
                attempt_ordinal=attempt.ordinal,
                cluster_name=plan.cluster_name,
                job_id=job_id,
                step_number=step_number,
                execution_uid=plan.execution_uid,
                allocated_nodes=tuple(
                    f"white-lion-node{index}" for index in range(1, 5)
                ),
                expected_task_count=8,
                allocated_node_addresses=tuple(
                    (
                        f"white-lion-node{index}",
                        derive_network_address_identity(
                            NetworkResolvedAddress(
                                NetworkAddressFamily.IPV4,
                                f"10.0.1.{index}".encode("ascii"),
                            )
                        ),
                    )
                    for index in range(1, 5)
                ),
                allocated_node_address_selectors=tuple(
                    (f"white-lion-node{index}", f"white-lion-node{index}")
                    for index in range(1, 5)
                ),
                allocated_node_address_values=tuple(
                    (f"white-lion-node{index}", f"10.0.1.{index}")
                    for index in range(1, 5)
                ),
                address_resolver_sha256="f" * 64,
            )

    resolver = ProductionNativeRunAdmissionResolver(
        registry=registry, system=System()
    )

    admission = resolver.resolve(
        14381,
        0,
        run_id="lammps-run-001",
        attempt_ordinal=1,
    )

    assert admission is not None
    assert admission.run_id == "lammps-run-001"
    assert admission.attempt_ordinal == 1
    assert admission.job_id == 14381
    assert admission.expected_task_count == 8
    assert admission.workload_image_sha256 == "c" * 64
    assert admission.workload_command_argv_sha256 == "d" * 64
    assert admission.apptainer_executable_sha256 == "e" * 64
    assert registry.bind(
        run_id="lammps-run-001",
        attempt_ordinal=1,
        cluster_name="white-lion",
        job_id=14381,
        step_number=0,
        execution_uid=os.getuid(),
        allocated_nodes=admission.allocated_nodes,
        expected_task_count=8,
        allocated_node_addresses=tuple(
            (
                f"white-lion-node{index}",
                derive_network_address_identity(
                    NetworkResolvedAddress(
                        NetworkAddressFamily.IPV4,
                        f"10.0.1.{index}".encode("ascii"),
                    )
                ),
            )
            for index in range(1, 5)
        ),
        allocated_node_address_selectors=tuple(
            (f"white-lion-node{index}", f"white-lion-node{index}")
            for index in range(1, 5)
        ),
        allocated_node_address_values=tuple(
            (f"white-lion-node{index}", f"10.0.1.{index}")
            for index in range(1, 5)
        ),
        address_resolver_sha256="f" * 64,
    ).job_id == 14381

    second = resolver.resolve(
        14381,
        1,
        run_id="lammps-run-001",
        attempt_ordinal=1,
    )
    assert second is not None
    assert second.job_id == 14381
    assert second.step_number == 1


def test_absent_selector_is_unmeasured_and_never_queries_slurm(tmp_path) -> None:
    root = tmp_path / "registry"
    root.mkdir(mode=0o700)
    registry = ProductionNativeRunRegistry(root=root, trusted_uid=os.getuid())

    class System:
        def observe_allocation(self, **values):
            raise AssertionError("unselected jobs must not query measurement state")

    resolver = ProductionNativeRunAdmissionResolver(
        registry=registry, system=System()
    )
    assert resolver.resolve(14381, 0) is None
