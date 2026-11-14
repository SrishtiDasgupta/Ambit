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
                 returncode=0, descendants_remain=False, filesystem_readiness_failure=False, filesystem_exited=False, filesystem_clean=True,
                 executable_readiness_failure=False, executable_exited=False, executable_finalization_failure=False,
                 network_readiness_failure=False, network_exited=False, network_clean=True, network_finalization_failure=False):
    captured, frozen = store(tmp_path)
    captured.runtime_sha256 = "d" * 64
    cgroup = tmp_path / "cgroup"
    cgroup.mkdir()
    (cgroup / "cgroup.procs").write_text("")
    (cgroup / "cgroup.events").write_text("populated 0\n")
    launch = {**profile(), "schema_version": "ambit.controller-launch-plan/v0.6", "run_id": frozen.run_id,
              "credential_classification": "/var/lib/credentials.json", "credential_classification_sha256": "a" * 64,
              "network_capture_profile": "/var/lib/ambit/controller-profiles/network.json", "network_capture_profile_sha256": "f" * 64,
              "output_directory": str(tmp_path / "output"),
              "filesystem_capture_profile": "/var/lib/ambit/controller-profiles/filesystem.json",
              "filesystem_capture_profile_sha256": "c" * 64,
              "executable_capture_profile": "/var/lib/ambit/controller-profiles/executable.json", "executable_capture_profile_sha256": "e" * 64}
    if descendants_remain:
        launch['timeout_seconds'] = 1
    launch_path = tmp_path / "launch.json"
    launch_path.write_bytes(_canonical(launch))
    launch_path.chmod(0o400)
    executable = tmp_path / "executable"
    executable.write_bytes(b"fixture executable")
    events = []
    def initialize_credentials(**kwargs):
        (tmp_path / "output/credential-capture").mkdir(mode=0o700)
    def finish_credentials(**kwargs):
        captured._write(tmp_path / "output/credential-capture/SHA256SUMS", b"credential-fixture-marker\n")
        return {"continuous_coverage": False, "full_workflow_qualified": False}
    monkeypatch.setattr(module, "initialize_controller_credentials", initialize_credentials)
    monkeypatch.setattr(module, "require_controller_credentials_live", lambda **kwargs: None)
    monkeypatch.setattr(module, "finalize_controller_credentials", finish_credentials)
    def runtime_context(**kwargs):
        assert "enroll" in events and "release" not in events
        root = kwargs['destination']
        root.mkdir(mode=0o700)
        captured._write(root / 'SHA256SUMS', b'context-fixture-marker\n')
        return {'not_applicable_established': False, 'full_workflow_qualified': False}
    monkeypatch.setattr(module, 'capture_controller_runtime_context', runtime_context)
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
        def require_live(self):
            pass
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

    class FilesystemCapture:
        is_active = True
        def require_live(self):
            if filesystem_exited:
                raise ValueError("filesystem collector exited")
        def require_enrollment(self):
            assert "enroll" in events
            self.require_live()
        def stop(self, *, controller_finished_boottime_ns):
            assert controller_finished_boottime_ns == 180
            events.append("filesystem-drain")
            self.is_active = False
            root = tmp_path / "output/filesystem-capture"
            root.mkdir(mode=0o700)
            captured._write(root / "SHA256SUMS", b"filesystem-fixture-marker\n")
            return {"filesystem_channel_clean": filesystem_clean, "full_workflow_qualified": False}
        def abort(self, reason):
            events.append("abort-filesystem")
            self.is_active = False

    def activate_filesystem(**kwargs):
        assert kwargs["target_cgroup"] == cgroup
        events.append("filesystem-ready")
        if filesystem_readiness_failure:
            raise RuntimeError("filesystem readiness failed")
        return FilesystemCapture()
    monkeypatch.setattr(module, "activate_controller_filesystem_capture", activate_filesystem)

    class ExecutableCapture:
        is_active = True
        def require_live(self):
            if executable_exited: raise ValueError("executable collector exited")
        def require_enrollment(self):
            assert "enroll" in events
            self.require_live()
        def stop(self, *, controller_finished_boottime_ns):
            assert controller_finished_boottime_ns == 180
            events.append("executable-drain")
            self.is_active = False
            if executable_finalization_failure: raise ValueError("executable join failed")
            root = tmp_path / "output/executable-capture"
            root.mkdir(mode=0o700)
            captured._write(root / "SHA256SUMS", b"executable-fixture-marker\n")
            return {"executable_channel_clean": True, "full_workflow_qualified": False}
        def abort(self, reason):
            events.append("abort-executable")
            self.is_active = False
    def activate_executable(**kwargs):
        assert kwargs["target_cgroup"] == cgroup
        events.append("executable-ready")
        if executable_readiness_failure: raise RuntimeError("executable readiness failed")
        return ExecutableCapture()
    monkeypatch.setattr(module, "activate_controller_executable_capture", activate_executable)

    class NetworkCapture:
        is_active = True
        def require_live(self):
            if network_exited:
                raise ValueError('network collector exited')
        def require_enrollment(self):
            assert 'enroll' in events
            self.require_live()
        def stop(self, *, controller_finished_boottime_ns):
            assert controller_finished_boottime_ns == 180
            events.append('network-drain')
            if network_finalization_failure:
                raise ValueError('network finalization failed')
            self.is_active = False
            root = tmp_path / 'output/network-capture'
            root.mkdir(mode=0o700)
            captured._write(root / 'SHA256SUMS', b'network-fixture-marker\n')
            return {'network_channel_clean': network_clean, 'full_workflow_qualified': False}
        def abort(self, reason):
            events.append('abort-network')
            self.is_active = False
    def activate_network(**kwargs):
        assert kwargs['target_cgroup'] == cgroup
        events.append('network-ready')
        if network_readiness_failure:
            raise ValueError('network readiness failed')
        return NetworkCapture()
    monkeypatch.setattr(module, 'activate_controller_network_capture', activate_network)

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
    options = dict(store=captured, launch_plan=launch_path,
                   launch_plan_sha256=hashlib.sha256(launch_path.read_bytes()).hexdigest(), runtime=tmp_path / "runtime.pyz")
    return events, options


@pytest.mark.parametrize("returncode", [0, 1])
def test_launch_orders_sensor_readiness_enrollment_release_and_drain(tmp_path: Path, monkeypatch, returncode) -> None:
    events, options = setup_launch(tmp_path, monkeypatch, returncode=returncode)
    receipt = module.launch_controller(**options)
    assert events == ["ready", "filesystem-ready", "executable-ready", "network-ready", "spawn", "enroll", "release", "reap", "network-drain", "filesystem-drain", "drain", "executable-drain"]
    assert receipt["launch_result"]["process_returncode"] == returncode
    assert receipt["launch_result"]["process_capture"]["process_channel_clean"] is True
    assert receipt["launch_result"]["filesystem_capture"]["filesystem_channel_clean"] is True
    assert receipt["launch_result"]["event_channels_clean"] is True
    assert receipt["full_workflow_qualified"] is False
    assert receipt['launch_result']['schema_version'] == 'ambit.controller-launch-result/v0.7'
    assert receipt['launch_result']['runtime_context']['not_applicable_established'] is False
    assert 'runtime-context/SHA256SUMS' in (tmp_path / 'output/SHA256SUMS').read_text()


def test_runtime_context_failure_retains_prefix_without_releasing_controller(tmp_path, monkeypatch):
    events, options = setup_launch(tmp_path, monkeypatch)
    def failed(**kwargs):
        assert 'enroll' in events and 'release' not in events
        raise ValueError('runtime context changed')
    monkeypatch.setattr(module, 'capture_controller_runtime_context', failed)
    with pytest.raises(ValueError, match='runtime context changed'):
        module.launch_controller(**options)
    assert 'not-released' in events and 'release' not in events
    assert 'abort-network' in events and 'abort-capture' in events
    assert not (tmp_path / 'output/SHA256SUMS').exists()


def test_sensor_readiness_failure_prevents_controller_spawn(tmp_path: Path, monkeypatch) -> None:
    events, options = setup_launch(tmp_path, monkeypatch, readiness_failure=True)
    with pytest.raises(ProcessChannelRuntimeError, match="readiness"):
        module.launch_controller(**options)
    assert events == ["ready"]
    assert not (tmp_path / "output/SHA256SUMS").exists()


def test_credential_failure_preserves_task_outcome_and_reports_incomplete_capture(tmp_path, monkeypatch):
    events, options = setup_launch(tmp_path, monkeypatch)
    def failed(**kwargs):
        raise ValueError("credential capture failed")
    monkeypatch.setattr(module, "require_controller_credentials_live", failed)
    receipt = module.launch_controller(**options)
    assert receipt['launch_result']['process_returncode'] == 0
    assert 'credentials/health' in receipt['launch_result']['observation_failures']
    assert receipt['launch_result']['observation_complete'] is False
    assert "terminate-child" not in events and 'terminate-scope' not in events
    assert {'network-drain', 'executable-drain', 'filesystem-drain', 'drain'} <= set(events)
    assert not (tmp_path / "output/SHA256SUMS").exists()


def test_new_live_launch_does_not_silently_omit_credential_capture(tmp_path, monkeypatch):
    _events, options = setup_launch(tmp_path, monkeypatch)
    path = options["launch_plan"]
    value = json.loads(path.read_bytes())
    value["schema_version"] = "ambit.controller-launch-plan/v0.5"
    del value["credential_classification"]
    del value["credential_classification_sha256"]
    path.chmod(0o600)
    path.write_bytes(_canonical(value))
    path.chmod(0o400)
    options["launch_plan_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="credential classification"):
        module.launch_controller(**options)


def test_enrollment_failure_never_releases_controller_and_aborts_after_reaping(tmp_path: Path, monkeypatch) -> None:
    events, options = setup_launch(tmp_path, monkeypatch, enrollment_failure=True)
    with pytest.raises(ValueError, match="enrollment failed"):
        module.launch_controller(**options)
    assert events == ["ready", "filesystem-ready", "executable-ready", "network-ready", "spawn", "enroll", "terminate-child", "not-released", "reap", "abort-network", "abort-executable", "abort-filesystem", "abort-capture"]
    assert not (tmp_path / "output/SHA256SUMS").exists()


def test_remaining_descendants_use_declared_deadline_instead_of_observer_drain_timeout(tmp_path: Path, monkeypatch) -> None:
    events, options = setup_launch(tmp_path, monkeypatch, descendants_remain=True)
    receipt = module.launch_controller(**options)
    report = receipt['launch_result']
    assert report['process_returncode'] == 0
    assert report['workload_stop_reason'] == 'workload-deadline'
    assert report['workload_scope_empty'] is True
    assert report['observation_failures'] == {}
    assert report['event_channels_clean'] is True
    assert 'terminate-scope' in events
    assert 'terminate-child' not in events
    assert {'network-drain', 'executable-drain', 'filesystem-drain', 'drain'} <= set(events)
    assert not (tmp_path / "output/SHA256SUMS").exists()


def test_filesystem_readiness_failure_aborts_process_before_any_spawn(tmp_path, monkeypatch):
    events, options = setup_launch(tmp_path, monkeypatch, filesystem_readiness_failure=True)
    with pytest.raises(RuntimeError, match="filesystem readiness"):
        module.launch_controller(**options)
    assert events == ["ready", "filesystem-ready", "abort-capture"]
    assert not (tmp_path / "output/SHA256SUMS").exists()


def test_early_filesystem_exit_prevents_controller_release(tmp_path, monkeypatch):
    events, options = setup_launch(tmp_path, monkeypatch, filesystem_exited=True)
    with pytest.raises(ValueError, match="filesystem collector exited"):
        module.launch_controller(**options)
    assert "release" not in events
    assert events[-2:] == ["abort-filesystem", "abort-capture"]
    assert not (tmp_path / "output/SHA256SUMS").exists()


def test_old_process_only_profile_cannot_start_a_new_live_launch(tmp_path, monkeypatch):
    events, options = setup_launch(tmp_path, monkeypatch)
    path = options["launch_plan"]
    value = json.loads(path.read_bytes())
    value["schema_version"] = "ambit.controller-launch-plan/v0.2"
    del value["filesystem_capture_profile"]
    del value["filesystem_capture_profile_sha256"]
    del value["executable_capture_profile"]
    del value["executable_capture_profile_sha256"]
    del value['network_capture_profile']
    del value['network_capture_profile_sha256']
    del value["credential_classification"]
    del value["credential_classification_sha256"]
    # Exercise live-epoch rejection of a valid historical profile, not an
    # earlier schema error from leaving newer fields in the fixture.
    assert module.decode_controller_launch_plan(_canonical(value)) == value
    path.chmod(0o600)
    path.write_bytes(_canonical(value))
    path.chmod(0o400)
    options["launch_plan_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="process and filesystem"):
        module.launch_controller(**options)
    assert events == []
    assert not (tmp_path / "output").exists()


def test_zero_controller_exit_does_not_override_failed_filesystem_trace(tmp_path, monkeypatch):
    _events, options = setup_launch(tmp_path, monkeypatch, returncode=0, filesystem_clean=False)
    report = module.launch_controller(**options)["launch_result"]
    assert report["process_returncode"] == 0
    assert report["filesystem_capture"]["filesystem_channel_clean"] is False
    assert report["process_capture"]["process_channel_clean"] is True
    assert report["event_channels_clean"] is False
    assert report["full_workflow_qualified"] is False


def test_executable_readiness_failure_aborts_both_owned_sources_without_spawn(tmp_path, monkeypatch):
    events, options = setup_launch(tmp_path, monkeypatch, executable_readiness_failure=True)
    with pytest.raises(RuntimeError, match="executable readiness"):
        module.launch_controller(**options)
    assert events == ["ready", "filesystem-ready", "executable-ready", "abort-filesystem", "abort-capture"]
    assert not (tmp_path / "output/SHA256SUMS").exists()


def test_executable_exit_prevents_release_and_aborts_all_owned_captures(tmp_path, monkeypatch):
    events, options = setup_launch(tmp_path, monkeypatch, executable_exited=True)
    with pytest.raises(ValueError, match="executable collector exited"):
        module.launch_controller(**options)
    assert "spawn" not in events
    assert events[-3:] == ["abort-executable", "abort-filesystem", "abort-capture"]


def test_observed_task_exit_survives_later_executable_join_failure(tmp_path, monkeypatch):
    events, options = setup_launch(tmp_path, monkeypatch, executable_finalization_failure=True)
    receipt = module.launch_controller(**options)
    assert receipt['launch_result']['process_returncode'] == 0
    assert 'executable/finalize' in receipt['launch_result']['observation_failures']
    result = json.loads((tmp_path / "output/task-exit.json").read_bytes())
    assert result["process_returncode"] == 0
    assert result["pid"] == 1234
    assert not (tmp_path / "output/SHA256SUMS").exists()


def test_scope_population_parser_rejects_missing_or_ambiguous_kernel_state(tmp_path: Path) -> None:
    for payload in ("", "populated 2\n", "populated 0\npopulated 1\n"):
        (tmp_path / "cgroup.events").write_text(payload)
        with pytest.raises(ValueError, match="population"):
            module._controller_scope_populated(tmp_path)


@pytest.mark.parametrize('option', ['network_readiness_failure', 'network_exited'])
def test_network_failure_prevents_spawn_and_cleans_owned_prefix(tmp_path, monkeypatch, option):
    events, options = setup_launch(tmp_path, monkeypatch, **{option: True})
    with pytest.raises(ValueError, match='network'):
        module.launch_controller(**options)
    assert 'spawn' not in events
    assert events[-3:] == ['abort-executable', 'abort-filesystem', 'abort-capture']
    assert not (tmp_path / 'output/SHA256SUMS').exists()


def test_network_loss_does_not_change_task_exit_but_invalidates_trace_quality(tmp_path, monkeypatch):
    events, options = setup_launch(tmp_path, monkeypatch, network_clean=False)
    report = module.launch_controller(**options)['launch_result']
    assert report['process_returncode'] == 0
    assert report['network_capture']['network_channel_clean'] is False
    assert report['event_channels_clean'] is False


def test_network_finalization_failure_retains_task_exit_and_finishes_other_sources(tmp_path, monkeypatch):
    events, options = setup_launch(tmp_path, monkeypatch, network_finalization_failure=True)
    receipt = module.launch_controller(**options)
    assert 'network/finalize' in receipt['launch_result']['observation_failures']
    assert json.loads((tmp_path / 'output/task-exit.json').read_bytes())['process_returncode'] == 0
    assert events[-1] == 'abort-network'
    assert {'filesystem-drain', 'executable-drain', 'drain'} <= set(events)
    assert 'terminate-child' not in events and 'terminate-scope' not in events
    assert not (tmp_path / 'output/SHA256SUMS').exists()
