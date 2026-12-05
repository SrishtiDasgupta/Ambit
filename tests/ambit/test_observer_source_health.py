"""Semantic health from existing valid wire fixtures, never kernel qualification."""
from dataclasses import replace
import json

import pytest

from src.ambit.observer_source_health import audit_native_sources
from src.ambit.schemas.process_sensor_records import ProcessSensorScopeMatch, ProcessSensorStatus
from src.ambit.schemas.trusted_successful_exec import TrustedSuccessfulExecContext, TrustedSuccessfulExecTerminal, TrustedSuccessfulExecStatus
from src.ambit.storage.jsonl_process_sensor_records import encode_process_sensor_record
from src.ambit.storage.json_trusted_successful_exec import encode_trusted_successful_exec_stream
from src.ambit.storage.jsonl_filesystem_sensor_records import encode_filesystem_sensor_record
from src.ambit.storage.jsonl_network_sensor_records import encode_network_sensor_record
from src.ambit.filesystem_sensor_abi import encode_filesystem_open_record
from tests.ambit.test_slurm_observer_capture import network_replay_inputs
from tests.ambit.test_process_sensor_stream_writer_c import context, health, fork, exiting
from tests.ambit.test_filesystem_sensor_capture import capture_context, terminal as fs_terminal
from tests.ambit.test_filesystem_sensor_abi import raw_record


def encoded(value):
    return (json.dumps(value, sort_keys=True, separators=(',', ':')) + '\n').encode()


def sources(tmp_path):
    profile, binding, terminal, network = network_replay_inputs(tmp_path)
    profile['schema_version'] = 'ambit.slurm-observer-capture-profile/v0.4'
    del profile['maximum_output_bytes']
    profile['storage'] = dict(spool=str(tmp_path/'spool'), archive=str(tmp_path/'archive'), workers=2,
        segment_bytes=4096, segment_seconds=1, minimum_free_bytes=0, delivery_grace_seconds=5, worker_stop_seconds=2)
    binding['schema_version'] = terminal['schema_version'] = 'ambit.slurm-observer-capture-session/v0.4'
    binding.update(producer_instance_id='successful-fixture', filesystem_platform_source='live-linux',
        collectors_ready_boottime_ns=200)
    binding['collector_pids'].update(process=301, success=302, filesystem=303)
    terminal['collector_exit_codes'].update(process=0, success=0, filesystem=0)
    pc = replace(context(), node_name=binding['source_host'], boot_id=binding['boot_id'],
        cluster_name=profile['cluster_name'], collector_pid=301, collector_euid=0,
        target_cgroup_id=42, target_cgroup_path=profile['capture_cgroup'], started_boot_ns=1,
        scope_match=ProcessSensorScopeMatch.TARGET_AND_DESCENDANTS,
        sensor_binary_sha256=profile['process_collector_sha256'])
    process = (pc,
        health(ProcessSensorStatus.STARTED, boot_ns=100, observed=0, submitted=0, received=0, rejected=0, written=0),
        fork(), exiting(),
        health(ProcessSensorStatus.STOPPED, boot_ns=104, observed=2, submitted=2, received=2, rejected=0, written=2))
    sc = TrustedSuccessfulExecContext(run_id=binding['session_id'], source_host=binding['source_host'],
        boot_id=binding['boot_id'], producer_instance_id=binding['producer_instance_id'],
        target_cgroup_path=profile['capture_cgroup'], target_cgroup_id=42, scope_match='target_and_descendants',
        schema_version='ambit.trusted-successful-exec/v0.2')
    st = TrustedSuccessfulExecTerminal(producer_instance_id=sc.producer_instance_id,
        status=TrustedSuccessfulExecStatus.STOPPED, kernel_events_observed=0, ring_events_submitted=0,
        ring_reservation_failures=0, identity_read_failures=0, userspace_events_received=0,
        observations_written=0, abi_records_rejected=0, userspace_write_failures=0,
        runtime_failures=0, error_code=None, schema_version=sc.schema_version)
    fc = replace(capture_context(), node_name=binding['source_host'], boot_id=binding['boot_id'],
        cluster_name=profile['cluster_name'], collector_pid=303, collector_euid=0,
        target_cgroup_id=42, target_cgroup_path=profile['capture_cgroup'],
        sensor_binary_sha256=profile['filesystem_collector_sha256'])
    from src.ambit.schemas.filesystem_sensor_records import FilesystemSensorScopeMatch
    fc = replace(fc, scope_match=FilesystemSensorScopeMatch.TARGET_AND_DESCENDANTS)
    binding['filesystem_sensor_instance_id'] = fc.sensor_instance_id
    payloads = {'process/events.jsonl': b''.join(encode_process_sensor_record(r) for r in process),
        'success/events.jsonl': encode_trusted_successful_exec_stream((sc, st)),
        'filesystem/context.jsonl': encode_filesystem_sensor_record(fc),
        'filesystem/filesystem.raw': encode_filesystem_open_record(raw_record()),
        'filesystem/collector-terminal.json': encoded(fs_terminal())}
    names = {'dns':'network-dns', 'socket-connect-shutdown':'network-connect', 'socket-lifecycle-transfer':'network-transfer'}
    for item in network:
        name = names[item.role.value]
        payloads[name+'/context.jsonl'] = encode_network_sensor_record(item.context)
        payloads[name+'/events.raw'] = item.raw_payload
        payloads[name+'/terminal.json'] = item.terminal_payload
    return profile, binding, terminal, payloads


@pytest.mark.parametrize('overflow', [False, True])
def test_direct_health_audit_includes_recording_queue_health(tmp_path, overflow):
    import hashlib
    from src.ambit.observer_capture_storage import decode_filesystem_queue_health
    from tests.ambit.test_observer_recording_policy import policy, queue
    profile, binding, terminal, payloads = sources(tmp_path)
    profile['recording_policy'] = policy()
    native = payloads['filesystem/collector-terminal.json']
    count = json.loads(native)['events_written']
    counters = dict(queue(), accepted_bytes=count * 672, written_bytes=count * 672,
                    maximum_queued_bytes=count * 672, overflow_failures=int(overflow))
    stdout = b'AMBIT_FILESYSTEM_ASYNC_OUTPUT_V01 ' + encoded(counters)
    health = decode_filesystem_queue_health(stdout, events_written=count)
    health.update(collector_stdout_sha256=hashlib.sha256(stdout).hexdigest(),
                  collector_terminal_sha256=hashlib.sha256(native).hexdigest())
    payloads['filesystem/collector.stdout'] = stdout
    payloads['filesystem/collector-output-health.json'] = encoded(health)
    terminal['filesystem_output_health'] = health
    result = audit_native_sources(profile, binding, terminal, payloads)
    assert result['all_sources_replayed'] is True
    assert result['all_sources_clean'] is (not overflow)
    assert result['filesystem_output_health'] == health
    payloads['filesystem/collector-output-health.json'] = encoded(dict(health, clean=not health['clean']))
    with pytest.raises(ValueError, match='queue health'):
        audit_native_sources(profile, binding, terminal, payloads)


def test_valid_native_schemas_are_replayed_without_claiming_workflow_or_platform_qualification(tmp_path):
    result = audit_native_sources(*sources(tmp_path))
    assert result['all_sources_replayed'] is True, result
    assert result['all_sources_clean'] is True, result
    assert result['sources']['process']['event_count'] == 2
    assert result['sources']['filesystem']['event_count'] == 1
    assert result['sources']['success']['arguments_complete'] is True
    assert result['platform_qualified'] is False and result['measurement_complete'] is False
    assert result['workflow_attribution'] == 'not-established'


def test_valid_loss_report_remains_incomplete_instead_of_becoming_clean(tmp_path):
    profile, binding, terminal, payloads = sources(tmp_path)
    failed = fs_terminal(disposition='detected-incomplete')
    failed.update(kernel_operations_observed=2, ring_reservation_failures=1,
        syscall_entries_observed=2, syscall_exits_observed=2)
    payloads['filesystem/collector-terminal.json'] = encoded(failed)
    terminal['collector_exit_codes']['filesystem'] = 1
    result = audit_native_sources(profile, binding, terminal, payloads)
    assert result['all_sources_replayed'] is True
    assert result['all_sources_clean'] is False
    assert result['sources']['filesystem']['status'] == 'incomplete'
    assert result['sources']['filesystem']['health']['ring_reservation_failures'] == 1
    assert result['sources']['process']['status'] == 'clean'


def test_invalid_wire_data_and_foreign_actor_never_get_clean_status(tmp_path):
    profile, binding, terminal, payloads = sources(tmp_path)
    payloads['filesystem/filesystem.raw'] = b'partial'
    binding['collector_pids']['process'] += 100
    result = audit_native_sources(profile, binding, terminal, payloads)
    assert result['all_sources_replayed'] is False and result['all_sources_clean'] is False
    assert result['sources']['filesystem']['status'] == 'invalid'
    assert result['sources']['process']['status'] == 'invalid'
    assert result['sources']['success']['status'] == 'clean'


def test_snapshot_fixture_cannot_be_promoted_to_native_platform_context(tmp_path):
    profile, binding, terminal, payloads = sources(tmp_path)
    binding['filesystem_platform_source'] = 'explicit-test-context'
    result = audit_native_sources(profile, binding, terminal, payloads)
    assert result['sources']['filesystem']['status'] == 'invalid'
    assert result['all_sources_clean'] is False


def test_legacy_success_schema_does_not_establish_argument_completeness(tmp_path):
    from src.ambit.storage.json_trusted_successful_exec import decode_trusted_successful_exec_stream
    profile, binding, terminal, payloads = sources(tmp_path)
    records = decode_trusted_successful_exec_stream(payloads['success/events.jsonl'])
    payloads['success/events.jsonl'] = encode_trusted_successful_exec_stream(tuple(
        replace(record, schema_version='ambit.trusted-successful-exec/v0.1') for record in records))
    result = audit_native_sources(profile, binding, terminal, payloads)
    assert result['sources']['success']['status'] == 'clean'
    assert result['sources']['success']['arguments_complete'] is False


def test_e1_success_audits_arguments_and_stdout(tmp_path):
    from src.ambit.schemas.trusted_successful_exec import TRUSTED_SUCCESSFUL_EXEC_SCHEMA_E1
    from src.ambit.storage.json_trusted_successful_exec import decode_trusted_successful_exec_stream
    profile, binding, terminal, payloads = sources(tmp_path)
    records = decode_trusted_successful_exec_stream(payloads['success/events.jsonl'])
    payloads['success/events.jsonl'] = encode_trusted_successful_exec_stream(tuple(
        replace(record, schema_version=TRUSTED_SUCCESSFUL_EXEC_SCHEMA_E1) for record in records))
    result = audit_native_sources(profile, binding, terminal, payloads)
    assert result['sources']['success']['status'] == 'clean'
    assert result['sources']['success']['arguments_complete'] is True
    assert result['sources']['success']['stdout_event_count'] == 0


def test_missing_source_does_not_hide_valid_peer_records(tmp_path):
    profile, binding, terminal, payloads = sources(tmp_path)
    del payloads['process/events.jsonl']
    result = audit_native_sources(profile, binding, terminal, payloads)
    assert result['all_sources_replayed'] is False
    assert result['sources']['process']['status'] == 'invalid'
    assert result['sources']['filesystem']['event_count'] == 1
    assert result['sources']['network-dns']['status'] == 'clean'


@pytest.mark.parametrize(('selection', 'excluded'), [
    ('benchmark-minus-transfer-v1', {'network-transfer'}),
    ('benchmark-minus-dns-v1', {'network-dns'}),
    ('benchmark-attribution-core-v1', {'network-dns', 'network-transfer'}),
])
def test_benchmark_selections_verify_every_enabled_source(tmp_path, selection, excluded):
    from src.ambit.slurm_observer_capture import collector_commands
    profile, binding, terminal, payloads = sources(tmp_path)
    profile['source_selection'] = selection
    for channel in excluded:
        del binding['collector_pids'][channel]
        del binding['network_sensor_instances'][channel]
        del terminal['collector_exit_codes'][channel]
        payloads = {k: v for k, v in payloads.items() if not k.startswith(channel + '/')}
    enabled = set(binding['collector_pids'])
    assert set(collector_commands(profile, binding, tmp_path, 3)) == enabled
    report = audit_native_sources(profile, binding, terminal, payloads)
    assert set(report['disabled_sources']) == excluded
    assert set(report['enabled_sources']) == set(report['sources']) == enabled
    assert report['all_sources_clean']
    del payloads['network-connect/terminal.json']
    assert not audit_native_sources(profile, binding, terminal, payloads)['all_sources_replayed']


def test_stopped_process_with_ring_loss_cannot_look_clean(tmp_path):
    from src.ambit.storage.jsonl_process_sensor_records import decode_process_sensor_stream
    profile, binding, terminal, payloads = sources(tmp_path)
    records = decode_process_sensor_stream(payloads['process/events.jsonl'])
    lost = replace(records[-1], kernel_events_observed=3, ring_reservation_failures=1)
    payloads['process/events.jsonl'] = b''.join(encode_process_sensor_record(item)
        for item in (*records[:-1], lost))
    result = audit_native_sources(profile, binding, terminal, payloads)
    assert result['all_sources_replayed'] is True
    assert result['sources']['process']['status'] == 'incomplete'
    assert result['sources']['process']['health']['ring_reservation_failures'] == 1


def test_successful_exec_failure_exit_is_preserved_with_its_valid_records(tmp_path):
    profile, binding, terminal, payloads = sources(tmp_path)
    terminal['collector_exit_codes']['success'] = 4
    result = audit_native_sources(profile, binding, terminal, payloads)
    assert result['all_sources_replayed'] is True
    assert result['sources']['success']['status'] == 'incomplete'
    assert result['sources']['success']['collector_exit_code'] == 4


def test_intermediate_health_is_not_counted_as_an_operation(tmp_path):
    from src.ambit.storage.jsonl_process_sensor_records import decode_process_sensor_stream
    profile, binding, terminal, payloads = sources(tmp_path)
    records = decode_process_sensor_stream(payloads['process/events.jsonl'])
    payloads['process/events.jsonl'] = b''.join(encode_process_sensor_record(item)
        for item in (*records[:-1], replace(records[1], boot_ns=103,
            status=ProcessSensorStatus.COUNTER_SNAPSHOT), records[-1]))
    result = audit_native_sources(profile, binding, terminal, payloads)
    assert result['sources']['process']['status'] == 'clean', result
    assert result['sources']['process']['event_count'] == 2


@pytest.mark.parametrize('mutation', ['foreign-session', 'missing-terminal', 'after-stop'])
def test_source_and_capture_closure_disagreements_are_refused(tmp_path, mutation):
    profile, binding, terminal, payloads = sources(tmp_path)
    if mutation == 'foreign-session':
        terminal['session_id'] = 'another-session'
        with pytest.raises(ValueError, match='capture binding'):
            audit_native_sources(profile, binding, terminal, payloads)
        return
    if mutation == 'missing-terminal':
        payloads['success/events.jsonl'] = payloads['success/events.jsonl'].splitlines(keepends=True)[0]
        channel = 'success'
    else:
        binding['collectors_ready_boottime_ns'] = 2
        terminal['capture_stopped_boottime_ns'] = 150
        # Existing native network fixture includes a response later than this.
        channel = 'network-dns'
    result = audit_native_sources(profile, binding, terminal, payloads)
    assert result['sources'][channel]['status'] == 'invalid', result
    assert result['all_sources_clean'] is False
