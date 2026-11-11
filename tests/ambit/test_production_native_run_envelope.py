from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.ambit.production_native_run_registry import (
    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V07,
    ProductionNativeRunRegistryError,
    assess_production_native_step_selection,
    decode_production_native_run_plan,
    encode_production_native_run_plan,
    run_attempt_resources_match,
    run_binding_matches_plan,
    ProductionNativeRunBinding,
)
from src.ambit.production_native_slurm_admission_linux import ProductionNativeSlurmAdmissionLinuxSystem
from src.ambit.production_native_slurm_admission import ProductionNativeSlurmAdmissionError
from src.ambit.production_native_run_admission_resolver import ProductionNativeRunAdmissionResolver
from tests.ambit.test_production_native_run_registry import plan, registry
from tests.ambit.test_production_native_slurm_admission_linux import slurm_number


def envelope():
    base = plan()
    now = datetime.now(timezone.utc)
    return replace(base, schema_version=PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V07,
        created_at_utc=now - timedelta(minutes=1), expires_at_utc=now + timedelta(hours=1),
        attempts=tuple(replace(item, mpi_ranks=8) for item in base.attempts),
        task_authority_contract_sha256="b" * 64, workload_image_sha256="c" * 64,
        workload_command_argv_sha256s=("d" * 64,), apptainer_executable_sha256s=("e" * 64,))


def test_envelope_wire_names_are_limits_and_cannot_be_relabelled_as_exact():
    value = envelope()
    encoded = encode_production_native_run_plan(value)
    document = json.loads(encoded)
    first = document["attempts"][0]
    assert first == {"ordinal": 1, "min_nodes": 2, "max_nodes": 4, "max_mpi_ranks": 8,
        "cpus_per_task": 1, "memory_per_node_mib": 1024, "time_limit_seconds": 172800,
        "max_workload_steps": 2}
    assert decode_production_native_run_plan(encoded) == value
    document["schema_version"] = "ambit.production-native-run-plan/v0.6"
    with pytest.raises(ProductionNativeRunRegistryError):
        decode_production_native_run_plan((json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n").encode())


@pytest.mark.parametrize("nodes,tasks", [(2, 2), (2, 4), (2, 8), (3, 6), (4, 4), (4, 8)])
def test_both_attempts_allow_the_same_topology_choices(nodes, tasks):
    value = envelope()
    for attempt in value.attempts:
        assert run_attempt_resources_match(value, attempt, nodes=nodes, mpi_ranks=tasks,
            cpus_per_task=1, memory_mib=1024 * nodes, time_limit_seconds=172800)


@pytest.mark.parametrize("changes", [
    {"nodes": 1}, {"nodes": 5}, {"mpi_ranks": 10}, {"mpi_ranks": 3}, {"nodes": True},
    {"cpus_per_task": 2}, {"memory_mib": 4096}, {"time_limit_seconds": 60},
])
def test_envelope_does_not_relax_other_frozen_resources(changes):
    value = envelope()
    resources = dict(nodes=2, mpi_ranks=4, cpus_per_task=1, memory_mib=2048, time_limit_seconds=172800)
    resources.update(changes)
    assert not run_attempt_resources_match(value, value.attempts[0], **resources)


def test_exact_plan_does_not_acquire_envelope_semantics():
    value = plan()
    assert not run_attempt_resources_match(value, value.attempts[0], nodes=2, mpi_ranks=4,
        cpus_per_task=1, memory_mib=2048, time_limit_seconds=172800)


@pytest.mark.parametrize("changes", [
    {"run_id": "foreign-run"}, {"attempt_ordinal": 3}, {"cluster_name": "foreign"},
    {"execution_uid": 123}, {"step_number": 2}, {"expected_task_count": 10},
    {"allocated_nodes": ("node-a",)},
])
def test_envelope_keeps_identity_step_and_topology_membership(changes):
    value = envelope()
    binding = ProductionNativeRunBinding(
        run_id=value.run_id, attempt_ordinal=1, cluster_name=value.cluster_name,
        job_id=15000, step_number=0, execution_uid=value.execution_uid,
        allocated_nodes=("node-a", "node-b"), expected_task_count=4,
    )
    assert run_binding_matches_plan(value, binding)
    assert not run_binding_matches_plan(value, replace(binding, **changes))


@pytest.mark.parametrize("key,new_value", [
    ("min_nodes", 1), ("max_nodes", True), ("memory_per_node_mib", 0),
    ("max_workload_steps", 0),
])
def test_wire_envelope_cannot_broaden_supported_capabilities(key, new_value):
    document = json.loads(encode_production_native_run_plan(envelope()))
    document["attempts"][0][key] = new_value
    with pytest.raises(ProductionNativeRunRegistryError):
        decode_production_native_run_plan(
            (json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n").encode()
        )


def test_registry_retains_actual_shape_and_refuses_rebinding_within_envelope(tmp_path):
    value = envelope()
    store = registry(tmp_path)
    store.register(value)
    args = dict(run_id=value.run_id, attempt_ordinal=1, cluster_name=value.cluster_name,
        job_id=15000, step_number=0, execution_uid=value.execution_uid,
        allocated_nodes=("node-a", "node-b"), expected_task_count=4)
    actual = store.bind(**args)
    assert len(actual.allocated_nodes) == 2
    assert actual.expected_task_count == 4
    assert store.bind(**args) == actual
    with pytest.raises(ProductionNativeRunRegistryError, match="already bound"):
        store.bind(**{**args, "expected_task_count": 8})
    with pytest.raises(ProductionNativeRunRegistryError, match="resource shape changed"):
        store.bind(**{**args, "step_number": 1, "expected_task_count": 8})
    second = store.bind(**{**args, "step_number": 1})
    assess_production_native_step_selection(plan=value, registered=(actual, second), selected=(actual, second))


def system_with_job(*, tasks=4, nodes=2, cpus=1, memory=1024, minutes=2880):
    value = envelope()
    job = {"errors": [], "jobs": [{"cluster": value.cluster_name, "job_id": 15000,
        "job_state": ["RUNNING"], "user_id": value.execution_uid, "required_nodes": "",
        "nodes": "node-[1-2]", "node_count": slurm_number(nodes), "tasks": slurm_number(tasks),
        "cpus_per_task": slurm_number(cpus), "memory_per_node": slurm_number(memory),
        "time_limit": slurm_number(minutes)}]}
    def runner(argv):
        if argv[1:3] == ("show", "job"):
            return json.dumps(job).encode()
        if argv[1:3] == ("show", "hostnames"):
            return b"node-1\nnode-2\n"
        assert argv[1:3] == ("show", "node")
        return f"NodeName={argv[3]} NodeAddr=10.0.1.{argv[3][-1]} State=ALLOCATED\n".encode()
    system = ProductionNativeSlurmAdmissionLinuxSystem(scontrol=Path("/usr/bin/scontrol"),
        scontrol_sha256="a" * 64, address_resolver=Path("/usr/bin/getent"),
        address_resolver_sha256="b" * 64, runner=runner, verifier=lambda path, digest: True)
    return value, system


def test_slurm_observer_binds_actual_counts_not_preregistered_ceilings():
    value, system = system_with_job()
    observed = system.observe_allocation(plan=value, attempt=value.attempts[0], job_id=15000, step_number=0)
    assert observed.allocated_nodes == ("node-1", "node-2")
    assert observed.expected_task_count == 4
    assert len(observed.allocated_node_addresses) == 2


@pytest.mark.parametrize("changes", [{"tasks": 10}, {"tasks": 3}, {"cpus": 2}, {"memory": 2048}, {"minutes": 1}, {"nodes": 4}])
def test_slurm_observer_rejects_resource_or_hostlist_disagreement(changes):
    value, system = system_with_job(**changes)
    with pytest.raises(ProductionNativeSlurmAdmissionError):
        system.observe_allocation(plan=value, attempt=value.attempts[0], job_id=15000, step_number=0)


def test_resolver_propagates_actual_allocation_and_exact_identity_pins(tmp_path):
    value, system = system_with_job()
    store = registry(tmp_path)
    store.register(value)
    resolver = ProductionNativeRunAdmissionResolver(registry=store, system=system)
    admission = resolver.resolve(15000, 0, run_id=value.run_id, attempt_ordinal=1)
    assert admission is not None
    assert admission.expected_task_count == 4
    assert admission.allocated_nodes == ("node-1", "node-2")
    assert admission.workload_image_sha256 == "c" * 64
    assert admission.workload_command_argv_sha256s == ("d" * 64,)
    assert admission.apptainer_executable_sha256s == ("e" * 64,)
    assert resolver.resolve(15000, 0, run_id=value.run_id, attempt_ordinal=1) == admission
