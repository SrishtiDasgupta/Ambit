from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.controller_process_capture import activate_controller_process_capture
from src.ambit.controller_process_projection import materialize_controller_process_projection
from src.ambit.controller_scheduler_reconciliation import (
    materialize_controller_scheduler_reconciliation, verify_controller_scheduler_reconciliation,
)
from src.ambit.controller_scheduler_operation_linux import (
    ControllerSchedulerCommandResult, execute_controller_scheduler_operation,
)
from src.ambit.schemas.controller_scheduler_operation import ControllerSchedulerOperationKind
from src.ambit.schemas.operation_records import DecisionSourceType
from src.ambit.schemas.slurm_reconciliation import SlurmReconciliationDisposition
from src.ambit.schemas.process_sensor_records import ExecEvent, ForkEvent, ProcessEventKind, ProcessLifecycleEvent
from src.ambit.storage.jsonl_process_sensor_records import decode_process_sensor_stream, encode_process_sensor_record
from tests.ambit.test_controller_capture import subject
from tests.ambit.test_controller_process_capture import ControllerSystem, enroll_and_finish, fixture
from tests.ambit.test_controller_scheduler_operation_linux import FakeSystem, executable
from tests.ambit.test_slurm_reconciliation_source_replay import source_fixture
from src.ambit.slurm_reconciliation_source_replay import materialize_slurm_source_binding


NORMALIZER = Path("src/ambit/controller_scheduler_operation_normalizer.py").resolve()


class ProcessSystem(ControllerSystem):
    def start_collector(self, request):
        handle = super().start_collector(request)
        records = list(decode_process_sensor_stream(request.final_output.read_bytes()))
        common = records[2].common
        fork = ProcessLifecycleEvent(replace(common, sequence=2, boot_ns=142), ProcessEventKind.FORK,
                                     ForkEvent(1234, 2345, b"controller", b"gateway"))
        execute = ProcessLifecycleEvent(replace(common, sequence=3, boot_ns=143, pid=2345, tgid=2345),
                                        ProcessEventKind.EXEC, ExecEvent(2345, 2345, b"/usr/bin/python3.10", False))
        records[-1:-1] = [fork, execute]
        records[-1] = replace(records[-1], kernel_events_observed=3, ring_events_submitted=3,
                              userspace_events_received=3, events_written=3)
        request.final_output.write_bytes(b"".join(encode_process_sensor_record(item) for item in records))
        return handle


class GatewaySystem(FakeSystem):
    def source_host(self):
        return "login-a"

    def boot_id(self):
        return subject().boot_id

    def parent_pid(self):
        return 1234

    def gateway_pid(self):
        return 2345

    def process_start_ticks(self, pid):
        return 4242 if pid == 1234 else 4250


class UnrelatedProcessSystem(ProcessSystem):
    def start_collector(self, request):
        handle = super().start_collector(request)
        records = [item for item in decode_process_sensor_stream(request.final_output.read_bytes())
                   if not isinstance(item, ProcessLifecycleEvent) or item.event_kind is not ProcessEventKind.FORK]
        records[3] = replace(records[3], common=replace(records[3].common, sequence=2))
        records[-1] = replace(records[-1], kernel_events_observed=2, ring_events_submitted=2,
                              userspace_events_received=2, events_written=2)
        request.final_output.write_bytes(b"".join(encode_process_sensor_record(item) for item in records))
        return handle


def sources(tmp_path, monkeypatch, *, host="login-a", times=(145, 150), ticks=4242,
            kind=ControllerSchedulerOperationKind.SUBMIT, job_id=14149, gateway_pid=2345,
            unrelated_gateway=False, command_rc=0, slurm_disposition=SlurmReconciliationDisposition.CONSISTENT):
    captured, frozen, _profile, options = fixture(tmp_path, monkeypatch)
    session = activate_controller_process_capture(**options,
        system=UnrelatedProcessSystem() if unrelated_gateway else ProcessSystem())
    enroll_and_finish(captured, frozen, options)
    receipt = session.stop(controller_finished_boottime_ns=180)
    projection = tmp_path / "projection"
    derived = materialize_controller_process_projection(store=captured, process_capture=options["output_directory"],
        process_capture_manifest_sha256=receipt["manifest_sha256"], destination=projection, runtime_sha256="e" * 64)
    system = GatewaySystem(ControllerSchedulerCommandResult(command_rc, f"{job_id}\n".encode(), b""), times=times)
    monkeypatch.setattr(system, "source_host", lambda: host)
    monkeypatch.setattr(system, "process_start_ticks", lambda pid: ticks if pid == 1234 else 4250)
    monkeypatch.setattr(system, "gateway_pid", lambda: gateway_pid)
    name = {"submit": "sbatch", "query": "scontrol", "cancel": "scancel"}[kind.value]
    command, digest = executable(tmp_path, name)
    gateway = execute_controller_scheduler_operation(run_id=frozen.run_id, operation_id="scheduler-operation-1",
        source_sequence=1, decision_source_type=DecisionSourceType.DETERMINISTIC_RULE,
        decision_source_identity="generic-controller", operation=kind, scheduler_cluster=frozen.cluster_name,
        target_job_id=None if kind is ControllerSchedulerOperationKind.SUBMIT else job_id,
        command_path=command, command_sha256=digest,
        argv=(str(command), "--parsable", "job.sbatch") if kind is ControllerSchedulerOperationKind.SUBMIT
        else (str(command), str(job_id)), destination=tmp_path / "gateway", normalizer_path=NORMALIZER,
        timeout_seconds=10, system=system)
    pairs, reconciliation = source_fixture(tmp_path / 'slurm', run_id=frozen.run_id,
        incomplete=slurm_disposition is SlurmReconciliationDisposition.INCOMPLETE)
    source_binding = tmp_path / 'slurm-sources.json'
    source_digest = materialize_slurm_source_binding(store=captured, reconciliation=reconciliation,
        source_pairs=pairs, destination=source_binding)
    return dict(store=captured, controller_projection=projection,
        controller_projection_manifest_sha256=derived["manifest_sha256"], projection_runtime_sha256="e" * 64,
        gateway=gateway.destination, gateway_manifest_sha256=gateway.manifest_sha256,
        slurm_reconciliation=reconciliation,
        slurm_result_sha256=hashlib.sha256((reconciliation / 'reconciliation.json').read_bytes()).hexdigest(),
        slurm_report_sha256=hashlib.sha256((reconciliation / 'reconciliation-report.json').read_bytes()).hexdigest(),
        slurm_sources=source_binding, slurm_sources_sha256=source_digest,
        normalizer_path=NORMALIZER, runtime_sha256="f" * 64), frozen


@pytest.mark.parametrize("kind", list(ControllerSchedulerOperationKind))
def test_reconciles_trusted_controller_task_gateway_and_slurm_without_workload_selectors(tmp_path, monkeypatch, kind):
    options, frozen = sources(tmp_path, monkeypatch, kind=kind)
    output = tmp_path / "binding"
    result = materialize_controller_scheduler_reconciliation(**options, destination=output)
    assert result["status"] == "confirmed"
    assert result["contract_task_id"] == frozen.task_id
    assert result["slurm_job_identity"] == "slurm-job:white-lion:14149"
    assert result["full_workflow_qualified"] is False
    assert result['schema_version'] == 'ambit.controller-scheduler-reconciliation/v0.2'
    assert result['slurm_raw_source_replay'] == 'pass'
    assert verify_controller_scheduler_reconciliation(store=options["store"], directory=output,
        expected_manifest_sha256=result["manifest_sha256"], runtime_sha256="f" * 64) == result
    assessment = json.loads((output / "assessment.json").read_bytes())
    assert assessment["gateway_task_vertex_id"] is not None
    assert assessment["controller_process_vertex_id"].endswith(":1234:start:4242")


@pytest.mark.parametrize("changes,reason", [
    ({"host": "another-login"}, "controller-source-host-disagrees"),
    ({"times": (135, 139)}, "controller-attribution-interval-disagrees"),
    ({"times": (179, 181)}, "controller-attribution-interval-disagrees"),
    ({"ticks": 9999}, "controller-process-identity-unresolved"),
    ({"gateway_pid": 9999}, "gateway-process-lineage-unresolved"),
    ({"unrelated_gateway": True}, "gateway-process-lineage-unresolved"),
    ({"job_id": 99999}, "scheduler-job-identity-disagrees"),
    ({"slurm_disposition": SlurmReconciliationDisposition.INCOMPLETE}, "slurm-reconciliation-not-consistent"),
])
def test_disagreement_retains_an_unpromoted_operation_and_explicit_unknown(tmp_path, monkeypatch, changes, reason):
    options, _frozen = sources(tmp_path, monkeypatch, **changes)
    output = tmp_path / "binding"
    result = materialize_controller_scheduler_reconciliation(**options, destination=output)
    assert result["status"] == "unresolved"
    assert result["reason"] == reason
    assert result["contract_task_id"] is None
    assert result["source_host"] == changes.get("host", "login-a")
    assert result["controller_source_host"] == "login-a"
    assert (output / "operation.jsonl").read_bytes() == (options["gateway"] / "operation.jsonl").read_bytes()


def test_replay_rejects_resealed_contract_task_substitution(tmp_path, monkeypatch):
    from src.ambit.controller_capture import _canonical
    from src.ambit.controller_process_capture import _manifest
    options, _frozen = sources(tmp_path, monkeypatch)
    output = tmp_path / "binding"
    materialize_controller_scheduler_reconciliation(**options, destination=output)
    assessment = output / "assessment.json"
    value = json.loads(assessment.read_bytes())
    value["contract_task_id"] = "task:substituted"
    assessment.chmod(0o600)
    assessment.write_bytes(_canonical(value))
    assessment.chmod(0o400)
    marker = output / "SHA256SUMS"
    marker.chmod(0o600)
    marker.write_bytes(_manifest(output, options["store"].trusted_uid))
    marker.chmod(0o400)
    with pytest.raises(ValueError, match="replay"):
        verify_controller_scheduler_reconciliation(store=options["store"], directory=output,
            expected_manifest_sha256=hashlib.sha256(marker.read_bytes()).hexdigest(), runtime_sha256="f" * 64)


def test_confirmed_attribution_does_not_turn_a_failed_query_into_success(tmp_path, monkeypatch):
    from src.ambit.storage.jsonl_canonical_records import decode_canonical_record_line
    options, _frozen = sources(tmp_path, monkeypatch, kind=ControllerSchedulerOperationKind.QUERY, command_rc=1)
    output = tmp_path / "binding"
    result = materialize_controller_scheduler_reconciliation(**options, destination=output)
    assert result["status"] == "confirmed"
    operation = decode_canonical_record_line((output / "operation.jsonl").read_bytes())
    assert operation.outcome.value == "failed"
    assert operation.result_code == "exit:1"


def test_failed_publication_keeps_a_nonreusable_unsealed_prefix(tmp_path, monkeypatch):
    options, _frozen = sources(tmp_path, monkeypatch)
    output = tmp_path / "binding"
    write = options["store"]._write
    def fail_marker(path, payload, *args):
        if path == output / "SHA256SUMS":
            raise OSError("injected marker failure")
        return write(path, payload, *args)
    monkeypatch.setattr(options["store"], "_write", fail_marker)
    with pytest.raises(OSError, match="marker failure"):
        materialize_controller_scheduler_reconciliation(**options, destination=output)
    assert (output / "assessment.json").exists()
    assert not (output / "SHA256SUMS").exists()
    with pytest.raises(FileExistsError):
        materialize_controller_scheduler_reconciliation(**options, destination=output)


def test_changed_raw_snapshot_blocks_controller_attribution_before_publication(tmp_path, monkeypatch):
    options, _ = sources(tmp_path, monkeypatch)
    binding = json.loads(options['slurm_sources'].read_bytes())
    raw = Path(binding['snapshots'][0]['raw']) / 'stdout.json'
    raw.write_bytes(b'{}\n')
    output = tmp_path / 'must-not-publish'
    with pytest.raises(ValueError, match='source tree digest'):
        materialize_controller_scheduler_reconciliation(**options, destination=output)
    assert not output.exists()


def test_resealed_legacy_pair_only_boundary_cannot_claim_raw_replay(tmp_path, monkeypatch):
    from src.ambit.controller_capture import _canonical
    from src.ambit.controller_process_capture import _manifest
    options, _ = sources(tmp_path, monkeypatch)
    output = tmp_path / 'binding'
    materialize_controller_scheduler_reconciliation(**options, destination=output)
    source_path = output / 'source-binding.json'
    value = json.loads(source_path.read_bytes())
    value['schema_version'] = 'ambit.controller-scheduler-reconciliation-input/v0.1'
    value.pop('slurm_sources')
    value.pop('slurm_sources_sha256')
    source_path.chmod(0o600)
    source_path.write_bytes(_canonical(value))
    source_path.chmod(0o400)
    marker = output / 'SHA256SUMS'
    marker.chmod(0o600)
    marker.write_bytes(_manifest(output, options['store'].trusted_uid))
    marker.chmod(0o400)
    with pytest.raises(ValueError, match='source binding is invalid'):
        verify_controller_scheduler_reconciliation(store=options['store'], directory=output,
            expected_manifest_sha256=hashlib.sha256(marker.read_bytes()).hexdigest(), runtime_sha256='f' * 64)


def test_admin_cli_exposes_pinned_scheduler_creation_and_replay(tmp_path, monkeypatch, capsys):
    from src.ambit import controller_capture_cli as cli
    options, _frozen = sources(tmp_path, monkeypatch)
    output = tmp_path / "binding"
    monkeypatch.setattr(cli, "_configuration", lambda args: options["store"])
    monkeypatch.setattr(cli, "require_pinned_runtime", lambda *args: None)
    common = ["--registry-root", str(tmp_path), "--capture-root", str(options["store"].root),
              "--runtime", str(tmp_path / "runtime.pyz"), "--runtime-sha256", "f" * 64,
              "--python-sha256", "a" * 64, "--capture-runtime-sha256", "d" * 64]
    inputs = []
    for name in ("controller_projection", "controller_projection_manifest_sha256", "projection_runtime_sha256",
                 "gateway", "gateway_manifest_sha256", "slurm_reconciliation", "slurm_result_sha256", "slurm_report_sha256",
                 "slurm_sources", "slurm_sources_sha256"):
        inputs.extend(("--" + name.replace("_", "-"), str(options[name])))
    assert cli.main(["reconcile-scheduler", *common, *inputs, "--scheduler-normalizer", str(NORMALIZER),
                     "--destination", str(output)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert cli.main(["verify-scheduler", *common, "--directory", str(output),
                     "--manifest-sha256", result["manifest_sha256"]]) == 0
    assert json.loads(capsys.readouterr().out) == result


def test_bad_source_pin_cannot_publish_and_existing_boundary_cannot_be_overwritten(tmp_path, monkeypatch):
    options, _frozen = sources(tmp_path, monkeypatch)
    output = tmp_path / "binding"
    with pytest.raises(ValueError, match="digest|manifest"):
        materialize_controller_scheduler_reconciliation(**{**options, "gateway_manifest_sha256": "0" * 64}, destination=output)
    assert not output.exists()
    materialize_controller_scheduler_reconciliation(**options, destination=output)
    with pytest.raises(FileExistsError):
        materialize_controller_scheduler_reconciliation(**options, destination=output)


def test_replay_checks_original_gateway_bytes_and_all_three_runtime_epochs(tmp_path, monkeypatch):
    options, _frozen = sources(tmp_path, monkeypatch)
    output = tmp_path / "binding"
    result = materialize_controller_scheduler_reconciliation(**options, destination=output)
    source_binding = json.loads((output / "source-binding.json").read_bytes())
    assert source_binding["capture_runtime_sha256"] == "d" * 64
    assert source_binding["projection_runtime_sha256"] == "e" * 64
    assert source_binding["runtime_sha256"] == "f" * 64
    with pytest.raises(ValueError, match="implementation"):
        verify_controller_scheduler_reconciliation(store=options["store"], directory=output,
            expected_manifest_sha256=result["manifest_sha256"], runtime_sha256="a" * 64)
    (options["gateway"] / "stdout.raw").write_bytes(b"changed scheduler response\n")
    with pytest.raises(ValueError, match="manifest"):
        verify_controller_scheduler_reconciliation(store=options["store"], directory=output,
            expected_manifest_sha256=result["manifest_sha256"], runtime_sha256="f" * 64)


def test_untrusted_source_write_access_is_rejected_before_publication(tmp_path, monkeypatch):
    options, _frozen = sources(tmp_path, monkeypatch)
    (options["gateway"] / "observation.json").chmod(0o666)
    output = tmp_path / "binding"
    with pytest.raises(ValueError, match="unsafe"):
        materialize_controller_scheduler_reconciliation(**options, destination=output)
    assert not output.exists()
