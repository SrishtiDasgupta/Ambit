from __future__ import annotations

import hashlib
import json
from dataclasses import replace

import pytest

from src.ambit.controller_capture import _canonical
from src.ambit.controller_filesystem_capture import activate_controller_filesystem_capture, verify_controller_filesystem_capture
from src.ambit.filesystem_channel_runtime import FilesystemChannelRuntimeError
from tests.ambit import test_controller_process_capture as process
from tests.ambit.test_controller_capture import subject
from tests.ambit.test_filesystem_channel_runtime import FakeSystem


class System(FakeSystem):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.clocks = iter((1, 50, 200, 210))
        self.alive = True

    def boot_time_ns(self):
        return next(self.clocks)

    def platform_identity(self):
        return replace(super().platform_identity(), node_name=subject().source_host, boot_id=subject().boot_id)

    def collector_is_alive(self, handle):
        return self.alive


def fixture(root, monkeypatch):
    captured, frozen, process_profile, options = process.fixture(root, monkeypatch)
    profile = {**process_profile, "schema_version": "ambit.controller-filesystem-capture-profile/v0.1", "drain_interval_microseconds": 1000}
    profile_path = root / "filesystem-profile.json"
    profile_path.write_bytes(_canonical(profile))
    profile_path.chmod(0o400)
    launch = json.loads(options["launch_plan_path"].read_bytes())
    launch.update(schema_version="ambit.controller-launch-plan/v0.3", filesystem_capture_profile=str(profile_path),
                  filesystem_capture_profile_sha256=hashlib.sha256(_canonical(profile)).hexdigest())
    path = options["launch_plan_path"]
    path.chmod(0o600)
    path.write_bytes(_canonical(launch))
    path.chmod(0o400)
    common = {**options, "profile_path": profile_path, "profile_sha256": launch["filesystem_capture_profile_sha256"],
              "launch_plan_sha256": hashlib.sha256(_canonical(launch)).hexdigest(), "output_directory": root / "filesystem-capture"}
    return captured, frozen, common


def finish(captured, frozen, options):
    process.enroll_and_finish(captured, frozen, options)


@pytest.mark.parametrize("loss", [0, 1])
def test_replays_native_filesystem_source_and_keeps_loss_explicit(tmp_path, monkeypatch, loss):
    captured, frozen, options = fixture(tmp_path, monkeypatch)
    system = System(loss=loss, exit_code=1 if loss else 0)
    session = activate_controller_filesystem_capture(**options, system=system)
    assert system.actions == ["start", "ready"]
    finish(captured, frozen, options)
    session.require_enrollment()
    report = session.stop(controller_finished_boottime_ns=180)
    replay = verify_controller_filesystem_capture(store=captured, directory=options["output_directory"], expected_manifest_sha256=report["manifest_sha256"])
    assert replay == report
    assert report["filesystem_channel_clean"] is (not loss)
    assert report["lost_record_count"] == loss
    assert report["stop_requested_boottime_ns"] == 200
    assert report["full_workflow_qualified"] is False
    # The legacy producer's terminal timestamp ends at its last event (12),
    # which is deliberately earlier than trusted controller completion (180).
    assert report["last_operation_boottime_ns"] == 12
    assert system.actions == ["start", "ready", "request-stop", "wait-stop"]


def test_readiness_failure_retains_prefix_and_never_seals(tmp_path, monkeypatch):
    _captured, _frozen, options = fixture(tmp_path, monkeypatch)
    system = System(readiness_failure=True)
    with pytest.raises(FilesystemChannelRuntimeError, match="activation"):
        activate_controller_filesystem_capture(**options, system=system)
    assert not (options["output_directory"] / "SHA256SUMS").exists()


def test_collector_exit_before_workload_end_prevents_clean_publication(tmp_path, monkeypatch):
    captured, frozen, options = fixture(tmp_path, monkeypatch)
    system = System()
    session = activate_controller_filesystem_capture(**options, system=system)
    finish(captured, frozen, options)
    system.alive = False
    with pytest.raises(ValueError, match="exited"):
        session.stop(controller_finished_boottime_ns=180)
    assert not (options["output_directory"] / "SHA256SUMS").exists()
    session.abort("fixture cleanup")


def test_replay_rejects_resealed_stop_interval_substitution(tmp_path, monkeypatch):
    captured, frozen, options = fixture(tmp_path, monkeypatch)
    session = activate_controller_filesystem_capture(**options, system=System())
    finish(captured, frozen, options)
    report = session.stop(controller_finished_boottime_ns=180)
    root = options["output_directory"]
    path = root / "collector-exit.json"
    value = json.loads(path.read_bytes())
    value["stop_requested_boottime_ns"] = 100
    path.chmod(0o600)
    path.write_bytes(_canonical(value))
    path.chmod(0o400)
    from src.ambit.controller_process_capture import _manifest
    marker = root / "SHA256SUMS"
    marker.chmod(0o600)
    marker.write_bytes(_manifest(root, captured.trusted_uid))
    marker.chmod(0o400)
    with pytest.raises(ValueError, match="interval"):
        verify_controller_filesystem_capture(store=captured, directory=root, expected_manifest_sha256=hashlib.sha256(marker.read_bytes()).hexdigest())


def test_source_profile_substitution_is_rejected_before_activation(tmp_path, monkeypatch):
    _captured, _frozen, options = fixture(tmp_path, monkeypatch)
    system = System()
    with pytest.raises(ValueError, match="digest"):
        activate_controller_filesystem_capture(**{**options, "profile_sha256": "0" * 64}, system=system)
    assert system.actions == []


def test_foreign_host_context_is_rejected_before_release(tmp_path, monkeypatch):
    captured, frozen, options = fixture(tmp_path, monkeypatch)
    system = System()
    identity = system.platform_identity
    system.platform_identity = lambda: replace(identity(), node_name="unrelated-host")
    session = activate_controller_filesystem_capture(**options, system=system)
    finish(captured, frozen, options)
    with pytest.raises(ValueError, match="context"):
        session.require_enrollment()
    session.abort("fixture cleanup")


def test_raw_operation_after_trusted_stop_boundary_cannot_be_sealed(tmp_path, monkeypatch):
    from src.ambit.filesystem_sensor_abi import encode_filesystem_open_record
    from tests.ambit.test_filesystem_sensor_abi import raw_record
    captured, frozen, options = fixture(tmp_path, monkeypatch)
    class LateEvent(System):
        def start_collector(self, request):
            handle = super().start_collector(request)
            request.raw_output.write_bytes(encode_filesystem_open_record(replace(raw_record(), entry_boot_ns=300,
                object_boot_ns=301, exit_boot_ns=302)))
            return handle
    session = activate_controller_filesystem_capture(**options, system=LateEvent())
    finish(captured, frozen, options)
    with pytest.raises(ValueError, match="interval"):
        session.stop(controller_finished_boottime_ns=180)
    assert not (options["output_directory"] / "SHA256SUMS").exists()


def test_linux_liveness_uses_only_an_owned_running_handle(tmp_path):
    from types import SimpleNamespace
    from src.ambit.filesystem_channel_runtime_linux import FilesystemChannelLinuxCollectorHandle, FilesystemChannelLinuxSystem, FilesystemChannelLinuxSystemConfiguration
    system = FilesystemChannelLinuxSystem(FilesystemChannelLinuxSystemConfiguration(tmp_path / "probe"))
    handle = FilesystemChannelLinuxCollectorHandle(SimpleNamespace(poll=lambda: None), None)
    assert system.collector_is_alive(handle) is True
    handle.stop_requested = True
    assert system.collector_is_alive(handle) is False
    handle.stop_requested = False
    handle.process = SimpleNamespace(poll=lambda: 0)
    assert system.collector_is_alive(handle) is False
    assert system.collector_is_alive(SimpleNamespace(pid=123)) is False
