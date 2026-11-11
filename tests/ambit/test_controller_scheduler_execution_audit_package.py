from __future__ import annotations

import hashlib
import json
import stat
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.controller_capture import _canonical
from src.ambit.controller_executable_capture import activate_controller_executable_capture
from src.ambit.controller_process_capture import activate_controller_process_capture, _manifest
from src.ambit.controller_process_projection import materialize_controller_process_projection
from src.ambit.controller_scheduler_execution_audit import materialize_execution_audit, verify_execution_audit
from src.ambit.controller_scheduler_inventory import initialize_inventory, seal_inventory
from tests.ambit.test_controller_capture import subject
from tests.ambit.test_controller_executable_capture import fixture, System
from tests.ambit.test_controller_process_capture import ControllerSystem, enroll_and_finish
from tests.ambit.test_controller_scheduler_inventory import live_profile
from tests.ambit.test_controller_scheduler_reconciliation import ProcessSystem, GatewaySystem, NORMALIZER, source_fixture
from src.ambit.schemas.process_sensor_records import ProcessLifecycleEvent, ProcessEventKind, ForkEvent, ExecEvent
from src.ambit.storage.jsonl_process_sensor_records import decode_process_sensor_stream, encode_process_sensor_record


class ClientProcessSystem(ProcessSystem):
    def start_collector(self, request):
        handle = super().start_collector(request)
        records = list(decode_process_sensor_stream(request.final_output.read_bytes()))
        common = records[2].common
        records[-1:-1] = [
            ProcessLifecycleEvent(replace(common, sequence=4, boot_ns=146, pid=2345, tgid=2345),
                                  ProcessEventKind.FORK, ForkEvent(2345, 3456, b'gateway', b'client')),
            ProcessLifecycleEvent(replace(common, sequence=5, boot_ns=147, pid=3456, tgid=3456),
                                  ProcessEventKind.EXEC, ExecEvent(3456, 3456, b'/renamed/client', False)),
        ]
        records[-1] = replace(records[-1], kernel_events_observed=5, ring_events_submitted=5,
                              userspace_events_received=5, events_written=5)
        request.final_output.write_bytes(b''.join(encode_process_sensor_record(item) for item in records))
        return handle


class ClientExecutableSystem(System):
    def __init__(self, process_path, client_digest):
        super().__init__()
        self.process_path, self.client_digest = process_path, client_digest

    def start(self, request):
        from src.ambit.schemas.trusted_successful_exec import TrustedSuccessfulExecObservation
        from src.ambit.storage.json_trusted_executable_handoff import decode_trusted_executable_handoff_stream, encode_trusted_executable_handoff_stream
        from src.ambit.storage.json_trusted_successful_exec import decode_trusted_successful_exec_stream, encode_trusted_successful_exec_stream
        from tests.ambit.test_trusted_executable_handoff import observation, terminal
        handle = super().start(request)
        left = decode_trusted_executable_handoff_stream(request.handoff_final.read_bytes())
        right_path = request.successful_exec_stderr.parent / request.successful_exec_final_name
        right = decode_trusted_successful_exec_stream(right_path.read_bytes())
        events = [item for item in decode_process_sensor_stream(self.process_path.read_bytes())
                  if isinstance(item, ProcessLifecycleEvent) and item.event_kind is ProcessEventKind.EXEC]
        handles, successes = [], []
        for index, item in enumerate(events, 1):
            fd = replace(observation(), producer_instance_id=request.producer_instance_id, event_sequence=index,
                observed_boot_ns=item.common.boot_ns - 1, caller_tgid=item.common.tgid,
                caller_start_ticks={1234: 4242, 2345: 4250, 3456: 4260}[item.common.tgid],
                caller_cgroup_path=str(request.configuration.target_cgroup), caller_cgroup_id=42, inode=500 + index,
                observed_descriptor_path=item.event.filename,
                executable_sha256=self.client_digest if item.common.tgid == 3456 else 'a' * 64)
            handles.append(fd)
            successes.append(TrustedSuccessfulExecObservation(request.producer_instance_id, index, item.common.boot_ns,
                42, item.common.tgid, item.event.pid, item.event.old_pid, fd.device_major, fd.device_minor,
                fd.inode, fd.file_size, fd.ctime_ns, stat.S_IFREG | 0o555, item.event.filename, False))
        count = len(events)
        end = replace(terminal(), producer_instance_id=request.producer_instance_id, events_received=count,
            permission_events=count, scope_matched=count, scope_unmatched=0, digests_succeeded=count,
            observations_written=count, allow_responses=count)
        request.handoff_final.write_bytes(encode_trusted_executable_handoff_stream((left[0], *handles, end)))
        end = replace(right[-1], kernel_events_observed=count, ring_events_submitted=count,
                      userspace_events_received=count, observations_written=count)
        right_path.write_bytes(encode_trusted_successful_exec_stream((right[0], *successes, end)))
        return handle


def inputs(tmp_path, monkeypatch, *, registered=False, registration_time=146):
    """Real source encoders and verifiers; only kernel collection is simulated."""
    captured, frozen, process, executable = fixture(tmp_path, monkeypatch)
    launch_path = process['launch_plan_path']
    launch_path.chmod(0o600)
    launch = json.loads(launch_path.read_bytes())
    launch_path.write_bytes(_canonical({**live_profile(launch), **launch,
                                       'schema_version': 'ambit.controller-launch-plan/v0.6'}))
    launch_path.chmod(0o400)
    launch_pin = hashlib.sha256(launch_path.read_bytes()).hexdigest()
    process['launch_plan_sha256'] = executable['launch_plan_sha256'] = launch_pin
    inventory = tmp_path / 'inventory'
    initialize_inventory(store=captured, launch_plan=launch_path, launch_plan_sha256=launch_pin,
        inventory_root=inventory, normalizer_path=Path('src/ambit/controller_scheduler_operation_normalizer.py').resolve(),
        clock=lambda: 1, observer=lambda pid: subject())
    from tests.ambit.test_controller_scheduler_operation_linux import executable as command_fixture
    command, command_pin = command_fixture(tmp_path, 'sbatch')
    process_session = activate_controller_process_capture(**process, system=ClientProcessSystem() if registered else ControllerSystem())
    executable_session = activate_controller_executable_capture(**executable,
        system=ClientExecutableSystem(process_session.runtime.handle.request.final_output, command_pin) if registered else System())
    enroll_and_finish(captured, frozen, process)
    if registered:
        from src.ambit.controller_scheduler_inventory import LocalInventoryClient, handle_inventory_request
        from src.ambit.controller_scheduler_operation_linux import execute_controller_scheduler_operation, ControllerSchedulerCommandResult
        from src.ambit.schemas.controller_scheduler_operation import ControllerSchedulerOperationKind
        from src.ambit.schemas.operation_records import DecisionSourceType
        gateway_actor = subject(pid=2345, ticks=4250)
        gateway_actor = replace(gateway_actor, proc_stat=gateway_actor.proc_stat.replace(b') S 0 ', b') S 1234 ', 1))
        # The gateway timestamps its request at 145 before contacting the
        # receiver. The receipt must follow it and precede the exec at 147.
        ticks = iter((registration_time, 151))
        def exchange(payload):
            return handle_inventory_request(store=captured, root=inventory, peer_pid=2345,
                peer_uid=frozen.execution_uid, payload=payload, clock=lambda: next(ticks),
                observer=lambda pid: gateway_actor if pid == 2345 else subject())
        gateway = execute_controller_scheduler_operation(run_id=frozen.run_id, operation_id='registered-client',
            source_sequence=1, decision_source_type=DecisionSourceType.DETERMINISTIC_RULE,
            decision_source_identity='generic-controller', operation=ControllerSchedulerOperationKind.SUBMIT,
            scheduler_cluster=frozen.cluster_name, target_job_id=None, command_path=command, command_sha256=command_pin,
            argv=(str(command), '--parsable', 'job.sbatch'), destination=tmp_path / 'gateway',
            normalizer_path=NORMALIZER, timeout_seconds=10,
            system=GatewaySystem(ControllerSchedulerCommandResult(0, b'14149\n', b''), times=(145, 150)),
            inventory=LocalInventoryClient(frozen.run_id, exchange))
    process_receipt = process_session.stop(controller_finished_boottime_ns=180)
    executable_receipt = executable_session.stop(controller_finished_boottime_ns=180)
    closed = seal_inventory(store=captured, root=inventory, process_capture=process['output_directory'],
        process_manifest_sha256=process_receipt['manifest_sha256'], clock=lambda: 200, scope_empty=lambda *args: True)
    projection = tmp_path / 'projection'
    projected = materialize_controller_process_projection(store=captured, process_capture=process['output_directory'],
        process_capture_manifest_sha256=process_receipt['manifest_sha256'], destination=projection, runtime_sha256='e' * 64)
    identities = json.loads((executable['output_directory'] / 'identities.json').read_bytes())
    selected = command_pin if registered else identities['by_source_sequence'][0]['executable_sha256']
    sources = ()
    if registered:
        from src.ambit.slurm_reconciliation_source_replay import materialize_slurm_source_binding
        from src.ambit.controller_scheduler_reconciliation import materialize_controller_scheduler_reconciliation
        from src.ambit.controller_scheduler_coverage import SchedulerCoverageSource
        pairs, reconciliation = source_fixture(tmp_path / 'slurm', run_id=frozen.run_id)
        raw_binding = tmp_path / 'slurm-sources.json'
        raw_pin = materialize_slurm_source_binding(store=captured, reconciliation=reconciliation,
            source_pairs=pairs, destination=raw_binding)
        destination = tmp_path / 'reconciliation'
        result = materialize_controller_scheduler_reconciliation(store=captured, controller_projection=projection,
            controller_projection_manifest_sha256=projected['manifest_sha256'], projection_runtime_sha256='e' * 64,
            gateway=gateway.destination, gateway_manifest_sha256=gateway.manifest_sha256,
            slurm_reconciliation=reconciliation,
            slurm_result_sha256=hashlib.sha256((reconciliation / 'reconciliation.json').read_bytes()).hexdigest(),
            slurm_report_sha256=hashlib.sha256((reconciliation / 'reconciliation-report.json').read_bytes()).hexdigest(),
            slurm_sources=raw_binding, slurm_sources_sha256=raw_pin, normalizer_path=NORMALIZER,
            runtime_sha256='f' * 64, destination=destination)
        assert result['status'] == 'confirmed'
        sources = (SchedulerCoverageSource(destination, result['manifest_sha256'], 'f' * 64),)
    return dict(store=captured, projection=projection, projection_manifest_sha256=projected['manifest_sha256'],
        projection_runtime_sha256='e' * 64, executable_capture=executable['output_directory'],
        executable_manifest_sha256=executable_receipt['manifest_sha256'], inventory=inventory,
        inventory_manifest_sha256=closed['manifest_sha256'], scheduler_sources=sources, selected_digests=(selected,),
        runtime_sha256='f' * 64)


def replay(options, destination, digest):
    return verify_execution_audit(store=options['store'], directory=destination,
        expected_manifest_sha256=digest, runtime_sha256=options['runtime_sha256'])


def test_publishes_and_independently_replays_native_execution_outside_empty_inventory(tmp_path, monkeypatch):
    options = inputs(tmp_path, monkeypatch)
    destination = tmp_path / 'audit'
    result = materialize_execution_audit(**options, destination=destination)
    assert result['native_execution_count'] == result['unaccounted_execution_count'] == 1
    assert result['registered_coverage_complete'] is True
    assert result['executions'][0]['scheduler_outcome'] == 'unknown'
    assert result['all_scheduler_access_covered'] is False
    assert result['platform_qualified'] is False
    assert replay(options, destination, result['manifest_sha256']) == result


def test_registered_client_match_replays_native_lineage_inventory_and_raw_scheduler_sources(tmp_path, monkeypatch):
    options = inputs(tmp_path, monkeypatch, registered=True)
    destination = tmp_path / 'audit'
    result = materialize_execution_audit(**options, destination=destination)
    assert result['native_execution_count'] == 3
    assert result['matched_execution_count'] == 1
    assert result['unaccounted_execution_count'] == result['unresolved_execution_count'] == 0
    assert result['executions'][0]['source_sequence'] == 5
    assert result['executions'][0]['scheduler_outcome'] == 'succeeded'
    begin = json.loads((options['inventory'] / 'attempt-000001/begin.json').read_bytes())
    assert (begin['request']['started_monotonic_ns'] <= begin['observed_boottime_ns']
            <= result['executions'][0]['observed_boottime_ns'])
    assert result['registrations_without_unique_exec'] == []
    assert replay(options, destination, result['manifest_sha256']) == result
    omitted = materialize_execution_audit(**{**options, 'scheduler_sources': ()}, destination=tmp_path / 'omitted')
    assert omitted['registered_coverage_complete'] is False
    assert omitted['unresolved_execution_count'] == 1
    assert omitted['unaccounted_execution_count'] == 0


def test_registration_receipt_cannot_predate_its_request(tmp_path, monkeypatch):
    with pytest.raises(ValueError, match='scheduler inventory begin identity or path disagrees'):
        inputs(tmp_path, monkeypatch, registered=True, registration_time=144)
    assert not (tmp_path / 'inventory/attempt-000001').exists()
    assert not (tmp_path / 'gateway').exists()
    assert not (tmp_path / 'gateway.partial').exists()


@pytest.mark.parametrize('source', ['projection', 'executable_capture', 'inventory'])
def test_changed_upstream_bytes_prevent_publication_and_invalidate_replay(tmp_path, monkeypatch, source):
    options = inputs(tmp_path, monkeypatch)
    destination = tmp_path / 'audit'
    result = materialize_execution_audit(**options, destination=destination)
    marker = options[source] / 'SHA256SUMS'
    marker.chmod(0o600)
    marker.write_bytes(marker.read_bytes() + b'changed\n')
    marker.chmod(0o400)
    with pytest.raises(ValueError):
        replay(options, destination, result['manifest_sha256'])
    absent = tmp_path / 'rejected'
    with pytest.raises(ValueError):
        materialize_execution_audit(**options, destination=absent)
    assert not absent.exists()


def test_resealed_report_cannot_erase_unaccounted_execution(tmp_path, monkeypatch):
    options = inputs(tmp_path, monkeypatch)
    destination = tmp_path / 'audit'
    materialize_execution_audit(**options, destination=destination)
    assessment = destination / 'assessment.json'
    value = json.loads(assessment.read_bytes())
    value['unaccounted_execution_count'] = 0
    assessment.chmod(0o600)
    assessment.write_bytes(_canonical(value))
    assessment.chmod(0o400)
    marker = destination / 'SHA256SUMS'
    marker.chmod(0o600)
    marker.write_bytes(_manifest(destination, options['store'].trusted_uid))
    marker.chmod(0o400)
    with pytest.raises(ValueError, match='semantic replay'):
        replay(options, destination, hashlib.sha256(marker.read_bytes()).hexdigest())


def test_foreign_projection_and_producer_runtime_fail_closed(tmp_path, monkeypatch):
    options = inputs(tmp_path, monkeypatch)
    with pytest.raises(ValueError):
        materialize_execution_audit(**{**options, 'projection_runtime_sha256': '0' * 64}, destination=tmp_path / 'foreign')
    assert not (tmp_path / 'foreign').exists()
    destination = tmp_path / 'audit'
    result = materialize_execution_audit(**options, destination=destination)
    options['store'].runtime_sha256 = '0' * 64
    with pytest.raises(ValueError, match='source binding'):
        replay(options, destination, result['manifest_sha256'])
