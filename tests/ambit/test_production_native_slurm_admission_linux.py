from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.ambit.production_native_slurm_admission_linux import (
    ProductionNativeSlurmAdmissionLinuxSystem,
)
from src.ambit.production_native_slurm_admission import (
    ProductionNativeSlurmAdmissionRequest,
    encode_production_native_slurm_admission_request,
)
from src.ambit.production_native_run_registry import (
    PRODUCTION_NATIVE_RUN_BINDING_SCHEMA_V03,
    ProductionNativeRunAttempt,
    ProductionNativeRunPlan,
)
from src.ambit.schemas.network_operation_records import (
    derive_network_address_identity,
)
from src.ambit.schemas.network_sensor_records import (
    NetworkAddressFamily,
    NetworkResolvedAddress,
)
def slurm_number(value: int) -> dict[str, object]:
    return {"set": True, "infinite": False, "number": value}


class Runner:
    def __init__(self) -> None:
        self.calls: list[tuple[str, ...]] = []

    def __call__(self, arguments: tuple[str, ...]) -> bytes:
        self.calls.append(arguments)
        if "show" in arguments:
            return (json.dumps({"jobs": [{"job_id": 14154}]}) + "\n").encode()
        return b""


def test_linux_system_uses_only_pinned_scontrol_for_inspect_and_release() -> None:
    runner = Runner()
    system = ProductionNativeSlurmAdmissionLinuxSystem(
        scontrol=Path("/usr/bin/scontrol"),
        scontrol_sha256="a" * 64,
        address_resolver=Path("/usr/bin/getent"),
        address_resolver_sha256="b" * 64,
        runner=runner,
        verifier=lambda path, digest: (path, digest) in {
            (Path("/usr/bin/scontrol"), "a" * 64),
            (Path("/usr/bin/getent"), "b" * 64),
        },
    )

    assert json.loads(system.inspect_job(14154))["jobs"][0]["job_id"] == 14154
    system.mark_job_admitted(
        14154,
        "ambit-admission-v01:" + "b" * 64 + ":lammps-run-14154",
    )
    system.release_job(14154)

    assert runner.calls == [
        ("/usr/bin/scontrol", "show", "job", "14154", "--json"),
        (
            "/usr/bin/scontrol",
            "update",
            "JobId=14154",
            "AdminComment=ambit-admission-v01:" + "b" * 64 + ":lammps-run-14154",
        ),
        ("/usr/bin/scontrol", "release", "14154"),
    ]


def test_linux_system_rejects_shell_or_relative_scontrol() -> None:
    import pytest

    with pytest.raises(Exception, match="scontrol"):
        ProductionNativeSlurmAdmissionLinuxSystem(
            scontrol=Path("scontrol"),
            scontrol_sha256="a" * 64,
            address_resolver=Path("/usr/bin/getent"),
            address_resolver_sha256="b" * 64,
            verifier=lambda path, digest: True,
        )


def test_observes_exact_scheduler_selected_running_allocation() -> None:
    request = ProductionNativeSlurmAdmissionRequest(
        run_id="lammps-run-14154",
        plan_created_at_utc="2026-10-30T12:00:00Z",
        cluster_name="white-lion",
        job_id=14154,
        step_number=0,
        attempt_ordinal=1,
        attempt_plan_sha256="c" * 64,
        nodes=4,
        mpi_ranks=8,
        cpus_per_task=1,
        memory_mib=4096,
        time_limit_seconds=300,
    )
    import hashlib

    marker = (
        "ambit-admission-v01:"
        + hashlib.sha256(
            encode_production_native_slurm_admission_request(request)
        ).hexdigest()
        + ":"
        + request.run_id
    )
    job = {
        "errors": [],
        "warnings": [],
        "jobs": [{
            "cluster": "white-lion",
            "job_id": 14154,
            "job_state": ["RUNNING"],
            "admin_comment": marker,
            "nodes": "white-lion-node[1-4]",
            "required_nodes": "",
            "node_count": slurm_number(4),
            "tasks": slurm_number(8),
            "cpus_per_task": slurm_number(1),
        }],
    }

    def runner(arguments: tuple[str, ...]) -> bytes:
        if arguments[1:3] == ("show", "job"):
            return (json.dumps(job) + "\n").encode()
        assert arguments[1:3] == ("show", "hostnames")
        return b"white-lion-node1\nwhite-lion-node2\nwhite-lion-node3\nwhite-lion-node4\n"

    system = ProductionNativeSlurmAdmissionLinuxSystem(
        scontrol=Path("/usr/bin/scontrol"),
        scontrol_sha256="a" * 64,
        address_resolver=Path("/usr/bin/getent"),
        address_resolver_sha256="b" * 64,
        runner=runner,
        verifier=lambda path, digest: True,
    )

    assert system.allocated_nodes(request, marker) == tuple(
        f"white-lion-node{index}" for index in range(1, 5)
    )


def test_observes_ordinary_scheduler_selected_run_plan_allocation() -> None:
    created = datetime.now(timezone.utc) - timedelta(minutes=1)
    plan = ProductionNativeRunPlan(
        run_id="lammps-run-14154",
        cluster_name="white-lion",
        execution_uid=39200065,
        task_id="task:lammps-lj-recovery:v2",
        task_contract_sha256="c" * 64,
        created_at_utc=created,
        expires_at_utc=created + timedelta(days=7),
        attempts=(ProductionNativeRunAttempt(
            ordinal=1,
            nodes=4,
            mpi_ranks=8,
            cpus_per_task=1,
            memory_mib=4096,
            time_limit_seconds=172800,
        ),),
    )
    job = {
        "errors": [],
        "warnings": [],
        "jobs": [{
            "cluster": "white-lion",
            "job_id": 14154,
            "job_state": ["RUNNING"],
            "user_id": 39200065,
            "nodes": "white-lion-node[1-4]",
            "required_nodes": "",
            "node_count": slurm_number(4),
            "tasks": slurm_number(8),
            "cpus_per_task": slurm_number(1),
            "memory_per_node": slurm_number(1024),
            "time_limit": slurm_number(2880),
        }],
    }

    def runner(arguments: tuple[str, ...]) -> bytes:
        if arguments[1:3] == ("show", "job"):
            return (json.dumps(job) + "\n").encode()
        if arguments[1:3] == ("show", "hostnames"):
            return b"white-lion-node1\nwhite-lion-node2\nwhite-lion-node3\nwhite-lion-node4\n"
        assert arguments[1:3] == ("show", "node")
        index = int(arguments[3].removeprefix("white-lion-node"))
        return (
            f"NodeName={arguments[3]} NodeAddr=10.0.1.{index} "
            "State=ALLOCATED\n"
        ).encode("ascii")

    system = ProductionNativeSlurmAdmissionLinuxSystem(
        scontrol=Path("/usr/bin/scontrol"),
        scontrol_sha256="a" * 64,
        address_resolver=Path("/usr/bin/getent"),
        address_resolver_sha256="b" * 64,
        runner=runner,
        verifier=lambda path, digest: True,
    )

    binding = system.observe_allocation(
        plan=plan,
        attempt=plan.attempts[0],
        job_id=14154,
        step_number=0,
    )
    assert binding.run_id == plan.run_id
    assert binding.allocated_nodes == tuple(
        f"white-lion-node{index}" for index in range(1, 5)
    )
    assert binding.expected_task_count == 8
    assert binding.schema_version == PRODUCTION_NATIVE_RUN_BINDING_SCHEMA_V03
    assert binding.allocated_node_addresses == tuple(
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
    )
    assert binding.allocated_node_address_selectors == tuple(
        (f"white-lion-node{index}", f"10.0.1.{index}")
        for index in range(1, 5)
    )
    assert binding.allocated_node_address_values == tuple(
        (f"white-lion-node{index}", f"10.0.1.{index}")
        for index in range(1, 5)
    )
    assert binding.address_resolver_sha256 == "b" * 64


def test_resolves_hostname_selector_with_pinned_platform_resolver() -> None:
    def runner(arguments: tuple[str, ...]) -> bytes:
        if arguments[:2] == ("/usr/bin/getent", "ahosts"):
            assert arguments[2] == "white-lion-node4"
            return (
                b"10.0.1.37 STREAM white-lion-node4\n"
                b"10.0.1.37 DGRAM white-lion-node4\n"
            )
        return b"NodeName=white-lion-node4 NodeAddr=white-lion-node4\n"

    system = ProductionNativeSlurmAdmissionLinuxSystem(
        scontrol=Path("/usr/bin/scontrol"),
        scontrol_sha256="a" * 64,
        address_resolver=Path("/usr/bin/getent"),
        address_resolver_sha256="b" * 64,
        runner=runner,
        verifier=lambda path, digest: True,
    )

    addresses, selectors, values = system.allocated_node_address_binding(
        ("white-lion-node4",)
    )
    assert selectors == (("white-lion-node4", "white-lion-node4"),)
    assert values == (("white-lion-node4", "10.0.1.37"),)
    assert addresses == ((
        "white-lion-node4",
        derive_network_address_identity(
            NetworkResolvedAddress(NetworkAddressFamily.IPV4, b"10.0.1.37")
        ),
    ),)


def test_refuses_ambiguous_scheduler_node_address_resolution() -> None:
    def runner(arguments: tuple[str, ...]) -> bytes:
        if arguments[:2] == ("/usr/bin/getent", "ahosts"):
            return b"10.0.1.37 STREAM node\n10.0.1.38 STREAM node\n"
        return b"NodeName=white-lion-node4 NodeAddr=white-lion-node4\n"

    system = ProductionNativeSlurmAdmissionLinuxSystem(
        scontrol=Path("/usr/bin/scontrol"),
        scontrol_sha256="a" * 64,
        address_resolver=Path("/usr/bin/getent"),
        address_resolver_sha256="b" * 64,
        runner=runner,
        verifier=lambda path, digest: True,
    )

    import pytest
    with pytest.raises(Exception, match="node address"):
        system.allocated_node_addresses(("white-lion-node4",))


def test_refuses_two_allocated_nodes_resolving_to_one_address() -> None:
    def runner(arguments: tuple[str, ...]) -> bytes:
        if arguments[:2] == ("/usr/bin/getent", "ahosts"):
            return b"10.0.1.37 STREAM shared-address\n"
        return (
            f"NodeName={arguments[3]} NodeAddr={arguments[3]}\n"
        ).encode("ascii")

    system = ProductionNativeSlurmAdmissionLinuxSystem(
        scontrol=Path("/usr/bin/scontrol"),
        scontrol_sha256="a" * 64,
        address_resolver=Path("/usr/bin/getent"),
        address_resolver_sha256="b" * 64,
        runner=runner,
        verifier=lambda path, digest: True,
    )

    import pytest
    with pytest.raises(Exception, match="not unique"):
        system.allocated_node_addresses(
            ("white-lion-node4", "white-lion-node5")
        )


def test_refuses_unsafe_hostname_selector_before_resolver_invocation() -> None:
    calls: list[tuple[str, ...]] = []

    def runner(arguments: tuple[str, ...]) -> bytes:
        calls.append(arguments)
        return b"NodeName=white-lion-node4 NodeAddr=../../unexpected\n"

    system = ProductionNativeSlurmAdmissionLinuxSystem(
        scontrol=Path("/usr/bin/scontrol"),
        scontrol_sha256="a" * 64,
        address_resolver=Path("/usr/bin/getent"),
        address_resolver_sha256="b" * 64,
        runner=runner,
        verifier=lambda path, digest: True,
    )

    import pytest
    with pytest.raises(Exception, match="node address"):
        system.allocated_node_addresses(("white-lion-node4",))
    assert all(arguments[0] != "/usr/bin/getent" for arguments in calls)


def test_reconciles_marked_held_and_released_scheduler_states() -> None:
    state = ["PENDING"]
    reason = ["JobHeldUser"]
    marker = "ambit-admission-v01:" + "b" * 64 + ":lammps-run-14154"

    def runner(arguments: tuple[str, ...]) -> bytes:
        return (json.dumps({"errors": [], "warnings": [], "jobs": [{
            "job_id": 14154,
            "job_state": state,
            "state_reason": reason[0],
            "admin_comment": marker,
        }]}) + "\n").encode()

    system = ProductionNativeSlurmAdmissionLinuxSystem(
        scontrol=Path("/usr/bin/scontrol"),
        scontrol_sha256="a" * 64,
        address_resolver=Path("/usr/bin/getent"),
        address_resolver_sha256="b" * 64,
        runner=runner,
        verifier=lambda path, digest: True,
    )
    assert system.reconcile_job(14154, marker) == "held-marked"
    reason[0] = "Resources"
    assert system.reconcile_job(14154, marker) == "released"
