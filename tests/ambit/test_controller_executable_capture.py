from __future__ import annotations

import hashlib
import json
import os
import stat
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.controller_capture import _canonical
from src.ambit.controller_executable_capture import activate_controller_executable_capture, verify_controller_executable_capture
from src.ambit.schemas.trusted_successful_exec import TrustedSuccessfulExecObservation
from src.ambit.storage.json_trusted_executable_handoff import decode_trusted_executable_handoff_stream, encode_trusted_executable_handoff_stream
from src.ambit.storage.json_trusted_successful_exec import decode_trusted_successful_exec_stream, encode_trusted_successful_exec_stream
from tests.ambit import test_controller_process_capture as process
from tests.ambit.test_controller_capture import subject
from tests.ambit.test_trusted_executable_authority_runtime import _System
from tests.ambit.test_trusted_executable_handoff import observation, terminal


class System(_System):
    def __init__(self):
        self.clocks = iter((1, 50, 200, 210))
        self.alive = True
    def cgroup_id(self, path): return 42
    def boot_time_ns(self): return next(self.clocks)
    def host_identity(self): return subject().source_host, subject().boot_id
    def collectors_are_alive(self, handle): return self.alive
    def start(self, request):
        handle = super().start(request)
        pair = decode_trusted_executable_handoff_stream(request.handoff_final.read_bytes())
        producer = request.producer_instance_id
        event = replace(observation(), producer_instance_id=producer, event_sequence=1, observed_boot_ns=139,
                        schema_version=pair[0].schema_version,
                        caller_tgid=1234, caller_start_ticks=4242, caller_cgroup_path=str(request.configuration.target_cgroup),
                        caller_cgroup_id=42, observed_descriptor_path=b"/usr/bin/controller")
        end = replace(terminal(), producer_instance_id=producer, schema_version=pair[0].schema_version)
        request.handoff_final.write_bytes(encode_trusted_executable_handoff_stream((pair[0], event, end)))
        path = request.successful_exec_stderr.parent / request.successful_exec_final_name
        pair = decode_trusted_successful_exec_stream(path.read_bytes())
        successful = TrustedSuccessfulExecObservation(producer, 1, 140, 42, 1234, 1234, 1234, event.device_major,
            event.device_minor, event.inode, event.file_size, event.ctime_ns, stat.S_IFREG | 0o555, b"/usr/bin/controller", False)
        end = replace(pair[-1], kernel_events_observed=1, ring_events_submitted=1, userspace_events_received=1, observations_written=1)
        path.write_bytes(encode_trusted_successful_exec_stream((replace(pair[0], target_cgroup_id=42), successful, end)))
        return handle


def fixture(tmp_path, monkeypatch, *, mark_scope=None):
    captured, frozen, old_profile, options = process.fixture(tmp_path, monkeypatch)
    installed = Path(old_profile["collector"]).parent
    profile = {"schema_version": "ambit.controller-executable-capture-profile/v0.1", "watched_mounts": ["/"],
               "trust_domain": "white-lion-production", "ring_capacity_bytes": 1048576, "poll_milliseconds": 25,
               "readiness_timeout_seconds": 30, "stop_timeout_seconds": 30,
               "cgroup_probe": old_profile["cgroup_probe"], "cgroup_probe_sha256": old_profile["cgroup_probe_sha256"]}
    if mark_scope is not None:
        profile.update(schema_version='ambit.controller-executable-capture-profile/v0.2', mark_scope=mark_scope)
    for role in ("handoff_collector", "successful_exec_collector", "successful_exec_bpf"):
        path = installed / role
        path.write_bytes(role.encode())
        path.chmod(0o444 if role.endswith("bpf") else 0o555)
        profile[role], profile[role + "_sha256"] = str(path), hashlib.sha256(path.read_bytes()).hexdigest()
    profile_path = tmp_path / "executable-profile.json"
    captured._write(profile_path, _canonical(profile))
    launch = json.loads(options["launch_plan_path"].read_bytes())
    launch.update(schema_version="ambit.controller-launch-plan/v0.4", filesystem_capture_profile="/var/lib/unused.json",
                  filesystem_capture_profile_sha256="b" * 64, executable_capture_profile=str(profile_path),
                  executable_capture_profile_sha256=hashlib.sha256(_canonical(profile)).hexdigest())
    path = options["launch_plan_path"]
    path.chmod(0o600)
    path.write_bytes(_canonical(launch))
    path.chmod(0o400)
    options["launch_plan_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    executable_options = {**options, "profile_path": profile_path, "profile_sha256": launch["executable_capture_profile_sha256"],
                          "output_directory": tmp_path / "executable-capture"}
    return captured, frozen, options, executable_options


@pytest.mark.parametrize('mark_scope', [None, 'filesystem'])
def test_controller_executable_capture_replays_and_binds_actual_native_sources(tmp_path, monkeypatch, mark_scope):
    from src.ambit.controller_process_capture import activate_controller_process_capture
    captured, frozen, options, executable_options = fixture(tmp_path, monkeypatch, mark_scope=mark_scope)
    process_session = activate_controller_process_capture(**options, system=process.ControllerSystem())
    session = activate_controller_executable_capture(**executable_options, system=System())
    process.enroll_and_finish(captured, frozen, options)
    session.require_enrollment()
    process_session.stop(controller_finished_boottime_ns=180)
    report = session.stop(controller_finished_boottime_ns=180)
    assert report["resolved_executable_count"] == 1
    assert report["identity_binding_status"] == "complete-for-observed-execs"
    assert report["full_workflow_qualified"] is False
    context = decode_trusted_executable_handoff_stream(
        (executable_options['output_directory'] / 'native/handoff.jsonl').read_bytes())[0]
    assert context.mark_scope == (mark_scope or 'mount')
    assert verify_controller_executable_capture(store=captured, directory=executable_options["output_directory"],
        expected_manifest_sha256=report["manifest_sha256"]) == report
    from src.ambit.controller_process_capture import _manifest
    root = executable_options["output_directory"]
    path = root / "capture-interval.json"
    value = json.loads(path.read_bytes())
    value["controller_finished_boottime_ns"] = 161
    path.chmod(0o600)
    path.write_bytes(_canonical(value))
    path.chmod(0o400)
    marker = root / "SHA256SUMS"
    marker.chmod(0o600)
    marker.write_bytes(_manifest(root, captured.trusted_uid))
    marker.chmod(0o400)
    with pytest.raises(ValueError, match="process completion"):
        verify_controller_executable_capture(store=captured, directory=root, expected_manifest_sha256=hashlib.sha256(marker.read_bytes()).hexdigest())


def test_executable_source_pin_is_checked_before_start(tmp_path, monkeypatch):
    _captured, _frozen, _options, executable_options = fixture(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="digest"):
        activate_controller_executable_capture(**{**executable_options, "profile_sha256": "0" * 64}, system=System())


def test_executable_collector_exit_before_enrollment_prevents_release(tmp_path, monkeypatch):
    captured, frozen, options, executable_options = fixture(tmp_path, monkeypatch)
    system = System()
    session = activate_controller_executable_capture(**executable_options, system=system)
    process.enroll_and_finish(captured, frozen, options)
    system.alive = False
    with pytest.raises(ValueError, match="exited"):
        session.require_enrollment()
    session.abort("fixture cleanup")
    assert not (executable_options["output_directory"] / "SHA256SUMS").exists()


def test_process_loss_keeps_clean_executable_sources_unresolved(tmp_path, monkeypatch):
    from src.ambit.controller_process_capture import activate_controller_process_capture
    captured, frozen, options, executable_options = fixture(tmp_path, monkeypatch)
    process_session = activate_controller_process_capture(**options, system=process.ControllerSystem(loss=1, exit_code=4))
    session = activate_controller_executable_capture(**executable_options, system=System())
    process.enroll_and_finish(captured, frozen, options)
    process_session.stop(controller_finished_boottime_ns=180)
    report = session.stop(controller_finished_boottime_ns=180)
    assert report["executable_channel_clean"] is True
    assert report["identity_binding_status"] == "unresolved-incomplete-process-evidence"
    assert report["resolved_executable_count"] == 0
    assert report["unresolved_executable_count"] == 1


def test_foreign_executable_context_cannot_pass_enrollment(tmp_path, monkeypatch):
    captured, frozen, options, executable_options = fixture(tmp_path, monkeypatch)
    system = System()
    system.host_identity = lambda: ("another-host", subject().boot_id)
    session = activate_controller_executable_capture(**executable_options, system=system)
    process.enroll_and_finish(captured, frozen, options)
    with pytest.raises(ValueError, match="context disagrees"):
        session.require_enrollment()
    session.abort("fixture cleanup")


def test_linux_pair_liveness_requires_both_owned_running_children(tmp_path):
    from types import SimpleNamespace
    from src.ambit.trusted_executable_authority_runtime_linux import TrustedExecutableAuthorityLinuxHandle, TrustedExecutableAuthorityLinuxSystem, TrustedExecutableAuthorityLinuxSystemConfiguration
    system = TrustedExecutableAuthorityLinuxSystem(TrustedExecutableAuthorityLinuxSystemConfiguration(tmp_path / "probe"))
    handle = TrustedExecutableAuthorityLinuxHandle(SimpleNamespace(poll=lambda: None), SimpleNamespace(poll=lambda: None), None, None)
    assert system.collectors_are_alive(handle) is True
    handle.successful_exec = SimpleNamespace(poll=lambda: 5)
    assert system.collectors_are_alive(handle) is False
    assert system.collectors_are_alive(SimpleNamespace(pid=1234)) is False


@pytest.mark.parametrize('mutation', ['missing', 'unknown', 'old-version'])
def test_profile_cannot_hide_or_infer_filesystem_watch_scope(tmp_path, monkeypatch, mutation):
    from src.ambit.controller_executable_capture import decode_controller_executable_profile
    _captured, _frozen, _options, executable_options = fixture(tmp_path, monkeypatch, mark_scope='filesystem')
    value = json.loads(executable_options['profile_path'].read_bytes())
    if mutation == 'missing': del value['mark_scope']
    elif mutation == 'unknown': value['mark_scope'] = 'automatic'
    else: value['schema_version'] = 'ambit.controller-executable-capture-profile/v0.1'
    with pytest.raises(ValueError, match='profile|scope'):
        decode_controller_executable_profile(_canonical(value))
