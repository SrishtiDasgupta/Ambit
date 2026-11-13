from __future__ import annotations

import hashlib
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.ambit.production_native_run_evidence_cli import require_pinned_runtime


def test_runtime_requires_exact_archive_and_loaded_dependency_origins(tmp_path: Path) -> None:
    archive = tmp_path / "runtime.pyz"
    archive.write_bytes(b"immutable runtime fixture")
    archive.chmod(0o400)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    loaded = {"src.ambit.example": SimpleNamespace(
        __spec__=SimpleNamespace(origin=str(archive) + "/src/ambit/example.py"),
    )}
    assert require_pinned_runtime(archive, digest, modules=loaded) == digest
    with pytest.raises(ValueError, match="runtime digest"):
        require_pinned_runtime(archive, "a" * 64, modules=loaded)
    loaded["src.ambit.example"].__spec__.origin = str(tmp_path / "example.py")
    with pytest.raises(ValueError, match="outside the pinned runtime"):
        require_pinned_runtime(archive, digest, modules=loaded)


def test_runtime_rejects_unpinned_namespace_search_paths(tmp_path: Path) -> None:
    archive = tmp_path / "runtime.pyz"
    archive.write_bytes(b"immutable runtime fixture")
    archive.chmod(0o400)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    namespace = SimpleNamespace(__spec__=SimpleNamespace(
        origin=None, submodule_search_locations=[str(archive) + "/src/ambit"],
    ))
    assert require_pinned_runtime(archive, digest, modules={"src.ambit": namespace}) == digest
    namespace.__spec__.submodule_search_locations.append(str(tmp_path / "src/ambit"))
    with pytest.raises(ValueError, match="outside the pinned runtime"):
        require_pinned_runtime(archive, digest, modules={"src.ambit": namespace})


def test_cli_loads_only_the_pinned_archive_before_readonly_registry_access(tmp_path: Path) -> None:
    from src.ambit.production_seven_channel_zipapp import build_production_seven_channel_zipapp_v01
    archive = tmp_path / "runtime.pyz"
    digest = build_production_seven_channel_zipapp_v01(Path(__file__).resolve().parents[2], archive)
    completed = subprocess.run([
        sys.executable, "-m", "src.ambit.production_native_run_evidence_cli", "verify",
        str(tmp_path / "absent-evidence"), "--registry-root", str(tmp_path / "absent-registry"),
        "--source-root", str(tmp_path / "source"),
        "--compatibility-manifest", str(tmp_path / "compatibility.json"),
        "--compatibility-sha256", "a" * 64,
        "--task-authority-contract", str(tmp_path / "contract.json"),
        "--task-authority-contract-sha256", "b" * 64,
        "--runtime", str(archive), "--runtime-sha256", digest,
    ], cwd=tmp_path, env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                         "PYTHONPATH": str(archive), "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True, check=False)
    assert completed.returncode == 65
    assert completed.stdout == b""
    assert b"registry root is invalid" in completed.stderr
    assert not (tmp_path / "absent-registry").exists()


@pytest.mark.parametrize("name,command,actions", [
    ("native_execution_qualification", (), (b"run", b"verify")),
    ("native_execution_qualification", ("run",), (b"--configuration-sha256", b"--output")),
    ("native_execution_qualification", ("verify",), (b"--directory", b"--manifest-sha256")),
    ("production_native_run_derivation_cli", (), (b"create", b"verify")),
    ("native_run_observation_federation_cli", (), (b"create", b"verify")),
    ("native_run_task_authority_cli", (), (b"create", b"verify")),
    ("native_run_task_authority_cli", ("create",),
     (b"--workflow-state", b"--scratch-root", b"--bindings-package", b"--bindings-manifest-sha256", b"--workers")),
    ("native_run_task_authority_cli", ("verify",), (b"--manifest-sha256", b"--scratch-root", b"--workers")),
    ("controller_capture_cli", (), (b"launch", b"verify", b"proposals", b"verify-process", b"verify-filesystem", b"verify-executable", b"project-process", b"verify-projection",
                                b"reconcile-scheduler", b"verify-scheduler", b"verify-network", b"capture-credentials", b"verify-credentials")),
    ("controller_capture_cli", ("capture-credentials",),
     (b"--classification-sha256", b"--snapshot-sequence", b"--capture-runtime-sha256")),
    ("controller_capture_cli", ("verify-credentials",), (b"--manifest-sha256",)),
    ("controller_capture_cli", ("coverage",), (b"--launch-output", b"--launch-manifest-sha256", b"--destination", b"--scheduler-reconciliation", b"--scheduler-inventory")),
    ("controller_capture_cli", ("verify-coverage",), (b"--manifest-sha256",)),
    ("controller_capture_cli", ("init-scheduler-inventory",), (b"--run-id", b"--launch-plan", b"--normalizer", b"--inventory-root")),
    ("controller_capture_cli", ("seal-scheduler-inventory",), (b"--process-capture", b"--process-manifest-sha256")),
    ("controller_capture_cli", ("verify-scheduler-inventory",), (b"--directory", b"--manifest-sha256")),
    ("controller_capture_cli", ("audit-scheduler-execs",),
     (b"--projection-manifest-sha256", b"--executable-manifest-sha256", b"--inventory-manifest-sha256",
      b"--scheduler-reconciliation", b"--selected-executable-sha256", b"--capture-runtime-sha256", b"--destination")),
    ("controller_capture_cli", ("verify-scheduler-execs",), (b"--directory", b"--manifest-sha256", b"--capture-runtime-sha256")),
    ("controller_capture_cli", ("audit-native-execs",),
     (b"--process-capture", b"--process-manifest-sha256", b"--successful-exec-stream",
      b"--successful-exec-sha256", b"--destination", b"--capture-runtime-sha256")),
    ("controller_capture_cli", ("verify-native-execs",), (b"--directory", b"--manifest-sha256")),
    ("controller_capture_cli", ("audit-runtime-execs",),
     (b"--process-capture", b"--process-manifest-sha256", b"--executable-capture",
      b"--executable-manifest-sha256", b"--selected-executable-sha256", b"--apptainer-executable-sha256", b"--destination", b"--capture-runtime-sha256")),
    ("controller_capture_cli", ("verify-runtime-execs",),
     (b"--directory", b"--manifest-sha256", b"--capture-runtime-sha256")),
    ("controller_capture_cli", ("attribute-network",),
     (b"--process-capture", b"--network-capture", b"--network-manifest-sha256", b"--capture-runtime-sha256")),
    ("controller_capture_cli", ("verify-network-attribution",), (b"--directory", b"--manifest-sha256")),
    ("controller_capture_cli", ("bind-slurm-sources",), (b"--live-job", b"--live-step", b"--final-accounting", b"--final-job")),
    ("controller_capture_cli", ("verify-slurm-sources",), (b"--slurm-sources", b"--slurm-sources-sha256")),
    ("controller_capture_cli", ("reconcile-scheduler",), (b"--slurm-sources", b"--slurm-sources-sha256")),
    ("controller_capture_cli", ("require-coverage",), (b"--launch-output", b"--launch-manifest-sha256")),
    ("controller_launch_cli", (), (b"start", b"status")),
    ("controller_capture_qualification", (), (b"run", b"verify", b"worker", b"peer-probe")),
    ("controller_capture_fault_qualification", (), (b"run", b"verify", b"worker")),
    ("controller_scheduler_inventory_qualification", (), (b"run", b"verify", b"worker", b"gateway", b"--configuration-sha256")),
    ("controller_scheduler_reconciliation_qualification", (), (b"run", b"verify", b"worker", b"gateway", b"--configuration-sha256")),
    ("controller_scheduler_execution_qualification", (), (b"run", b"verify", b"worker", b"--configuration-sha256", b"--manifest-sha256")),
    ("controller_apptainer_command_qualification", (), (b"run", b"verify", b"worker", b"--configuration-sha256", b"--manifest-sha256")),
    ("executable_mount_coverage_diagnostic", (), (b"--executable-sha256", b"--runtime-sha256", b"--output", b"--mark-scope")),
    ("controller_scheduler_rpc_qualification", (), (b"run", b"verify", b"--source-manifest-sha256", b"--client-sha256", b"--service-sha256")),
    ("network_dns_dynamic_qualification", (), (b"run", b"verify", b"--configuration-sha256", b"--manifest-sha256")),
    ("network_socket_subtree_qualification", (), (b"run", b"verify", b"--configuration-sha256", b"--manifest-sha256")),
])
def test_new_run_processing_clis_are_importable_from_the_complete_archive(
    tmp_path: Path, name: str, command: tuple[str, ...], actions: tuple[bytes, ...],
) -> None:
    from src.ambit.production_seven_channel_zipapp import build_production_seven_channel_zipapp_v01
    archive = tmp_path / "runtime.pyz"
    build_production_seven_channel_zipapp_v01(Path(__file__).resolve().parents[2], archive)
    result = subprocess.run([sys.executable, "-m", "src.ambit." + name, *command, "--help"], cwd=tmp_path,
                            env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                                 "PYTHONPATH": str(archive), "PYTHONDONTWRITEBYTECODE": "1"},
                            capture_output=True, check=False)
    assert result.returncode == 0, result.stderr.decode()
    missing = [action.decode("ascii") for action in actions if action not in result.stdout]
    assert not missing, f"{name} {' '.join(command)} help omits {missing}:\n{result.stdout.decode()}"
