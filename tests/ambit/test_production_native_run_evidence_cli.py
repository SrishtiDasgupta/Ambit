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
