from __future__ import annotations

import json
import os
import pytest
from argparse import Namespace
from datetime import datetime, timezone
from pathlib import Path

from src.ambit.production_native_run_registry import ProductionNativeRunRegistry
from src.ambit.production_native_run_registry_cli import (
    ProductionNativeRunRegistryCliError, register_run,
)


def test_registers_frozen_attempts_before_controller_start(tmp_path: Path) -> None:
    root = tmp_path / "registry"
    root.mkdir(mode=0o700)
    arguments = Namespace(
        run_registry_root=root,
        run_id="lammps-run-001",
        cluster_name="white-lion",
        execution_uid=os.getuid(),
        task_id="task:lammps-lj-recovery:v2",
        task_contract_sha256="a" * 64,
        task_authority_contract_sha256="b" * 64,
        workload_image_sha256="c" * 64,
        workload_command_argv_sha256="d" * 64,
        apptainer_executable_sha256="e" * 64,
        valid_for_seconds=604800,
        attempt=("1,4,4,1,4096,172800,2", "2,4,8,1,4096,172800,2"),
    )

    report = register_run(
        arguments,
        now=datetime(2026, 10, 31, 12, 0, tzinfo=timezone.utc),
    )

    assert json.loads(report)["verification"] == "pass"
    plan = ProductionNativeRunRegistry(
        root=root, trusted_uid=os.getuid()
    ).load("lammps-run-001")
    assert tuple(item.mpi_ranks for item in plan.attempts) == (4, 8)
    assert tuple(item.max_workload_steps for item in plan.attempts) == (2, 2)
    assert plan.task_authority_contract_sha256 == "b" * 64
    assert plan.workload_image_sha256 == "c" * 64
    assert plan.workload_command_argv_sha256 == "d" * 64
    assert plan.apptainer_executable_sha256 == "e" * 64
    assert plan.expires_at_utc == datetime(
        2026, 11, 7, 12, 0, tzinfo=timezone.utc
    )


def test_service_cli_exposes_only_explicit_run_registration() -> None:
    source = (
        Path(__file__).resolve().parents[2]
        / "src/ambit/production_native_launch_service_cli.py"
    ).read_text(encoding="utf-8")
    assert 'commands.add_parser("register-run")' in source
    assert '"--run-registry-root"' in source
    assert 'registration.add_mutually_exclusive_group(required=True)' in source
    assert '"--attempt", action="append"' in source
    assert '"--attempt-envelope", action="append"' in source
    assert '"--valid-for-seconds"' in source
    assert '"--task-authority-contract-sha256"' in source
    assert '"--workload-image-sha256"' in source
    assert '"--workload-command-argv-sha256"' in source
    assert '"--apptainer-executable-sha256"' in source


@pytest.mark.parametrize("single_executable", [False, True])
def test_registers_exact_approved_command_and_executable_sets(tmp_path: Path, single_executable: bool) -> None:
    root = tmp_path / "registry"
    root.mkdir(mode=0o700)
    arguments = Namespace(
        run_registry_root=root,
        run_id="lammps-run-set-001",
        cluster_name="white-lion",
        execution_uid=os.getuid(),
        task_id="task:lammps-lj-recovery:v2",
        task_contract_sha256="a" * 64,
        task_authority_contract_sha256="b" * 64,
        workload_image_sha256="c" * 64,
        workload_command_argv_sha256=["e" * 64, "d" * 64],
        apptainer_executable_sha256=["9" * 64] if single_executable else ["9" * 64, "f" * 64],
        valid_for_seconds=604800,
        attempt=("1,4,4,1,4096,172800,2",),
    )

    register_run(
        arguments,
        now=datetime(2026, 11, 4, 12, 0, tzinfo=timezone.utc),
    )

    plan = ProductionNativeRunRegistry(
        root=root, trusted_uid=os.getuid()
    ).load("lammps-run-set-001")
    assert plan.schema_version == "ambit.production-native-run-plan/v0.6"
    assert plan.workload_command_argv_sha256s == ("d" * 64, "e" * 64)
    assert plan.apptainer_executable_sha256s == (("9" * 64,) if single_executable else ("9" * 64, "f" * 64))


def envelope_arguments(tmp_path: Path) -> Namespace:
    root = tmp_path / "registry"
    root.mkdir(mode=0o700)
    return Namespace(
        run_registry_root=root, run_id="generic-envelope-001", cluster_name="white-lion",
        execution_uid=os.getuid(), task_id="task:generic:v1",
        task_contract_sha256="a" * 64, task_authority_contract_sha256="b" * 64,
        workload_image_sha256="c" * 64, workload_command_argv_sha256=["d" * 64],
        apptainer_executable_sha256=["e" * 64], valid_for_seconds=3600,
        attempt=None, attempt_envelope=["1,4,8,1,1024,600,2", "2,4,8,1,1024,600,2"],
    )


def test_registers_explicit_envelope_with_singleton_identity_sets(tmp_path: Path) -> None:
    arguments = envelope_arguments(tmp_path)
    register_run(arguments)
    plan = ProductionNativeRunRegistry(
        root=arguments.run_registry_root, trusted_uid=os.getuid()
    ).load(arguments.run_id)
    assert plan.schema_version == "ambit.production-native-run-plan/v0.7"
    assert plan.workload_command_argv_sha256 is None
    assert plan.workload_command_argv_sha256s == ("d" * 64,)
    assert plan.apptainer_executable_sha256s == ("e" * 64,)
    assert [(a.nodes, a.mpi_ranks, a.memory_mib) for a in plan.attempts] == [
        (4, 8, 4096), (4, 8, 4096),
    ]


@pytest.mark.parametrize("case", ["both", "neither", "six-fields"])
def test_registration_refuses_ambiguous_or_incomplete_envelope(tmp_path: Path, case: str) -> None:
    arguments = envelope_arguments(tmp_path)
    if case == "both":
        arguments.attempt = ["1,4,8,1,4096,600,2"]
    elif case == "neither":
        arguments.attempt_envelope = None
    else:
        arguments.attempt_envelope = ["1,4,8,1,1024,600"]
    with pytest.raises(ProductionNativeRunRegistryCliError):
        register_run(arguments)
    assert not list(arguments.run_registry_root.rglob("*.json"))


def test_registration_parser_requires_one_explicit_attempt_mode(tmp_path: Path) -> None:
    from src.ambit.production_native_launch_service_cli import _parser

    arguments = envelope_arguments(tmp_path)
    flags = ["register-run"]
    for name in (
        "run_registry_root", "run_id", "cluster_name", "execution_uid", "task_id",
        "task_contract_sha256", "task_authority_contract_sha256", "workload_image_sha256",
        "valid_for_seconds",
    ):
        flags.extend(("--" + name.replace("_", "-"), str(getattr(arguments, name))))
    flags.extend(("--workload-command-argv-sha256", "d" * 64,
                  "--apptainer-executable-sha256", "e" * 64))
    with pytest.raises(SystemExit) as missing:
        _parser().parse_args(flags)
    assert missing.value.code == 2
    flags.extend(("--attempt-envelope", arguments.attempt_envelope[0]))
    parsed = _parser().parse_args(flags)
    assert parsed.attempt is None
    assert parsed.attempt_envelope == [arguments.attempt_envelope[0]]
    with pytest.raises(SystemExit) as conflicting:
        _parser().parse_args(flags + ["--attempt", "1,4,8,1,4096,600,2"])
    assert conflicting.value.code == 2
