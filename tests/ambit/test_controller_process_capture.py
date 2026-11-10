from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit import controller_process_capture as module
from src.ambit.controller_capture import _canonical
from src.ambit.controller_process_capture import activate_controller_process_capture, verify_controller_process_capture
from src.ambit.process_channel_runtime import ProcessChannelRuntimeError
from src.ambit.schemas.process_sensor_records import ExecEvent, ProcessEventKind
from src.ambit.storage.jsonl_process_sensor_records import decode_process_sensor_stream, encode_process_sensor_record
from tests.ambit.test_controller_capture import store, subject
from tests.ambit.test_jsonl_process_sensor_records import context, common, started, stopped
from tests.ambit.test_process_channel_runtime import FakeSystem, Handle
from tests.ambit.test_controller_capture_launcher import profile as launch_profile


def fixture(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    captured, frozen = store(tmp_path)
    captured.runtime_sha256 = "d" * 64
    clock = iter((110, 120, 130))
    captured._clock = lambda: next(clock)
    cgroot = tmp_path / "cgroupfs"
    cgroup = cgroot / "ambit/controller-a"
    cgroup.mkdir(parents=True)
    installed = tmp_path / "installed"
    installed.mkdir(mode=0o700)
    monkeypatch.setattr(module, "_INSTALLED_ROOT", installed)
    monkeypatch.setattr(module, "_CGROUP_ROOT", cgroot)
    from src.ambit import controller_capture_launcher_linux as launcher
    monkeypatch.setattr(launcher, "_CONTROLLER_CGROUP_ROOT", cgroot)
    profile = {"schema_version": "ambit.controller-process-capture-profile/v0.1",
               "ring_capacity_bytes": 262144, "drain_interval_microseconds": 100000,
               "readiness_timeout_seconds": 7, "stop_timeout_seconds": 11}
    for role in ("collector", "bpf_object", "cgroup_probe"):
        path = installed / role
        path.write_bytes(("frozen-" + role).encode())
        path.chmod(0o444 if role == "bpf_object" else 0o555)
        profile[role] = str(path)
        profile[role + "_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    path = tmp_path / "process-profile.json"
    path.write_bytes(_canonical(profile))
    path.chmod(0o400)
    launch = {**launch_profile(), "run_id": frozen.run_id, "output_directory": str(tmp_path),
              "cgroup_directory": str(cgroup),
              "process_capture_profile": str(path),
              "process_capture_profile_sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    launch_path = tmp_path / "launch.json"
    launch_path.write_bytes(_canonical(launch))
    launch_path.chmod(0o400)
    options = dict(store=captured, run_id=frozen.run_id, profile_path=path,
                   profile_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                   launch_plan_path=launch_path, launch_plan_sha256=hashlib.sha256(_canonical(launch)).hexdigest(), target_cgroup=cgroup,
                   target_cgroup_id=42, output_directory=tmp_path / "process-capture")
    return captured, frozen, profile, options


class ControllerSystem(FakeSystem):
    def start_collector(self, request):
        self.actions.append("start")
        ctx = replace(context(), node_name="login-a", target_cgroup_id=request.target_cgroup_id,
                      target_cgroup_path=str(request.target_cgroup), cluster_name=request.cluster_name,
                      sensor_binary_sha256=hashlib.sha256(request.executable.read_bytes()).hexdigest(),
                      ring_buffer_capacity_bytes=request.ring_capacity_bytes,
                      drain_interval_microseconds=request.drain_interval_microseconds)
        event = replace(common(1, boot_ns=140), pid=1234, tgid=1234, uid=39200065, gid=39200065, cgroup_id=42)
        from src.ambit.schemas.process_sensor_records import ProcessLifecycleEvent
        records = (ctx, started(), ProcessLifecycleEvent(event, ProcessEventKind.EXEC,
                   ExecEvent(1234, 1234, b"/usr/bin/controller", False)),
                   replace(stopped(), boot_ns=200, kernel_events_observed=1 + self.loss,
                           ring_events_submitted=1, ring_reservation_failures=self.loss,
                           userspace_events_received=1, events_written=1))
        request.final_output.write_bytes(b"".join(encode_process_sensor_record(value) for value in records))
        request.stderr_output.write_bytes(b"")
        return Handle(request)


def enroll_and_finish(captured, frozen, options) -> None:
    captured.enroll(run_id=frozen.run_id, subject=subject(), requester_uid=captured.trusted_uid,
                     launch_plan_sha256=options["launch_plan_sha256"])
    captured.record(run_id=frozen.run_id, request={"sequence": 1, "stage": "prepare", "kind": "begin-tool",
                    "payload_sha256": "b" * 64}, peer_pid=1234, peer_uid=39200065, subject=subject())
    captured.record(run_id=frozen.run_id, request={"sequence": 2, "stage": "terminal-success", "kind": "terminal",
                    "payload_sha256": "b" * 64}, peer_pid=1234, peer_uid=39200065, subject=subject())


def test_process_capture_reuses_native_runtime_and_replays_enrollment_scope(tmp_path: Path, monkeypatch) -> None:
    captured, frozen, _profile, options = fixture(tmp_path, monkeypatch)
    system = ControllerSystem()
    session = activate_controller_process_capture(**options, system=system)
    assert system.actions == ["start", "ready"]
    enroll_and_finish(captured, frozen, options)
    receipt = session.stop(controller_finished_boottime_ns=180)
    assert system.actions == ["start", "ready", "request-stop", "wait-stop"]
    assert receipt["process_channel_clean"] is True
    assert receipt["full_workflow_qualified"] is False
    replay = verify_controller_process_capture(store=captured, directory=options["output_directory"],
                                               expected_manifest_sha256=receipt["manifest_sha256"])
    assert replay["controller_process_identity"] == subject().process_identity
    assert replay["clock_domain_id"] == "linux-boottime:" + subject().boot_id
    assert replay["event_count"] == 1
    assert replay["task_id"] == frozen.task_id


def test_detected_loss_is_retained_separately_from_controller_declarations(tmp_path: Path, monkeypatch) -> None:
    captured, frozen, _profile, options = fixture(tmp_path, monkeypatch)
    session = activate_controller_process_capture(**options, system=ControllerSystem(loss=1, exit_code=4))
    enroll_and_finish(captured, frozen, options)
    receipt = session.stop(controller_finished_boottime_ns=180)
    assert receipt["process_channel_clean"] is False
    assert receipt["lost_record_count"] == 1
    assert receipt["disposition"] == "failed"
    assert captured.verify(frozen.run_id)["workflow_state"] == "proposals-only"


def test_readiness_failure_retains_prefix_without_publication(tmp_path: Path, monkeypatch) -> None:
    _captured, _frozen, _profile, options = fixture(tmp_path, monkeypatch)
    system = ControllerSystem(readiness_failure=True)
    with pytest.raises(ProcessChannelRuntimeError, match="readiness"):
        activate_controller_process_capture(**options, system=system)
    root = options["output_directory"]
    assert (root / "native/runtime-failure.json").exists()
    assert not (root / "SHA256SUMS").exists()


def test_capture_refuses_changed_or_untrusted_collector_before_start(tmp_path: Path, monkeypatch) -> None:
    _captured, _frozen, profile, options = fixture(tmp_path, monkeypatch)
    collector = Path(profile["collector"])
    collector.chmod(0o755)
    collector.write_bytes(b"changed collector")
    collector.chmod(0o555)
    system = ControllerSystem()
    with pytest.raises(ValueError, match="artifact"):
        activate_controller_process_capture(**options, system=system)
    assert system.actions == []


@pytest.mark.parametrize("edit", ["host", "missing-field"])
def test_replay_rejects_a_resealed_invalid_capture_binding(tmp_path: Path, monkeypatch, edit) -> None:
    captured, frozen, _profile, options = fixture(tmp_path, monkeypatch)
    session = activate_controller_process_capture(**options, system=ControllerSystem())
    enroll_and_finish(captured, frozen, options)
    receipt = session.stop(controller_finished_boottime_ns=180)
    binding = options["output_directory"] / "binding.json"
    value = json.loads(binding.read_bytes())
    if edit == "host":
        value["source_host"] = "another-host"
    else:
        del value["run_id"]
    binding.chmod(0o600)
    binding.write_bytes(_canonical(value))
    binding.chmod(0o400)
    marker = options["output_directory"] / "SHA256SUMS"
    marker.chmod(0o600)
    marker.write_bytes(module._manifest(options["output_directory"], captured.trusted_uid))
    marker.chmod(0o400)
    with pytest.raises(ValueError, match="binding|manifest"):
        verify_controller_process_capture(store=captured, directory=options["output_directory"],
                                          expected_manifest_sha256=hashlib.sha256(marker.read_bytes()).hexdigest())


def test_resealed_profile_substitution_disagrees_with_the_enrolled_launch(tmp_path: Path, monkeypatch) -> None:
    captured, frozen, _profile, options = fixture(tmp_path, monkeypatch)
    session = activate_controller_process_capture(**options, system=ControllerSystem())
    enroll_and_finish(captured, frozen, options)
    session.stop(controller_finished_boottime_ns=180)
    root = options["output_directory"]
    profile_path = root / "profile.json"
    profile = json.loads(profile_path.read_bytes())
    profile["readiness_timeout_seconds"] = 9
    profile_path.chmod(0o600)
    profile_path.write_bytes(_canonical(profile))
    profile_path.chmod(0o400)
    marker = root / "SHA256SUMS"
    marker.chmod(0o600)
    marker.write_bytes(module._manifest(root, captured.trusted_uid))
    marker.chmod(0o400)
    with pytest.raises(ValueError, match="profile|launch"):
        verify_controller_process_capture(store=captured, directory=root,
                                          expected_manifest_sha256=hashlib.sha256(marker.read_bytes()).hexdigest())


@pytest.mark.parametrize("change", [{"node_name": "different-host"},
                                   {"boot_id": "12345678-1234-1234-1234-123456789abc"}])
def test_clean_stream_from_another_host_or_boot_cannot_bind_to_the_controller(tmp_path: Path, monkeypatch, change) -> None:
    captured, frozen, _profile, options = fixture(tmp_path, monkeypatch)
    class OtherHost(ControllerSystem):
        def start_collector(self, request):
            handle = super().start_collector(request)
            records = list(decode_process_sensor_stream(request.final_output.read_bytes()))
            records[0] = replace(records[0], **change)
            request.final_output.write_bytes(b"".join(encode_process_sensor_record(value) for value in records))
            return handle
    session = activate_controller_process_capture(**options, system=OtherHost())
    enroll_and_finish(captured, frozen, options)
    with pytest.raises(ValueError, match="context|capture interval"):
        session.stop(controller_finished_boottime_ns=180)
    assert not (options["output_directory"] / "SHA256SUMS").exists()


def test_zero_loss_without_controller_exec_does_not_establish_controller_coverage(tmp_path: Path, monkeypatch) -> None:
    captured, frozen, _profile, options = fixture(tmp_path, monkeypatch)
    class OtherProcess(ControllerSystem):
        def start_collector(self, request):
            handle = super().start_collector(request)
            records = list(decode_process_sensor_stream(request.final_output.read_bytes()))
            records[2] = replace(records[2], common=replace(records[2].common, pid=9999, tgid=9999),
                                  event=ExecEvent(9999, 9999, b"/usr/bin/other", False))
            request.final_output.write_bytes(b"".join(encode_process_sensor_record(value) for value in records))
            return handle
    session = activate_controller_process_capture(**options, system=OtherProcess())
    enroll_and_finish(captured, frozen, options)
    receipt = session.stop(controller_finished_boottime_ns=180)
    assert receipt["lost_record_count"] == 0
    assert receipt["disposition"] == "collected"
    assert receipt["controller_exec_observation_count"] == 0
    assert receipt["process_channel_clean"] is False
    assert receipt["failure_code"] == "controller-exec-not-observed"


def test_clean_collector_that_stopped_before_controller_completion_is_not_publishable(tmp_path: Path, monkeypatch) -> None:
    captured, frozen, _profile, options = fixture(tmp_path, monkeypatch)
    session = activate_controller_process_capture(**options, system=ControllerSystem())
    enroll_and_finish(captured, frozen, options)
    with pytest.raises(ValueError, match="capture interval"):
        session.stop(controller_finished_boottime_ns=250)
    assert not (options["output_directory"] / "SHA256SUMS").exists()


def test_capture_does_not_copy_private_launch_environment_values(tmp_path: Path, monkeypatch) -> None:
    captured, frozen, _profile, options = fixture(tmp_path, monkeypatch)
    path = options["launch_plan_path"]
    document = json.loads(path.read_bytes())
    document["environment"] = {"PRIVATE_FIXTURE_TOKEN": "fixture-private-value-should-stay-in-configuration"}
    path.chmod(0o600)
    path.write_bytes(_canonical(document))
    path.chmod(0o400)
    options["launch_plan_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    session = activate_controller_process_capture(**options, system=ControllerSystem())
    enroll_and_finish(captured, frozen, options)
    session.stop(controller_finished_boottime_ns=180)
    for member in options["output_directory"].rglob("*"):
        if member.is_file():
            assert b"fixture-private-value-should-stay-in-configuration" not in member.read_bytes()


def test_controller_admin_cli_replays_the_pinned_process_boundary(tmp_path: Path, monkeypatch, capsys) -> None:
    from src.ambit import controller_capture_cli as cli
    captured, frozen, _profile, options = fixture(tmp_path, monkeypatch)
    session = activate_controller_process_capture(**options, system=ControllerSystem())
    enroll_and_finish(captured, frozen, options)
    receipt = session.stop(controller_finished_boottime_ns=180)
    monkeypatch.setattr(cli, "_configuration", lambda args: captured)
    monkeypatch.setattr(cli, "require_pinned_runtime", lambda *args: None)
    assert cli.main(["verify-process", "--registry-root", str(tmp_path / "registry"),
                     "--capture-root", str(captured.root), "--runtime", str(tmp_path / "runtime.pyz"),
                     "--runtime-sha256", "d" * 64, "--python-sha256", "e" * 64,
                     "--directory", str(options["output_directory"]),
                     "--manifest-sha256", receipt["manifest_sha256"]]) == 0
    assert json.loads(capsys.readouterr().out)["process_channel_clean"] is True
