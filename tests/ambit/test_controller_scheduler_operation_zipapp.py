from __future__ import annotations

import hashlib
import ast
import importlib.util
import stat
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from src.ambit.controller_scheduler_operation_zipapp import (
    CONTROLLER_SCHEDULER_OPERATION_ZIPAPP_MEMBERS_V01,
    ControllerSchedulerOperationZipappBuildError,
    build_controller_scheduler_operation_zipapp_v01,
)


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SHEBANG = b"#!/usr/bin/python3.10\n"


def test_repeated_gateway_builds_are_identical_and_frozen(tmp_path: Path) -> None:
    first = tmp_path / "first.pyz"
    second = tmp_path / "second.pyz"

    first_digest = build_controller_scheduler_operation_zipapp_v01(
        REPOSITORY_ROOT, first
    )
    second_digest = build_controller_scheduler_operation_zipapp_v01(
        REPOSITORY_ROOT, second
    )

    assert first.read_bytes() == second.read_bytes()
    assert first_digest == second_digest == hashlib.sha256(
        first.read_bytes()
    ).hexdigest()
    assert first.read_bytes().startswith(SHEBANG)
    assert stat.S_IMODE(first.stat().st_mode) == 0o555
    with zipfile.ZipFile(first) as archive:
        assert tuple(archive.namelist()) == (
            CONTROLLER_SCHEDULER_OPERATION_ZIPAPP_MEMBERS_V01
        )
        assert all(
            item.date_time == (1980, 1, 1, 0, 0, 0)
            for item in archive.infolist()
        )


def test_gateway_zipapp_has_exact_runtime_dependency_closure(
    tmp_path: Path,
) -> None:
    output = tmp_path / "gateway.pyz"
    build_controller_scheduler_operation_zipapp_v01(REPOSITORY_ROOT, output)

    with zipfile.ZipFile(output) as archive:
        members = set(archive.namelist())
    assert {
        "src/ambit/controller_scheduler_operation_cli.py",
        "src/ambit/controller_scheduler_inventory_client.py",
        "src/ambit/controller_scheduler_operation_linux.py",
        "src/ambit/controller_scheduler_operation_normalizer.py",
        "src/ambit/controller_scheduler_operation_recovery.py",
        "src/ambit/host_clock.py",
        "src/ambit/production_runtime_subject_linux.py",
        "src/ambit/runtime_implementation_identity.py",
        "src/ambit/schemas/controller_scheduler_operation.py",
        "src/ambit/schemas/controller_scheduler_operation_recovery.py",
        "src/ambit/schemas/production_runtime_subject.py",
        "src/ambit/storage/json_controller_scheduler_operation.py",
        "src/ambit/storage/json_controller_scheduler_operation_recovery.py",
        "src/ambit/storage/jsonl_canonical_records.py",
    } <= members
    assert not any("pilot" in member for member in members)


def test_gateway_archive_covers_static_ambit_imports_of_every_member(tmp_path: Path) -> None:
    output = tmp_path / "gateway.pyz"
    build_controller_scheduler_operation_zipapp_v01(REPOSITORY_ROOT, output)
    with zipfile.ZipFile(output) as archive:
        members = set(archive.namelist())
        for name in sorted(members):
            module = name[:-3].replace("/", ".")
            package = module.removesuffix(".__init__") if name.endswith("/__init__.py") else module.rsplit(".", 1)[0]
            for node in ast.walk(ast.parse(archive.read(name), filename=name)):
                dependencies = []
                if isinstance(node, ast.ImportFrom):
                    dependencies = [importlib.util.resolve_name("." * node.level + (node.module or ""), package)]
                elif isinstance(node, ast.Import):
                    dependencies = [alias.name for alias in node.names]
                for dependency in dependencies:
                    if dependency == "src" or dependency.startswith("src."):
                        path = dependency.replace(".", "/")
                        assert path + ".py" in members or path + "/__init__.py" in members, (name, dependency)


def test_isolated_gateway_archive_can_replay_loaded_normalizer_source(tmp_path: Path) -> None:
    output = tmp_path / "gateway.pyz"
    build_controller_scheduler_operation_zipapp_v01(REPOSITORY_ROOT, output)
    normalizer = tmp_path / "normalizer.py"
    normalizer.write_bytes((REPOSITORY_ROOT / "src/ambit/controller_scheduler_operation_normalizer.py").read_bytes())
    normalizer.chmod(0o400)
    program = """
import sys
sys.path.insert(0, sys.argv[1])
from pathlib import Path
from src.ambit.controller_scheduler_operation_linux import _normalizer_payload
from src.ambit.schemas.controller_scheduler_operation import CONTROLLER_SCHEDULER_OPERATION_SCHEMA_V02
assert _normalizer_payload(Path(sys.argv[2])) == Path(sys.argv[2]).read_bytes()
assert CONTROLLER_SCHEDULER_OPERATION_SCHEMA_V02.endswith('/v0.2')
"""
    result = subprocess.run([sys.executable, "-I", "-S", "-c", program, str(output), str(normalizer)],
                            cwd=tmp_path, capture_output=True, text=True, check=False, timeout=10)
    assert result.returncode == 0, result.stderr


def test_gateway_zipapp_exposes_execute_verify_discovery_and_recovery(
    tmp_path: Path,
) -> None:
    output = tmp_path / "gateway.pyz"
    build_controller_scheduler_operation_zipapp_v01(REPOSITORY_ROOT, output)

    root = subprocess.run(
        [sys.executable, str(output), "--help"],
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
        cwd=tmp_path,
    )
    execute = subprocess.run(
        [sys.executable, str(output), "execute", "--help"],
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
        cwd=tmp_path,
    )
    verify = subprocess.run(
        [sys.executable, str(output), "verify", "--help"],
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
        cwd=tmp_path,
    )
    discover = subprocess.run(
        [sys.executable, str(output), "discover-submit", "--help"],
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
        cwd=tmp_path,
    )
    recover = subprocess.run(
        [sys.executable, str(output), "recover", "--help"],
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
        cwd=tmp_path,
    )
    verify_recovery = subprocess.run(
        [sys.executable, str(output), "verify-recovery", "--help"],
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
        cwd=tmp_path,
    )

    assert root.returncode == 0, root.stderr
    assert "{execute,verify,discover-submit,recover,verify-recovery}" in root.stdout
    assert execute.returncode == 0, execute.stderr
    assert "--command-sha256" in execute.stdout
    assert verify.returncode == 0, verify.stderr
    assert "--normalizer" in verify.stdout
    assert discover.returncode == 0, discover.stderr
    assert "--batch-script" in discover.stdout
    assert recover.returncode == 0, recover.stderr
    assert "source_partial" in recover.stdout
    assert verify_recovery.returncode == 0, verify_recovery.stderr


def test_gateway_builder_refuses_replacement(tmp_path: Path) -> None:
    output = tmp_path / "gateway.pyz"
    output.write_bytes(b"existing")

    with pytest.raises(
        ControllerSchedulerOperationZipappBuildError,
        match="already exists",
    ):
        build_controller_scheduler_operation_zipapp_v01(REPOSITORY_ROOT, output)
    assert output.read_bytes() == b"existing"


def test_gateway_builder_has_direct_cli(tmp_path: Path) -> None:
    output = tmp_path / "gateway.pyz"
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "src.ambit.controller_scheduler_operation_zipapp",
            "--repository-root",
            str(REPOSITORY_ROOT),
            "--output",
            str(output),
        ],
        cwd=REPOSITORY_ROOT,
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
    )

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == (
        f"artifact={output}\n"
        f"sha256={hashlib.sha256(output.read_bytes()).hexdigest()}\n"
    )
