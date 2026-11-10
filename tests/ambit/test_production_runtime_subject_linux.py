from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from src.ambit.production_runtime_subject_linux import (
    ProductionRuntimeSubjectLinuxError,
    observe_production_runtime_subject,
)


BOOT_ID = "292742ba-1227-4ef5-972e-12856c2032cd"


def _linux_fixture(tmp_path: Path) -> tuple[Path, Path, Path]:
    proc = tmp_path / "proc"
    process = proc / "1234"
    process.mkdir(parents=True)
    suffix = ["S"] + ["0"] * 18 + ["4242"] + ["0"] * 5
    (process / "stat").write_text(
        f"1234 (worker with spaces) {' '.join(suffix)}\n", encoding="ascii"
    )
    (process / "status").write_text(
        "Name:\tworker\nPid:\t1234\nTgid:\t1234\n", encoding="ascii"
    )
    (process / "cgroup").write_text(
        "0::/system.slice/slurmstepd.scope/job_14156/step_0/user/task_0\n",
        encoding="ascii",
    )
    executable = tmp_path / "worker"
    executable.write_bytes(b"ELF-fixture")
    executable.chmod(0o500)
    (process / "exe").symlink_to(executable)
    cgroup = tmp_path / "cgroup"
    (cgroup / "system.slice/slurmstepd.scope/job_14156/step_0/user/task_0").mkdir(
        parents=True
    )
    boot_id = tmp_path / "boot_id"
    boot_id.write_text(f"{BOOT_ID}\n", encoding="ascii")
    return proc, cgroup, boot_id


def test_observe_production_runtime_subject_binds_live_kernel_facts(
    tmp_path: Path,
) -> None:
    proc, cgroup, boot_id = _linux_fixture(tmp_path)

    result = observe_production_runtime_subject(
        run_id="production-lifecycle-20261015-001",
        cluster_name="white-lion",
        job_id=14156,
        step_id="14156.0",
        node_name="white-lion-node3",
        pid=1234,
        proc_root=proc,
        cgroup_root=cgroup,
        boot_id_path=boot_id,
    )

    assert result.pid == 1234
    assert result.tgid == 1234
    assert result.process_start_ticks == 4242
    assert result.cgroup_path.endswith("job_14156/step_0/user/task_0")
    assert result.cgroup_id == (
        cgroup / "system.slice/slurmstepd.scope/job_14156/step_0/user/task_0"
    ).stat().st_ino
    assert result.executable_sha256 == hashlib.sha256(b"ELF-fixture").hexdigest()


def test_process_identity_does_not_depend_on_command_name_encoding(tmp_path: Path) -> None:
    proc, cgroup, boot_id = _linux_fixture(tmp_path)
    path = proc / "1234/stat"
    path.write_bytes(path.read_bytes().replace(b"worker with spaces", b"worker)\xff"))
    path = proc / "1234/status"
    path.write_bytes(path.read_bytes().replace(b"Name:\tworker", b"Name:\tworker\xff"))
    result = observe_production_runtime_subject(
        run_id="independent-workflow", cluster_name="white-lion", job_id=14156, step_id="14156.0",
        node_name="white-lion-node3", pid=1234, proc_root=proc, cgroup_root=cgroup, boot_id_path=boot_id,
    )
    assert result.pid == 1234 and result.process_start_ticks == 4242


def test_observer_rejects_changed_process_lifetime(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    proc, cgroup, boot_id = _linux_fixture(tmp_path)
    stat_path = proc / "1234/stat"
    original = stat_path.read_bytes()
    calls = 0

    def changing_read(path: Path, label: str) -> bytes:
        nonlocal calls
        payload = path.read_bytes()
        if path == stat_path:
            calls += 1
            if calls == 2:
                return original.replace(b" 4242 ", b" 4243 ")
        return payload

    monkeypatch.setattr(
        "src.ambit.production_runtime_subject_linux._stable_read",
        changing_read,
    )

    with pytest.raises(
        ProductionRuntimeSubjectLinuxError,
        match="process lifetime changed",
    ):
        observe_production_runtime_subject(
            run_id="production-lifecycle-20261015-001",
            cluster_name="white-lion",
            job_id=14156,
            step_id="14156.0",
            node_name="white-lion-node3",
            pid=1234,
            proc_root=proc,
            cgroup_root=cgroup,
            boot_id_path=boot_id,
        )


def test_observer_rejects_cgroup_id_substitution(tmp_path: Path) -> None:
    proc, cgroup, boot_id = _linux_fixture(tmp_path)

    with pytest.raises(
        ProductionRuntimeSubjectLinuxError,
        match="cgroup_id disagrees",
    ):
        observe_production_runtime_subject(
            run_id="production-lifecycle-20261015-001",
            cluster_name="white-lion",
            job_id=14156,
            step_id="14156.0",
            node_name="white-lion-node3",
            pid=1234,
            expected_cgroup_id=1,
            proc_root=proc,
            cgroup_root=cgroup,
            boot_id_path=boot_id,
        )


def test_observer_rejects_non_unified_cgroup_membership(tmp_path: Path) -> None:
    proc, cgroup, boot_id = _linux_fixture(tmp_path)
    (proc / "1234/cgroup").write_text(
        "2:cpu:/system.slice/job_14156\n", encoding="ascii"
    )

    with pytest.raises(
        ProductionRuntimeSubjectLinuxError,
        match="cgroup v2 membership",
    ):
        observe_production_runtime_subject(
            run_id="production-lifecycle-20261015-001",
            cluster_name="white-lion",
            job_id=14156,
            step_id="14156.0",
            node_name="white-lion-node3",
            pid=1234,
            proc_root=proc,
            cgroup_root=cgroup,
            boot_id_path=boot_id,
        )
