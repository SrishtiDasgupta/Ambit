from __future__ import annotations

import hashlib
import json
import os
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit import controller_capture_launcher_linux as module
from src.ambit.controller_capture import _canonical
from src.ambit.process_channel_runtime import ProcessChannelRuntimeError
from tests.ambit.test_controller_capture import store, subject
from tests.ambit.test_controller_capture_launcher import profile


def setup_launch(tmp_path: Path, monkeypatch, *, readiness_failure=False, enrollment_failure=False,
                 returncode=0, descendants_remain=False):
    captured, frozen = store(tmp_path)
    captured.runtime_sha256 = "d" * 64
    cgroup = tmp_path / "cgroup"
    cgroup.mkdir()
    (cgroup / "cgroup.procs").write_text("")
    (cgroup / "cgroup.events").write_text("populated 0\n")
    launch = {**profile(), "run_id": frozen.run_id, "output_directory": str(tmp_path / "output")}
    launch_path = tmp_path / "launch.json"
    launch_path.write_bytes(_canonical(launch))
    launch_path.chmod(0o400)
    executable = tmp_path / "executable"
    executable.write_bytes(b"fixture executable")
    events = []
    monkeypatch.setattr(module.os, "geteuid", lambda: 0)
    monkeypatch.setattr(module.sys, "platform", "linux")
    monkeypatch.setattr(module, "_probe_receiver", lambda *args: None)
    monkeypatch.setattr(module, "_controller_cgroup", lambda value: cgroup)
    monkeypatch.setattr(module, "_executable_descriptor", lambda *args: os.open(executable, os.O_RDONLY))
    monkeypatch.setattr(module, "read_host_clock_ns", lambda source: 180)
    monkeypatch.setattr(module, "observe_controller_process", lambda **kwargs: replace(subject(), cgroup_id=cgroup.stat().st_ino))
    enroll = captured.enroll

    def enrollment(**kwargs):
        assert kwargs["requester_uid"] == 0
        events.append("enroll")
        if enrollment_failure:
            raise ValueError("enrollment failed")
        return enroll(**{**kwargs, "requester_uid": captured.trusted_uid})
    monkeypatch.setattr(captured, "enroll", enrollment)

    class Capture:
        is_active = True
        def stop(self, *, controller_finished_boottime_ns):
            assert controller_finished_boottime_ns == 180
            events.append("drain")
            self.is_active = False
            root = tmp_path / "output/process-capture"
            root.mkdir(mode=0o700)
            captured._write(root / "SHA256SUMS", b"fixture-marker\n")
            return {"process_channel_clean": True, "full_workflow_qualified": False}
        def abort(self, reason):
            events.append("abort-capture")
            self.is_active = False

    def activate(**kwargs):
        assert kwargs["target_cgroup"] == cgroup
        events.append("ready")
        if readiness_failure:
            raise ProcessChannelRuntimeError("readiness failed")
        return Capture()
    monkeypatch.setattr(module, "activate_controller_process_capture", activate)

    class Child:
        pid = 1234
        finished = False
        def __init__(self, argv, **kwargs):
            events.append("spawn")
            self.release = os.dup(kwargs["pass_fds"][0])
        def wait(self, timeout=None):
            if not self.finished:
                payload = os.read(self.release, 65536)
                os.close(self.release)
                if payload:
                    assert "enroll" in events
                    assert json.loads(payload)["schema_version"] == "ambit.controller-release/v0.1"
                    events.append("release")
                else:
                    events.append("not-released")
                self.finished = True
                (cgroup / "cgroup.procs").write_text("9999\n" if descendants_remain else "")
                (cgroup / "cgroup.events").write_text("populated 1\n" if descendants_remain else "populated 0\n")
                events.append("reap")
            return returncode
        def poll(self):
            return returncode if self.finished else None
    monkeypatch.setattr(module.subprocess, "Popen", Child)
    monkeypatch.setattr(module.os, "killpg", lambda *args: events.append("terminate-child"))

    def terminate_scope(*args):
        events.append("terminate-scope")
        (cgroup / "cgroup.events").write_text("populated 0\n")
    monkeypatch.setattr(module, "_terminate_controller_scope", terminate_scope)
    if descendants_remain:
        monkeypatch.setattr(module, "_wait_controller_scope_empty", lambda *args: (_ for _ in ()).throw(ValueError("descendants remain")))
    options = dict(store=captured, launch_plan=launch_path,
                   launch_plan_sha256=hashlib.sha256(launch_path.read_bytes()).hexdigest(), runtime=tmp_path / "runtime.pyz")
    return events, options


@pytest.mark.parametrize("returncode", [0, 1])
def test_launch_orders_sensor_readiness_enrollment_release_and_drain(tmp_path: Path, monkeypatch, returncode) -> None:
    events, options = setup_launch(tmp_path, monkeypatch, returncode=returncode)
    receipt = module.launch_controller(**options)
    assert events == ["ready", "spawn", "enroll", "release", "reap", "drain"]
    assert receipt["launch_result"]["process_returncode"] == returncode
    assert receipt["launch_result"]["process_capture"]["process_channel_clean"] is True
    assert receipt["full_workflow_qualified"] is False


def test_sensor_readiness_failure_prevents_controller_spawn(tmp_path: Path, monkeypatch) -> None:
    events, options = setup_launch(tmp_path, monkeypatch, readiness_failure=True)
    with pytest.raises(ProcessChannelRuntimeError, match="readiness"):
        module.launch_controller(**options)
    assert events == ["ready"]
    assert not (tmp_path / "output/SHA256SUMS").exists()


def test_enrollment_failure_never_releases_controller_and_aborts_after_reaping(tmp_path: Path, monkeypatch) -> None:
    events, options = setup_launch(tmp_path, monkeypatch, enrollment_failure=True)
    with pytest.raises(ValueError, match="enrollment failed"):
        module.launch_controller(**options)
    assert events == ["ready", "spawn", "enroll", "terminate-child", "not-released", "reap", "abort-capture"]
    assert not (tmp_path / "output/SHA256SUMS").exists()


def test_background_descendants_prevent_clean_finalization(tmp_path: Path, monkeypatch) -> None:
    events, options = setup_launch(tmp_path, monkeypatch, descendants_remain=True)
    with pytest.raises(ValueError, match="descendants remain"):
        module.launch_controller(**options)
    assert events[-2:] == ["terminate-scope", "abort-capture"]
    assert "drain" not in events
    assert not (tmp_path / "output/SHA256SUMS").exists()


def test_scope_population_parser_rejects_missing_or_ambiguous_kernel_state(tmp_path: Path) -> None:
    for payload in ("", "populated 2\n", "populated 0\npopulated 1\n"):
        (tmp_path / "cgroup.events").write_text(payload)
        with pytest.raises(ValueError, match="population"):
            module._controller_scope_populated(tmp_path)
