from __future__ import annotations

import hashlib
import json
import os
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.controller_capture import ControllerCaptureStore, _canonical
from src.ambit.controller_capture_qualification import qualification_contract, verify_cell
from src.ambit.controller_capture_qualification_worker import expected_result, phase_requests
from src.ambit.controller_process_capture import activate_controller_process_capture
from src.ambit.production_native_run_registry import encode_production_native_run_plan
from src.ambit.schemas.process_sensor_records import ExecEvent, ExitEvent, ForkEvent, ProcessEventKind, ProcessLifecycleEvent
from src.ambit.storage.jsonl_process_sensor_records import decode_process_sensor_stream, encode_process_sensor_record
from tests.ambit import test_controller_process_capture as fixtures
from tests.ambit.test_controller_capture import subject
from tests.ambit.test_production_native_run_registry import plan, registry


class System(fixtures.ControllerSystem):
    def start_collector(self, request):
        handle = super().start_collector(request)
        records = list(decode_process_sensor_stream(request.final_output.read_bytes()))
        common = records[2].common
        events = [replace(records[2], common=replace(common, boot_ns=115))]
        for index in range(8):
            pid, stamp = 2000 + index, 141 + index * 3
            events.append(ProcessLifecycleEvent(replace(common, sequence=len(events) + 1, boot_ns=stamp),
                ProcessEventKind.FORK, ForkEvent(1234, pid, b"controller", b"child")))
            events.append(ProcessLifecycleEvent(replace(common, sequence=len(events) + 1, boot_ns=stamp + 1, pid=pid, tgid=pid),
                ProcessEventKind.EXEC, ExecEvent(pid, pid, b"/usr/bin/true", False)))
            if not (getattr(self, "missing_exit", False) and index == 0):
                events.append(ProcessLifecycleEvent(replace(common, sequence=len(events) + 1, boot_ns=stamp + 2, pid=pid, tgid=pid),
                    ProcessEventKind.EXIT, ExitEvent(pid, b"true", 120)))
        events.append(ProcessLifecycleEvent(replace(common, sequence=len(events) + 1, boot_ns=190),
            ProcessEventKind.EXIT, ExitEvent(1234, b"controller", 120)))
        terminal = replace(records[-1], boot_ns=240, kernel_events_observed=len(events) + self.loss, ring_events_submitted=len(events),
                           ring_reservation_failures=self.loss, userspace_events_received=len(events), events_written=len(events))
        request.final_output.write_bytes(b"".join(encode_process_sensor_record(item) for item in (records[0], records[1], *events, terminal)))
        return handle


def cell(tmp_path, monkeypatch, *, case="table-summary", loss=0, missing_exit=False):
    contract = _canonical(qualification_contract(case, 8))
    def store(root):
        registered = registry(root)
        frozen = replace(plan(run_id="controller-qualification-cell"),
            task_id="task:controller-capture-qualification:" + case, task_contract_sha256=hashlib.sha256(contract).hexdigest())
        registered.register(frozen)
        capture_root = root / "capture"
        capture_root.mkdir(mode=0o700)
        return ControllerCaptureStore(root=capture_root, registry=registered, trusted_uid=os.getuid(), runtime_sha256="d" * 64,
                                       wall_clock_utc=lambda: frozen.created_at_utc), frozen
    monkeypatch.setattr(fixtures, "store", store)
    captured, frozen, _profile, options = fixtures.fixture(tmp_path, monkeypatch)
    times = iter((110, 120, 130, 140, 170, 180))
    captured._clock = lambda: next(times)
    directory = tmp_path / "cell"
    directory.mkdir(mode=0o700)
    launch = directory / "launch"
    launch.mkdir(mode=0o700)
    launch_profile = json.loads(options["launch_plan_path"].read_bytes())
    launch_profile["output_directory"] = str(launch)
    options["launch_plan_path"].chmod(0o600)
    options["launch_plan_path"].write_bytes(_canonical(launch_profile))
    options["launch_plan_path"].chmod(0o400)
    options["launch_plan_sha256"] = hashlib.sha256(_canonical(launch_profile)).hexdigest()
    options["output_directory"] = launch / "process-capture"
    system = System(loss=loss, exit_code=4 if loss else 0)
    system.missing_exit = missing_exit
    session = activate_controller_process_capture(**options, system=system)
    captured.enroll(run_id=frozen.run_id, subject=subject(), requester_uid=os.getuid(), launch_plan_sha256=options["launch_plan_sha256"])
    for number, (stage, kind, payload) in enumerate(phase_requests(case, 8), 1):
        captured.record(run_id=frozen.run_id, request={"sequence": number, "stage": stage, "kind": kind,
            "payload_sha256": hashlib.sha256(payload).hexdigest()}, peer_pid=1234, peer_uid=39200065, subject=subject())
    receipt = session.stop(controller_finished_boottime_ns=200)
    report = {"schema_version": "ambit.controller-launch-result/v0.2", "run_id": frozen.run_id,
              "pid": 1234, "process_returncode": 7 if case == "declared-failure" else 0,
              "launch_plan_sha256": options["launch_plan_sha256"], "controller_capture": captured.verify(frozen.run_id),
              "process_capture": receipt, "capture_scope": "enrollment-proposals-and-controller-process-channel",
              "full_workflow_qualified": False}
    for name, payload in (("launch-result.json", _canonical(report)), ("stdout.raw", _canonical(expected_result(case, 8))), ("stderr.raw", b"")):
        captured._write(launch / name, payload)
    marker = b"".join(f"{hashlib.sha256((launch / name).read_bytes()).hexdigest()}  {name}\n".encode()
        for name in ("launch-result.json", "stderr.raw", "stdout.raw", "process-capture/SHA256SUMS"))
    captured._write(launch / "SHA256SUMS", marker)
    captured._write(directory / "contract.json", contract)
    captured._write(directory / "run-plan.json", encode_production_native_run_plan(frozen))
    source = {"case": case, "run_id": frozen.run_id, "child_count": 8, "launch_output": str(launch),
              "launch_manifest_sha256": hashlib.sha256(marker).hexdigest(),
              "launch_profile": str(options["launch_plan_path"]), "launch_profile_sha256": options["launch_plan_sha256"]}
    return captured, directory, source


@pytest.mark.parametrize("case", ["table-summary", "socket-diagnostic", "declared-failure"])
def test_cell_replays_real_capture_sources_and_keeps_failure_separate(tmp_path, monkeypatch, case):
    captured, directory, source = cell(tmp_path, monkeypatch, case=case)
    result = verify_cell(store=captured, directory=directory, source=source)
    assert result["process_channel_clean"] is True
    assert result["observed_child_count"] == 8
    assert result["event_count"] == 26
    assert result["process_returncode"] == (7 if case == "declared-failure" else 0)
    assert result["workflow_state"] == "proposals-only"
    assert result["full_workflow_qualified"] is False


def test_cell_does_not_accept_a_changed_oracle_or_wrong_source_pin(tmp_path, monkeypatch):
    captured, directory, source = cell(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="manifest"):
        verify_cell(store=captured, directory=directory, source={**source, "launch_manifest_sha256": "0" * 64})
    path = directory / "launch/stdout.raw"
    path.chmod(0o600)
    path.write_bytes(b'{"value":999}\n')
    path.chmod(0o400)
    with pytest.raises(ValueError, match="manifest|oracle"):
        verify_cell(store=captured, directory=directory, source=source)


def test_cell_uses_semantic_capture_replay_not_only_markers(tmp_path, monkeypatch):
    import src.ambit.controller_capture_qualification as module
    captured, directory, source = cell(tmp_path, monkeypatch)
    monkeypatch.setattr(module, "verify_controller_process_capture", lambda **kwargs: (_ for _ in ()).throw(ValueError("raw capture replay rejected")))
    with pytest.raises(ValueError, match="raw capture replay rejected"):
        verify_cell(store=captured, directory=directory, source=source)


@pytest.mark.parametrize("failure,reason", [({"loss": 1}, "not clean"), ({"missing_exit": True}, "child")])
def test_zero_worker_exit_cannot_override_loss_or_missing_lifecycle_evidence(tmp_path, monkeypatch, failure, reason):
    captured, directory, source = cell(tmp_path, monkeypatch, **failure)
    with pytest.raises(ValueError, match=reason):
        verify_cell(store=captured, directory=directory, source=source)


def test_cell_rejects_resealed_worker_oracle_substitution(tmp_path, monkeypatch):
    captured, directory, source = cell(tmp_path, monkeypatch)
    output = directory / "launch"
    path = output / "stdout.raw"
    path.chmod(0o600)
    path.write_bytes(b'{"value":999}\n')
    path.chmod(0o400)
    marker = b"".join(f"{hashlib.sha256((output / name).read_bytes()).hexdigest()}  {name}\n".encode()
        for name in ("launch-result.json", "stderr.raw", "stdout.raw", "process-capture/SHA256SUMS"))
    (output / "SHA256SUMS").chmod(0o600)
    (output / "SHA256SUMS").write_bytes(marker)
    (output / "SHA256SUMS").chmod(0o400)
    with pytest.raises(ValueError, match="oracle"):
        verify_cell(store=captured, directory=directory, source={**source, "launch_manifest_sha256": hashlib.sha256(marker).hexdigest()})


def test_qualification_clients_use_the_ordinary_user_interface(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import src.ambit.controller_capture_qualification as module
    calls = []
    def execute(argv, **options):
        calls.append((argv, options))
        return SimpleNamespace(returncode=0, stdout=b'{"disposition":"running"}\n', stderr=b"")
    monkeypatch.setattr(module.pwd, "getpwuid", lambda uid: SimpleNamespace(pw_name="fixture-user") if uid == 39200065 else None)
    monkeypatch.setattr(module.subprocess, "run", execute)
    value = module._client({"execution_uid": 39200065, "runtime": "/opt/fixture/runtime.pyz"},
        "src.ambit.controller_launch_cli", ["start", "fixture-run", "--socket", "/run/fixture.sock"])
    assert value == {"disposition": "running"}
    assert calls[0][0][:7] == ["/usr/sbin/runuser", "--user", "fixture-user", "--", "/usr/bin/python3.10", "-I", "-S"]
    assert "src.ambit.controller_launch_cli" in calls[0][0]
    assert calls[0][1]["timeout"] == 20
    assert calls[0][1]["cwd"] == "/"


def configuration():
    return {"schema_version": "ambit.controller-capture-qualification-configuration/v0.1",
            "qualification_id": "controller-capture-qualification-fixture", "runtime": "/opt/qualifier/runtime.pyz",
            "runtime_sha256": "e" * 64, "producer_runtime": "/opt/receiver/runtime.pyz", "producer_runtime_sha256": "d" * 64,
            "python_sha256": "a" * 64, "process_profile": "/var/lib/ambit/profile.json", "process_profile_sha256": "b" * 64,
            "deployment": "/var/lib/ambit/deployment.json", "deployment_sha256": "c" * 64,
            "execution_uid": 39200065, "execution_gid": 39200065, "cluster_name": "fixture",
            "child_executable_sha256": "f" * 64, "runuser_sha256": "1" * 64}


@pytest.mark.parametrize("change", [{"execution_uid": 0}, {"execution_gid": True}, {"runtime": "/opt/../tmp/runtime.pyz"},
                                    {"producer_runtime_sha256": "bad"}, {"qualification_id": "../existing"}, {"extra": "field"}])
def test_qualification_configuration_rejects_unsafe_or_ambiguous_inputs(change):
    from src.ambit.controller_capture_qualification import _validate_configuration
    with pytest.raises(ValueError):
        _validate_configuration({**configuration(), **change})


def test_worker_controls_are_readable_without_opening_private_capture_roots():
    from src.ambit.controller_capture_qualification import _launch_document, _validate_configuration
    config = _validate_configuration(configuration())
    launch = _launch_document(config, "table-summary")
    assert launch["cwd"].startswith("/var/lib/ambit-controller-qualification-work/")
    assert launch["output_directory"].startswith("/var/lib/ambit/qualification-evidence/")
    assert launch["argv"][5] == config["runtime"]
    assert launch["argv"][5] != config["producer_runtime"]
    assert launch["process_capture_profile_sha256"] == config["process_profile_sha256"]
