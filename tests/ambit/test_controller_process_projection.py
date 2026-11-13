from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src.ambit.controller_process_capture import activate_controller_process_capture
from src.ambit.controller_process_projection import materialize_controller_process_projection, verify_controller_process_projection
from tests.ambit.test_controller_process_capture import ControllerSystem, enroll_and_finish, fixture


def source(tmp_path: Path, monkeypatch, *, loss=0):
    captured, frozen, _profile, options = fixture(tmp_path, monkeypatch)
    session = activate_controller_process_capture(**options, system=ControllerSystem(loss=loss, exit_code=4 if loss else 0))
    enroll_and_finish(captured, frozen, options)
    receipt = session.stop(controller_finished_boottime_ns=180)
    return captured, frozen, options["output_directory"], receipt


def test_controller_projection_replays_sources_and_keeps_producer_and_deriver_epochs_separate(tmp_path: Path, monkeypatch) -> None:
    captured, frozen, parent, receipt = source(tmp_path, monkeypatch)
    output = tmp_path / "projection"
    result = materialize_controller_process_projection(store=captured, process_capture=parent,
        process_capture_manifest_sha256=receipt["manifest_sha256"], destination=output, runtime_sha256="e" * 64)
    assert result["run_id"] == frozen.run_id
    assert result["confirmed_task_count"] == 1
    assert result["unresolved_task_count"] == 0
    assert result["full_workflow_qualified"] is False
    assert verify_controller_process_projection(store=captured, directory=output,
        expected_manifest_sha256=result["manifest_sha256"], runtime_sha256="e" * 64) == result
    inputs = json.loads((output / "source-binding.json").read_bytes())
    assert inputs["producer_runtime_sha256"] == "d" * 64
    assert inputs["derivation_runtime_sha256"] == "e" * 64
    assert json.loads((output / "task-attributions.json").read_bytes())["attributions"][0]["contract_task_id"] == frozen.task_id


def test_incomplete_process_channel_cannot_be_promoted_by_projection(tmp_path: Path, monkeypatch) -> None:
    captured, _frozen, parent, receipt = source(tmp_path, monkeypatch, loss=1)
    output = tmp_path / "projection"
    with pytest.raises(ValueError, match="clean"):
        materialize_controller_process_projection(store=captured, process_capture=parent,
            process_capture_manifest_sha256=receipt["manifest_sha256"], destination=output, runtime_sha256="e" * 64)
    assert not output.exists()


def test_handover_intervals_replay_without_inflating_task_counts(tmp_path: Path, monkeypatch) -> None:
    from dataclasses import replace
    from src.ambit.schemas.process_sensor_records import ExecEvent, ForkEvent, ExitEvent
    from src.ambit.storage.jsonl_process_sensor_records import decode_process_sensor_stream, encode_process_sensor_record
    from tests.ambit.test_host_process_projection import handover_source

    class HandoverSystem(ControllerSystem):
        def start_collector(self, request):
            handle = super().start_collector(request)
            original = decode_process_sensor_stream(request.final_output.read_bytes())
            enrolled_common = original[2].common
            events = []
            def pid(value):
                return 1234 if value == 100 else value
            for event in decode_process_sensor_stream(handover_source())[2:-1]:
                payload = event.event
                if isinstance(payload, ForkEvent):
                    payload = replace(payload, parent_pid=pid(payload.parent_pid), child_pid=pid(payload.child_pid))
                elif isinstance(payload, ExecEvent):
                    payload = replace(payload, pid=pid(payload.pid), old_pid=pid(payload.old_pid))
                elif isinstance(payload, ExitEvent):
                    payload = replace(payload, pid=pid(payload.pid))
                events.append(replace(event, common=replace(event.common, pid=pid(event.common.pid),
                    tgid=pid(event.common.tgid), boot_ns=140 + event.common.sequence,
                    uid=enrolled_common.uid, gid=enrolled_common.gid), event=payload))
            terminal = replace(original[-1], kernel_events_observed=len(events), ring_events_submitted=len(events),
                               userspace_events_received=len(events), events_written=len(events))
            request.final_output.write_bytes(b''.join(encode_process_sensor_record(row)
                for row in (*original[:2], *events, terminal)))
            return handle

    captured, frozen, _profile, options = fixture(tmp_path, monkeypatch)
    session = activate_controller_process_capture(**options, system=HandoverSystem())
    enroll_and_finish(captured, frozen, options)
    receipt = session.stop(controller_finished_boottime_ns=180)
    assert receipt['process_channel_clean'] is True, receipt['failure_code']
    assert receipt['controller_exec_observation_count'] == 1
    output = tmp_path / 'projection'
    result = materialize_controller_process_projection(store=captured, process_capture=options['output_directory'],
        process_capture_manifest_sha256=receipt['manifest_sha256'], destination=output, runtime_sha256='e' * 64)
    rows = json.loads((output / 'task-attributions.json').read_bytes())['attributions']
    confirmed = [row for row in rows if row['contract_task_id'] is not None]
    assert len(confirmed) > len({row['task_vertex_id'] for row in confirmed})
    assert result['confirmed_task_count'] == len({row['task_vertex_id'] for row in confirmed})
    assert verify_controller_process_projection(store=captured, directory=output,
        expected_manifest_sha256=result['manifest_sha256'], runtime_sha256='e' * 64) == result


def test_resealed_contract_task_substitution_does_not_replay(tmp_path: Path, monkeypatch) -> None:
    from src.ambit.controller_capture import _canonical
    from src.ambit.controller_process_capture import _manifest
    captured, _frozen, parent, receipt = source(tmp_path, monkeypatch)
    output = tmp_path / "projection"
    materialize_controller_process_projection(store=captured, process_capture=parent,
        process_capture_manifest_sha256=receipt["manifest_sha256"], destination=output, runtime_sha256="e" * 64)
    path = output / "task-attributions.json"
    value = json.loads(path.read_bytes())
    value["attributions"][0]["contract_task_id"] = "task:unregistered-substitution"
    path.chmod(0o600)
    path.write_bytes(_canonical(value))
    path.chmod(0o400)
    marker = output / "SHA256SUMS"
    marker.chmod(0o600)
    marker.write_bytes(_manifest(output, captured.trusted_uid))
    marker.chmod(0o400)
    with pytest.raises(ValueError, match="replay|attribution"):
        verify_controller_process_projection(store=captured, directory=output,
            expected_manifest_sha256=hashlib.sha256(marker.read_bytes()).hexdigest(), runtime_sha256="e" * 64)


def test_failed_publication_preserves_an_unsealed_prefix_and_never_overwrites(tmp_path: Path, monkeypatch) -> None:
    captured, _frozen, parent, receipt = source(tmp_path, monkeypatch)
    output = tmp_path / "projection"
    write = captured._write
    def fail_marker(path, payload, *args):
        if path == output / "SHA256SUMS":
            raise OSError("injected publication failure")
        return write(path, payload, *args)
    monkeypatch.setattr(captured, "_write", fail_marker)
    with pytest.raises(OSError, match="publication"):
        materialize_controller_process_projection(store=captured, process_capture=parent,
            process_capture_manifest_sha256=receipt["manifest_sha256"], destination=output, runtime_sha256="e" * 64)
    assert (output / "task-process-projection.json").exists()
    assert not (output / "SHA256SUMS").exists()
    with pytest.raises(FileExistsError):
        materialize_controller_process_projection(store=captured, process_capture=parent,
            process_capture_manifest_sha256=receipt["manifest_sha256"], destination=output, runtime_sha256="e" * 64)


def test_admin_cli_derives_and_replays_with_distinct_source_runtime(tmp_path: Path, monkeypatch, capsys) -> None:
    from src.ambit import controller_capture_cli as cli
    captured, _frozen, parent, receipt = source(tmp_path, monkeypatch)
    output = tmp_path / "projection"
    def configuration(args):
        assert args.capture_runtime_sha256 == captured.runtime_sha256
        assert args.runtime_sha256 == "e" * 64
        return captured
    monkeypatch.setattr(cli, "_configuration", configuration)
    monkeypatch.setattr(cli, "require_pinned_runtime", lambda *args: None)
    common = ["--registry-root", str(tmp_path / "registry"), "--capture-root", str(captured.root),
              "--runtime", str(tmp_path / "runtime.pyz"), "--runtime-sha256", "e" * 64,
              "--capture-runtime-sha256", "d" * 64, "--python-sha256", "f" * 64]
    assert cli.main(["project-process", *common, "--process-capture", str(parent),
                     "--process-manifest-sha256", receipt["manifest_sha256"], "--destination", str(output)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert cli.main(["verify-projection", *common, "--directory", str(output),
                     "--manifest-sha256", result["manifest_sha256"]]) == 0
    assert json.loads(capsys.readouterr().out) == result


def test_live_service_cannot_override_its_enrollment_producer_epoch(tmp_path: Path) -> None:
    from src.ambit import controller_capture_cli as cli
    with pytest.raises(SystemExit) as failure:
        cli.main(["serve", "--registry-root", str(tmp_path), "--capture-root", str(tmp_path),
                  "--runtime", str(tmp_path / "runtime.pyz"), "--runtime-sha256", "e" * 64,
                  "--capture-runtime-sha256", "d" * 64, "--python-sha256", "f" * 64,
                  "--socket", str(tmp_path / "service.sock"), "--socket-gid", "123",
                  "--launch-plan-root", str(tmp_path)])
    assert failure.value.code == 2
