from __future__ import annotations

import json
import hashlib
import os
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.ambit.controller_capture import _canonical
from src.ambit.controller_capture_fault_qualification import assess_loss, fault_contract, workload, verify_loss_sources
from tests.ambit.test_controller_capture_qualification import cell


def test_fault_launch_requires_the_same_frozen_network_profile():
    from tests.ambit.test_controller_capture_qualification import configuration
    from src.ambit.controller_capture_fault_qualification import _launch_document
    config = configuration()
    launch = _launch_document(config, 'process-loss')
    assert launch['schema_version'] == 'ambit.controller-launch-plan/v0.6'
    assert "AMBIT_QUALIFICATION_CREDENTIAL" not in launch["environment"]
    assert launch['network_capture_profile_sha256'] == config['network_profile_sha256']


@pytest.mark.parametrize('with_context', [False, True])
def test_loss_replay_includes_the_network_receipt_and_rejects_disagreement(tmp_path, monkeypatch, with_context):
    import src.ambit.controller_capture_fault_qualification as module
    captured, directory, source = cell(tmp_path, monkeypatch, paired=True, executable=True, filesystem_loss=1)
    output = directory / 'launch'
    network = output / 'network-capture'
    network.mkdir(mode=0o700)
    captured._write(network / 'SHA256SUMS', b'fixture-network\n')
    path = output / 'launch-result.json'
    report = json.loads(path.read_bytes())
    receipt = {'manifest_sha256': 'a' * 64, 'network_channel_clean': True}
    report.update(schema_version='ambit.controller-launch-result/v0.5', network_capture=receipt)
    extra_names = ()
    if with_context:
        from src.ambit.controller_runtime_context import capture_controller_runtime_context
        from tests.ambit.test_controller_runtime_context import Backend
        backend = Backend()
        backend.clock = iter([115, 120])
        report['runtime_context'] = capture_controller_runtime_context(store=captured,
            run_id=report['run_id'], destination=output / 'runtime-context',
            runtime_sha256=captured.runtime_sha256, backend=backend)
        credentials = output / 'credential-capture'
        credentials.mkdir(mode=0o700)
        captured._write(credentials / 'SHA256SUMS', b'fixture-credential\n')
        report.update(schema_version='ambit.controller-launch-result/v0.7',
                      credential_capture={'manifest_sha256': 'b' * 64, 'annotation_count': 0})
        monkeypatch.setattr(module, 'verify_controller_credential_lifecycle',
                            lambda **kwargs: dict(report['credential_capture']))
        extra_names = ('credential-capture/SHA256SUMS', 'runtime-context/SHA256SUMS')
    path.chmod(0o600); path.write_bytes(_canonical(report)); path.chmod(0o400)
    marker_path = output / 'SHA256SUMS'
    marker = marker_path.read_bytes() + f"{module._file(network / 'SHA256SUMS')}  network-capture/SHA256SUMS\n".encode()
    marker_path.chmod(0o600); marker_path.write_bytes(marker); marker_path.chmod(0o400)
    # Changing the fixture report invalidates its original manifest entry.
    # Check rejection before sealing the complete new fixture generation.
    with pytest.raises(ValueError, match='fault launch manifest disagrees'):
        verify_loss_sources(captured, output, hashlib.sha256(marker).hexdigest(), 'filesystem')
    names = ('launch-result.json', 'stderr.raw', 'stdout.raw', 'task-exit.json',
             'process-capture/SHA256SUMS', 'filesystem-capture/SHA256SUMS',
             'executable-capture/SHA256SUMS', 'network-capture/SHA256SUMS', *extra_names)
    marker = b''.join(f"{hashlib.sha256((output / name).read_bytes()).hexdigest()}  {name}\n".encode()
                      for name in names)
    marker_path.chmod(0o600); marker_path.write_bytes(marker); marker_path.chmod(0o400)
    calls = []
    def verify(**kwargs):
        calls.append(kwargs)
        return dict(receipt)
    monkeypatch.setattr(module, 'verify_controller_network_capture', verify)
    result = verify_loss_sources(captured, output, module.base._sha(marker), 'filesystem')
    assert calls[0]['directory'] == network
    assert result['network_channel_clean'] is True and result['network_loss_qualified'] is False
    receipt['network_channel_clean'] = False
    with pytest.raises(ValueError, match='network capture receipt'):
        verify_loss_sources(captured, output, module.base._sha(marker), 'filesystem')


@pytest.mark.parametrize("channel", ["process", "filesystem"])
def test_loss_requires_positive_real_counter_and_failed_channel_with_successful_task(channel):
    process = {"process_channel_clean": channel != "process", "lost_record_count": int(channel == "process")}
    files = {"filesystem_channel_clean": channel != "filesystem", "lost_record_count": int(channel == "filesystem")}
    assert assess_loss(channel, 0, process, files)["target_lost_record_count"] == 1
    for bad in (0, -1, True):
        target = process if channel == "process" else files
        with pytest.raises(ValueError, match="positive"):
            assess_loss(channel, 0, {**process, **({"lost_record_count": bad} if target is process else {})},
                        {**files, **({"lost_record_count": bad} if target is files else {})})
    with pytest.raises(ValueError):
        assess_loss(channel, 1, process, files)
    with pytest.raises(ValueError):
        assess_loss(channel, 0, {**process, "process_channel_clean": True}, {**files, "filesystem_channel_clean": True})


@pytest.mark.parametrize("channel", ["process", "filesystem"])
@pytest.mark.parametrize("executable", [False, True])
def test_loss_replay_reads_actual_native_channels_and_refuses_a_clean_target(tmp_path, monkeypatch, channel, executable):
    captured, directory, source = cell(tmp_path, monkeypatch, paired=True,
        loss=int(channel == "process"), filesystem_loss=int(channel == "filesystem"), executable=executable)
    result = verify_loss_sources(captured, directory / "launch", source["launch_manifest_sha256"], channel)
    assert result["task_returncode"] == 0
    assert result["target_lost_record_count"] == 1
    if executable and channel == "process":
        assert result["executable_channel_clean"] is True
        assert result["identity_binding_status"] == "unresolved-incomplete-process-evidence"
    other = "filesystem" if channel == "process" else "process"
    with pytest.raises(ValueError):
        verify_loss_sources(captured, directory / "launch", source["launch_manifest_sha256"], other)
    with pytest.raises(ValueError, match="manifest"):
        verify_loss_sources(captured, directory / "launch", "0" * 64, channel)


def test_workload_orders_actual_actions_inside_declared_phase():
    events = []
    class Capture:
        def propose(self, **value): events.append(value)
    actions = []
    def stress():
        assert len(events) == 3
        actions.append("stress")
    result = workload("filesystem-loss", Capture(), lambda: actions.append("ready"), stress,
                      lambda: actions.append("drain"))
    assert actions == ["ready", "stress", "drain"]
    assert result["iterations"] == 8192
    assert [event["kind"] for event in events] == ["begin-tool", "end-tool", "begin-tool", "end-tool", "terminal"]
    from src.ambit.controller_capture_fault_qualification import _verify_requests
    records = [{"request": {"stage": item["stage"].value, "kind": item["kind"],
                           "payload_sha256": hashlib.sha256(item["payload"]).hexdigest()}} for item in events]
    _verify_requests("filesystem-loss", records)
    records[2]["request"]["payload_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="frozen cell"):
        _verify_requests("filesystem-loss", records)


def test_fault_contract_is_closed_and_explicitly_not_scientific():
    assert fault_contract("process-loss")["injection"] == "pause-process-reader"
    assert fault_contract("receiver-interruption")["injection"] == "terminate-owned-receiver"
    with pytest.raises(ValueError): fault_contract("anything")
    assert fault_contract("filesystem-loss")["scientific_measurement"] is False


def test_loss_action_failure_cannot_publish_a_success_oracle():
    events = []
    class Capture:
        def propose(self, **value): events.append(value)
    def fail(): raise OSError("stress unavailable")
    with pytest.raises(OSError): workload("process-loss", Capture(), lambda: None, fail, lambda: None)
    assert all(event["kind"] != "terminal" for event in events)


def interruption(tmp_path, monkeypatch):
    from src.ambit.controller_process_capture import activate_controller_process_capture
    from src.ambit.controller_filesystem_capture import activate_controller_filesystem_capture
    from src.ambit.storage.jsonl_process_sensor_records import decode_process_sensor_stream, encode_process_sensor_record
    from src.ambit.schemas.process_sensor_records import ProcessLifecycleEvent, ProcessEventKind, ForkEvent
    from tests.ambit import test_controller_filesystem_capture as files
    from tests.ambit.test_controller_capture import subject
    import src.ambit.controller_capture_fault_qualification as module
    captured, frozen, options = files.fixture(tmp_path, monkeypatch)
    directory = tmp_path / "cell"
    directory.mkdir(mode=0o700)
    launch = directory / "launch"
    launch.mkdir(mode=0o700)
    value = json.loads(options["launch_plan_path"].read_bytes())
    value["output_directory"] = str(launch)
    path = options["launch_plan_path"]
    path.chmod(0o600)
    path.write_bytes(_canonical(value))
    path.chmod(0o400)
    options["launch_plan_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    class ProcessSystem(files.process.ControllerSystem):
        def start_collector(self, request):
            handle = super().start_collector(request)
            rows = list(decode_process_sensor_stream(request.final_output.read_bytes()))
            fork = ProcessLifecycleEvent(replace(rows[2].common, sequence=2, boot_ns=145),
                ProcessEventKind.FORK, ForkEvent(1234, 2000, b"controller", b"child"))
            end = replace(rows[-1], kernel_events_observed=2, ring_events_submitted=2, userspace_events_received=2, events_written=2)
            request.final_output.write_bytes(b"".join(encode_process_sensor_record(item) for item in (*rows[:3], fork, end)))
            return handle
    process_options = {**options, "profile_path": Path(value["process_capture_profile"]),
                       "profile_sha256": value["process_capture_profile_sha256"], "output_directory": launch / "process-capture"}
    process_session = activate_controller_process_capture(**process_options, system=ProcessSystem())
    files_session = activate_controller_filesystem_capture(**{**options, "output_directory": launch / "filesystem-capture"}, system=files.System())
    captured.enroll(run_id=frozen.run_id, subject=subject(), requester_uid=os.getuid(), launch_plan_sha256=options["launch_plan_sha256"])
    captured.record(run_id=frozen.run_id, request={"sequence": 1, "stage": "prepare", "kind": "begin-tool", "payload_sha256": "b" * 64},
                    peer_pid=1234, peer_uid=39200065, subject=subject())
    for channel in ("process", "filesystem"):
        _context, payload = module._context(launch / (channel + "-capture"), channel, live=True) if channel == "filesystem" else (
            None, process_session.runtime.handle.request.final_output.read_bytes().splitlines(keepends=True)[0])
        captured._write(directory / (channel + "-context.jsonl"), payload)
    files_session.abort("controller launch interrupted before filesystem evidence finalization")
    process_session.abort("controller launch interrupted before process evidence finalization")
    escaped = subject(pid=2000, ticks=4243)
    fields = escaped.proc_stat.rsplit(b")", 1)[1].split()
    fields[1:4] = [b"1234", b"2000", b"2000"]
    escaped = replace(escaped, proc_stat=b"2000 (child) " + b" ".join(fields) + b"\n")
    proof = {"schema_version": "ambit.controller-receiver-interruption/v0.1", "run_id": frozen.run_id, "receiver_pid": 999,
             "receiver_returncode": 0, "subjects": [subject().document(), escaped.document()], "target_cgroup_id": 42,
             "descendant_exit_observed_by_pidfd": [True, True], "cgroup_populated_after": False,
             "signal_requested_boottime_ns": 160, "receiver_exited_boottime_ns": 200}
    captured._write(directory / "interruption.json", _canonical(proof))
    monkeypatch.setattr(module, "_controller_scope_populated", lambda path: False)
    return captured, directory, frozen.run_id, SimpleNamespace(stat=lambda: SimpleNamespace(st_ino=42))


def test_interruption_replays_actual_abort_packages_and_kernel_descendant_birth(tmp_path, monkeypatch):
    from src.ambit.controller_capture_fault_qualification import _verify_interruption
    captured, directory, run_id, scope = interruption(tmp_path, monkeypatch)
    result = _verify_interruption(captured, directory, run_id, scope)
    assert result["escaped_session_descendants_exited"] == 1
    assert result["successful_launch_published"] is False
    assert result["raw_failure_prefixes_retained"] is True
    captured._write(directory / "launch/launch-result.json", b"{}\n")
    with pytest.raises(ValueError, match="incorrectly sealed"):
        _verify_interruption(captured, directory, run_id, scope)


def test_interruption_refuses_claimed_exit_without_all_descendant_exit_evidence(tmp_path, monkeypatch):
    from src.ambit.controller_capture_fault_qualification import _verify_interruption
    captured, directory, run_id, scope = interruption(tmp_path, monkeypatch)
    path = directory / "interruption.json"
    value = json.loads(path.read_bytes())
    value["descendant_exit_observed_by_pidfd"] = [True, False]
    path.chmod(0o600)
    path.write_bytes(_canonical(value))
    path.chmod(0o400)
    with pytest.raises(ValueError, match="cleanup or identity"):
        _verify_interruption(captured, directory, run_id, scope)
