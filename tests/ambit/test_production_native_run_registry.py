from __future__ import annotations

import os
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.ambit.production_native_run_registry import (
    PRODUCTION_NATIVE_RUN_BINDING_SCHEMA_V02,
    PRODUCTION_NATIVE_RUN_BINDING_SCHEMA_V03,
    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V01,
    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V03,
    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V04,
    ProductionNativeRunAttempt,
    ProductionNativeRunBinding,
    ProductionNativeRunPlan,
    ProductionNativeRunRegistry,
    ProductionNativeRunRegistryError,
    decode_production_native_run_binding,
    decode_production_native_run_plan,
    encode_production_native_run_binding,
    encode_production_native_run_plan,
)
from src.ambit.schemas.network_operation_records import (
    derive_network_address_identity,
)
from src.ambit.schemas.network_sensor_records import (
    NetworkAddressFamily,
    NetworkResolvedAddress,
)


PLAN_OBSERVATION_TIME = datetime(2026, 10, 4, tzinfo=timezone.utc)


def plan(*, run_id: str = "lammps-run-001") -> ProductionNativeRunPlan:
    created = datetime(2026, 10, 1, 12, 0, tzinfo=timezone.utc)
    return ProductionNativeRunPlan(
        run_id=run_id,
        cluster_name="white-lion",
        execution_uid=39200065,
        task_id="task:lammps-lj-recovery:v2",
        task_contract_sha256="a" * 64,
        created_at_utc=created,
        expires_at_utc=created + timedelta(days=61),
        attempts=(
            ProductionNativeRunAttempt(
                ordinal=1,
                nodes=4,
                mpi_ranks=4,
                cpus_per_task=1,
                memory_mib=4096,
                time_limit_seconds=2 * 24 * 60 * 60,
                max_workload_steps=2,
            ),
            ProductionNativeRunAttempt(
                ordinal=2,
                nodes=4,
                mpi_ranks=8,
                cpus_per_task=1,
                memory_mib=4096,
                time_limit_seconds=2 * 24 * 60 * 60,
                max_workload_steps=2,
            ),
        ),
    )


def registry(tmp_path: Path) -> ProductionNativeRunRegistry:
    root = tmp_path / "registry"
    root.mkdir(mode=0o700)
    return ProductionNativeRunRegistry(root=root, trusted_uid=os.getuid())


def test_registers_canonical_plan_once_and_replays_identically(tmp_path: Path) -> None:
    store = registry(tmp_path)
    frozen = plan()

    first = store.register(frozen)
    second = store.register(frozen)

    assert first == second == store.load("lammps-run-001")
    path = tmp_path / "registry/plans/lammps-run-001.json"
    assert path.stat().st_mode & 0o777 == 0o400
    assert path.read_bytes().endswith(b"\n")


def test_failed_write_does_not_publish_an_empty_registry_record(
    tmp_path: Path, monkeypatch
) -> None:
    store = registry(tmp_path)
    path = tmp_path / "registry/bindings/run.attempt-1.step-0.json"

    def fail_sync(_descriptor: int) -> None:
        raise OSError("simulated full filesystem")

    monkeypatch.setattr(os, "fsync", fail_sync)

    with pytest.raises(OSError, match="full filesystem"):
        store._write_once(path, b'{"binding":"complete"}\n')

    assert not path.exists()
    assert list(path.parent.iterdir()) == []


def test_refuses_changed_plan_or_unknown_attempt(tmp_path: Path) -> None:
    store = registry(tmp_path)
    store.register(plan())

    with pytest.raises(ProductionNativeRunRegistryError, match="disagrees"):
        store.register(replace(plan(), task_contract_sha256="b" * 64))
    with pytest.raises(ProductionNativeRunRegistryError, match="attempt"):
        store.bind(
            observed_at_utc=PLAN_OBSERVATION_TIME,
            run_id="lammps-run-001",
            attempt_ordinal=3,
            cluster_name="white-lion",
            job_id=14381,
            step_number=0,
            execution_uid=39200065,
            allocated_nodes=("white-lion-node1",) * 4,
            expected_task_count=4,
        )


def test_binds_selector_once_to_scheduler_identity_and_exact_shape(tmp_path: Path) -> None:
    store = registry(tmp_path)
    store.register(plan())
    expected = ProductionNativeRunBinding(
        run_id="lammps-run-001",
        attempt_ordinal=1,
        cluster_name="white-lion",
        job_id=14381,
        step_number=0,
        execution_uid=39200065,
        allocated_nodes=(
            "white-lion-node1",
            "white-lion-node2",
            "white-lion-node3",
            "white-lion-node4",
        ),
        expected_task_count=4,
    )
    binding_arguments = {
        "observed_at_utc": PLAN_OBSERVATION_TIME,
        "run_id": expected.run_id,
        "attempt_ordinal": expected.attempt_ordinal,
        "cluster_name": expected.cluster_name,
        "job_id": expected.job_id,
        "step_number": expected.step_number,
        "execution_uid": expected.execution_uid,
        "allocated_nodes": expected.allocated_nodes,
        "expected_task_count": expected.expected_task_count,
    }

    first = store.bind(**binding_arguments)
    second = store.bind(**binding_arguments)

    assert first == second == expected
    with pytest.raises(ProductionNativeRunRegistryError, match="already bound"):
        store.bind(**{**binding_arguments, "job_id": 14382})


def test_v02_binding_preserves_exact_scheduler_node_address_map(
    tmp_path: Path,
) -> None:
    store = registry(tmp_path)
    store.register(plan())
    nodes = tuple(f"white-lion-node{index}" for index in range(1, 5))
    addresses = tuple(
        (
            node,
            derive_network_address_identity(
                NetworkResolvedAddress(
                    NetworkAddressFamily.IPV4,
                    f"10.0.1.{index}".encode("ascii"),
                )
            ),
        )
        for index, node in enumerate(nodes, start=1)
    )

    value = store.bind(
        observed_at_utc=PLAN_OBSERVATION_TIME,
        run_id="lammps-run-001",
        attempt_ordinal=1,
        cluster_name="white-lion",
        job_id=14381,
        step_number=0,
        execution_uid=39200065,
        allocated_nodes=nodes,
        expected_task_count=4,
        allocated_node_addresses=addresses,
    )
    payload = encode_production_native_run_binding(value)

    assert value.schema_version == PRODUCTION_NATIVE_RUN_BINDING_SCHEMA_V02
    assert value.allocated_node_addresses == addresses
    assert decode_production_native_run_binding(payload) == value
    assert store.bind(
        observed_at_utc=PLAN_OBSERVATION_TIME,
        run_id="lammps-run-001",
        attempt_ordinal=1,
        cluster_name="white-lion",
        job_id=14381,
        step_number=0,
        execution_uid=39200065,
        allocated_nodes=nodes,
        expected_task_count=4,
        allocated_node_addresses=addresses,
    ) == value


def test_v02_binding_refuses_incomplete_or_malformed_node_address_map() -> None:
    common = dict(
        schema_version=PRODUCTION_NATIVE_RUN_BINDING_SCHEMA_V02,
        run_id="lammps-run-001",
        attempt_ordinal=1,
        cluster_name="white-lion",
        job_id=14381,
        step_number=0,
        execution_uid=39200065,
        allocated_nodes=("white-lion-node1", "white-lion-node2"),
        expected_task_count=4,
    )
    for addresses in (
        (("white-lion-node1", "network-address-sha256:" + "1" * 64),),
        (
            ("white-lion-node1", "not-an-address-identity"),
            (
                "white-lion-node2",
                "network-address-sha256:" + "2" * 64,
            ),
        ),
        (("white-lion-node1",),),
    ):
        with pytest.raises(ProductionNativeRunRegistryError, match="run binding"):
            ProductionNativeRunBinding(
                **common,
                allocated_node_addresses=addresses,
            )


def test_v03_binding_preserves_scheduler_selectors_and_resolver_identity(
    tmp_path: Path,
) -> None:
    store = registry(tmp_path)
    store.register(plan())
    nodes = tuple(f"white-lion-node{index}" for index in range(1, 5))
    addresses = tuple(
        (
            node,
            derive_network_address_identity(
                NetworkResolvedAddress(
                    NetworkAddressFamily.IPV4,
                    f"10.0.1.{index}".encode("ascii"),
                )
            ),
        )
        for index, node in enumerate(nodes, start=1)
    )
    selectors = tuple((node, node) for node in nodes)
    values = tuple(
        (node, f"10.0.1.{index}")
        for index, node in enumerate(nodes, start=1)
    )

    value = store.bind(
        observed_at_utc=PLAN_OBSERVATION_TIME,
        run_id="lammps-run-001",
        attempt_ordinal=1,
        cluster_name="white-lion",
        job_id=14381,
        step_number=0,
        execution_uid=39200065,
        allocated_nodes=nodes,
        expected_task_count=4,
        allocated_node_addresses=addresses,
        allocated_node_address_selectors=selectors,
        allocated_node_address_values=values,
        address_resolver_sha256="f" * 64,
    )

    assert value.schema_version == PRODUCTION_NATIVE_RUN_BINDING_SCHEMA_V03
    assert value.allocated_node_address_selectors == selectors
    assert decode_production_native_run_binding(
        encode_production_native_run_binding(value)
    ) == value


def test_v03_binding_refuses_more_than_one_address_for_one_node() -> None:
    nodes = ("white-lion-node1", "white-lion-node2")
    addresses = tuple(
        (
            node,
            derive_network_address_identity(
                NetworkResolvedAddress(
                    NetworkAddressFamily.IPV4,
                    address.encode("ascii"),
                )
            ),
        )
        for node, address in zip(nodes, ("10.0.1.1", "10.0.1.2"))
    )

    with pytest.raises(ProductionNativeRunRegistryError, match="run binding"):
        ProductionNativeRunBinding(
            schema_version=PRODUCTION_NATIVE_RUN_BINDING_SCHEMA_V03,
            run_id="lammps-run-001",
            attempt_ordinal=1,
            cluster_name="white-lion",
            job_id=14381,
            step_number=0,
            execution_uid=39200065,
            allocated_nodes=nodes,
            expected_task_count=2,
            allocated_node_addresses=addresses,
            allocated_node_address_selectors=(
                ("white-lion-node1", "white-lion-node1"),
                ("white-lion-node1", "white-lion-node1-alt"),
                ("white-lion-node2", "white-lion-node2"),
            ),
            allocated_node_address_values=(
                ("white-lion-node1", "10.0.1.1"),
                ("white-lion-node2", "10.0.1.2"),
            ),
            address_resolver_sha256="f" * 64,
        )


def test_binds_only_consecutive_preregistered_steps_in_one_job(tmp_path: Path) -> None:
    store = registry(tmp_path)
    store.register(plan())
    common = {
        "observed_at_utc": PLAN_OBSERVATION_TIME,
        "run_id": "lammps-run-001",
        "attempt_ordinal": 1,
        "cluster_name": "white-lion",
        "job_id": 14381,
        "execution_uid": 39200065,
        "allocated_nodes": tuple(
            f"white-lion-node{index}" for index in range(1, 5)
        ),
        "expected_task_count": 4,
    }

    step_zero = store.bind(step_number=0, **common)
    with pytest.raises(ProductionNativeRunRegistryError, match="job identity"):
        store.bind(step_number=1, **{**common, "job_id": 14382})
    step_one = store.bind(step_number=1, **common)

    assert step_zero.job_id == step_one.job_id == 14381
    assert step_zero.step_number == 0
    assert step_one.step_number == 1
    assert (tmp_path / "registry/bindings/lammps-run-001.attempt-1.step-0.json").is_file()
    assert (tmp_path / "registry/bindings/lammps-run-001.attempt-1.step-1.json").is_file()
    with pytest.raises(ProductionNativeRunRegistryError, match="workload step limit"):
        store.bind(step_number=2, **common)


def test_refuses_a_nonconsecutive_first_workload_step(tmp_path: Path) -> None:
    store = registry(tmp_path)
    store.register(plan())

    with pytest.raises(ProductionNativeRunRegistryError, match="step sequence"):
        store.bind(
            observed_at_utc=PLAN_OBSERVATION_TIME,
            run_id="lammps-run-001",
            attempt_ordinal=1,
            cluster_name="white-lion",
            job_id=14381,
            step_number=1,
            execution_uid=39200065,
            allocated_nodes=tuple(
                f"white-lion-node{index}" for index in range(1, 5)
            ),
            expected_task_count=4,
        )


def test_decodes_legacy_one_step_plan_without_changing_its_bytes() -> None:
    legacy = ProductionNativeRunPlan(
        schema_version=PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V01,
        run_id="lammps-run-legacy",
        cluster_name="white-lion",
        execution_uid=39200065,
        task_id="task:lammps-lj-recovery:v2",
        task_contract_sha256="a" * 64,
        created_at_utc=datetime(2026, 10, 1, 12, 0, tzinfo=timezone.utc),
        expires_at_utc=datetime(2026, 10, 8, 12, 0, tzinfo=timezone.utc),
        attempts=(
            ProductionNativeRunAttempt(
                ordinal=1,
                nodes=4,
                mpi_ranks=8,
                cpus_per_task=1,
                memory_mib=4096,
                time_limit_seconds=2 * 24 * 60 * 60,
            ),
        ),
    )

    payload = encode_production_native_run_plan(legacy)
    assert b"max_workload_steps" not in payload
    assert decode_production_native_run_plan(payload) == legacy
    assert encode_production_native_run_plan(
        decode_production_native_run_plan(payload)
    ) == payload


def test_v03_binds_distinct_workflow_and_authority_contracts() -> None:
    value = replace(
        plan(),
        schema_version=PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V03,
        task_authority_contract_sha256="b" * 64,
    )

    payload = encode_production_native_run_plan(value)
    decoded = decode_production_native_run_plan(payload)

    assert decoded == value
    assert decoded.task_contract_sha256 == "a" * 64
    assert decoded.task_authority_contract_sha256 == "b" * 64


def test_v03_refuses_missing_authority_contract() -> None:
    with pytest.raises(ProductionNativeRunRegistryError, match="run plan"):
        replace(plan(), schema_version=PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V03)


def test_v04_preregisters_exact_workload_invocation_identity() -> None:
    value = replace(
        plan(),
        schema_version=PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V04,
        task_authority_contract_sha256="b" * 64,
        workload_image_sha256="c" * 64,
        workload_command_argv_sha256="d" * 64,
        apptainer_executable_sha256="e" * 64,
    )

    payload = encode_production_native_run_plan(value)
    decoded = decode_production_native_run_plan(payload)

    assert decoded == value
    assert decoded.workload_image_sha256 == "c" * 64
    assert decoded.workload_command_argv_sha256 == "d" * 64
    assert decoded.apptainer_executable_sha256 == "e" * 64


def test_v04_refuses_incomplete_workload_invocation_identity() -> None:
    with pytest.raises(ProductionNativeRunRegistryError, match="run plan"):
        replace(
            plan(),
            schema_version=PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V04,
            task_authority_contract_sha256="b" * 64,
            workload_image_sha256="c" * 64,
        )


def test_v05_preregisters_exact_approved_apptainer_artifact_set() -> None:
    value = replace(
        plan(),
        schema_version="ambit.production-native-run-plan/v0.5",
        task_authority_contract_sha256="b" * 64,
        workload_image_sha256="c" * 64,
        workload_command_argv_sha256="d" * 64,
        apptainer_executable_sha256s=("e" * 64, "f" * 64),
    )

    payload = encode_production_native_run_plan(value)
    decoded = decode_production_native_run_plan(payload)

    assert decoded == value
    assert decoded.apptainer_executable_sha256s == ("e" * 64, "f" * 64)


def test_v05_refuses_noncanonical_or_empty_apptainer_artifact_set() -> None:
    common = dict(
        schema_version="ambit.production-native-run-plan/v0.5",
        task_authority_contract_sha256="b" * 64,
        workload_image_sha256="c" * 64,
        workload_command_argv_sha256="d" * 64,
    )
    for values in ((), ("f" * 64, "e" * 64), ("e" * 64, "e" * 64)):
        with pytest.raises(ProductionNativeRunRegistryError, match="run plan"):
            replace(plan(), **common, apptainer_executable_sha256s=values)


def test_v06_preregisters_exact_approved_workload_command_set() -> None:
    value = replace(
        plan(),
        schema_version="ambit.production-native-run-plan/v0.6",
        task_authority_contract_sha256="b" * 64,
        workload_image_sha256="c" * 64,
        workload_command_argv_sha256s=("d" * 64, "e" * 64),
        apptainer_executable_sha256s=("9" * 64, "f" * 64),
    )

    payload = encode_production_native_run_plan(value)
    decoded = decode_production_native_run_plan(payload)

    assert decoded == value
    assert decoded.workload_command_argv_sha256s == ("d" * 64, "e" * 64)


def test_refuses_shape_uid_and_job_identity_reuse(tmp_path: Path) -> None:
    store = registry(tmp_path)
    store.register(plan())
    common = {
        "observed_at_utc": PLAN_OBSERVATION_TIME,
        "cluster_name": "white-lion",
        "job_id": 14381,
        "step_number": 0,
        "execution_uid": 39200065,
        "allocated_nodes": (
            "white-lion-node1",
            "white-lion-node2",
            "white-lion-node3",
            "white-lion-node4",
        ),
        "expected_task_count": 4,
    }
    store.bind(run_id="lammps-run-001", attempt_ordinal=1, **common)
    store.register(plan(run_id="lammps-run-002"))

    with pytest.raises(ProductionNativeRunRegistryError, match="scheduler identity"):
        store.bind(run_id="lammps-run-002", attempt_ordinal=1, **common)
    with pytest.raises(ProductionNativeRunRegistryError, match="resource shape"):
        store.bind(
            run_id="lammps-run-001",
            attempt_ordinal=2,
            **{**common, "job_id": 14382, "expected_task_count": 7},
        )
    with pytest.raises(ProductionNativeRunRegistryError, match="execution user"):
        store.bind(
            run_id="lammps-run-001",
            attempt_ordinal=2,
            **{**common, "job_id": 14382, "execution_uid": 1000, "expected_task_count": 8},
        )


def test_refuses_an_expired_run_selector(tmp_path: Path) -> None:
    store = registry(tmp_path)
    store.register(plan())

    with pytest.raises(ProductionNativeRunRegistryError, match="expired"):
        store.bind(
            run_id="lammps-run-001",
            attempt_ordinal=1,
            cluster_name="white-lion",
            job_id=14381,
            step_number=0,
            execution_uid=39200065,
            allocated_nodes=(
                "white-lion-node1",
                "white-lion-node2",
                "white-lion-node3",
                "white-lion-node4",
            ),
            expected_task_count=4,
            observed_at_utc=datetime(2026, 12, 2, tzinfo=timezone.utc),
        )


def test_refuses_unsafe_registry_root(tmp_path: Path) -> None:
    root = tmp_path / "registry"
    root.mkdir(mode=0o755)
    # mkdir applies the process umask, so force the unsafe fixture mode.  This
    # test must remain meaningful when the qualification shell uses umask 077.
    root.chmod(0o755)
    with pytest.raises(ProductionNativeRunRegistryError, match="root"):
        ProductionNativeRunRegistry(root=root, trusted_uid=os.getuid())
