from __future__ import annotations

from pathlib import Path

import pytest

import src.ambit.controller_capture_linux as module
from tests.ambit.test_production_runtime_subject_linux import _linux_fixture, BOOT_ID


def fixture(tmp_path: Path):
    proc, cgroup, boot = _linux_fixture(tmp_path)
    with (proc / "1234/status").open("a") as stream:
        stream.write("Uid:\t39200065\t39200065\t39200065\t39200065\n"
                     "Gid:\t39200065\t39200065\t39200065\t39200065\n")
    return dict(pid=1234, source_host="login-a", proc_root=proc,
                cgroup_root=cgroup, boot_id_path=boot)


def test_live_observation_retains_kernel_birth_and_credentials_without_inventing_a_job(tmp_path: Path) -> None:
    value = module.observe_controller_process(**fixture(tmp_path))
    assert value.pid == 1234 and value.uid == 39200065 and value.process_start_ticks == 4242
    assert value.process_identity == f"linux-process:{BOOT_ID}:1234:start:4242"
    assert "job_id" not in value.document()


def test_observer_rejects_pid_reuse_during_snapshot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    arguments = fixture(tmp_path)
    read = module._stable_read
    calls = 0
    def changed(path: Path, label: str) -> bytes:
        nonlocal calls
        payload = read(path, label)
        if path.name == "stat":
            calls += 1
            if calls == 2:
                return payload.replace(b" 4242 ", b" 4243 ")
        return payload
    monkeypatch.setattr(module, "_stable_read", changed)
    with pytest.raises(ValueError, match="changed during observation"):
        module.observe_controller_process(**arguments)


def test_observer_rejects_symlinked_cgroup_scope(tmp_path: Path) -> None:
    arguments = fixture(tmp_path)
    (arguments["proc_root"] / "1234/cgroup").write_bytes(b"0::/redirected\n")
    (arguments["cgroup_root"] / "redirected").symlink_to(arguments["cgroup_root"] / "system.slice", target_is_directory=True)
    with pytest.raises(ValueError, match="cgroup"):
        module.observe_controller_process(**arguments)
