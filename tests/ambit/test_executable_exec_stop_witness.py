from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict, replace
import hashlib
import json
import stat

import pytest

from src.ambit.executable_exec_stop_witness import compare_native_witness, replay_witness_report, summarize_witnessed_pair
from src.ambit.schemas.trusted_successful_exec import (
    TRUSTED_SUCCESSFUL_EXEC_SCHEMA_V02 as SCHEMA,
    TrustedSuccessfulExecContext, TrustedSuccessfulExecObservation,
    TrustedSuccessfulExecStatus, TrustedSuccessfulExecTerminal,
)
from src.ambit.storage.json_trusted_successful_exec import encode_trusted_successful_exec_stream


def sources():
    context = TrustedSuccessfulExecContext(run_id='owned-test', source_host='node',
        boot_id='11111111-1111-4111-8111-111111111111', producer_instance_id='producer-1',
        target_cgroup_path='/sys/fs/cgroup/owned-test', target_cgroup_id=99,
        scope_match='exact', schema_version=SCHEMA)
    observation = TrustedSuccessfulExecObservation(producer_instance_id='producer-1', sequence=1,
        boot_ns=100, cgroup_id=99, tgid=123, exec_pid=123, old_pid=124,
        device_major=0, device_minor=60, inode=999, file_size=25, ctime_ns=50,
        file_mode=stat.S_IFREG | 0o755, filename=b'/display-only/true', filename_truncated=False,
        schema_version=SCHEMA, argv=b'/bin/true\0', argv_status='complete', argv_bytes_total=10)
    terminal = TrustedSuccessfulExecTerminal(producer_instance_id='producer-1',
        status=TrustedSuccessfulExecStatus.STOPPED, kernel_events_observed=1,
        ring_events_submitted=1, ring_reservation_failures=0, identity_read_failures=0,
        userspace_events_received=1, observations_written=1, abi_records_rejected=0,
        userspace_write_failures=0, runtime_failures=0, error_code=None, schema_version=SCHEMA)
    handle = dict(pid=123, old_tid=124, stop_observed_boot_ns=110, resume_boot_ns=130,
        file_mode=stat.S_IFREG | 0o755, filename_display='/different/display/path',
        task={'Tgid': 123, 'Uid': [1000] * 4, 'TracerPid': 2},
        identity=dict(device_major=0, device_minor=60, inode=999, file_size=25,
                      ctime_ns=50, executable_sha256='a' * 64))
    row = dict(traced=True, errors=[], timed_out=False, root_exit_code=0,
        cleanup_complete=True, outstanding_tasks=[], exec_stops=1, handle_count=1,
        capture_start_boot_ns=80, capture_finished_boot_ns=300, tracer_pid=2, target_uid=1000,
        cgroup=context.target_cgroup_path, observations=[handle], stdout_sha256='a' * 64, stderr_sha256='b' * 64)
    return context, [observation], terminal, row


def wire(context, observations, terminal):
    return encode_trusted_successful_exec_stream((context, *observations, terminal))


def test_separate_filesystem_and_nonleader_exec_join_without_path_or_digest_guessing():
    c, obs, t, row = sources()
    result = compare_native_witness(wire(c, obs, t), row, expected_context=asdict(c), collector_rc=0)
    assert result['native_exec_count'] == result['matched_exec_count'] == 1
    assert result['independent_success_identity_match'] is True
    assert result['matches'][0]['native_sequence'] == 1
    assert result['container_image_binding_established'] is False
    assert result['digest_independently_remeasured'] is False
    assert result['full_workflow_qualified'] is False


@pytest.mark.parametrize('field,value', [('old_pid', 123), ('tgid', 125), ('device_minor', 61),
    ('inode', 1000), ('file_size', 26), ('ctime_ns', 51), ('file_mode', stat.S_IFREG | 0o644),
    ('cgroup_id', 100), ('boot_ns', 79), ('boot_ns', 111)])
def test_same_name_cannot_hide_file_task_scope_or_stop_interval_disagreement(field, value):
    c, obs, t, row = sources()
    changes = {field: value}
    if field == 'tgid':
        changes['exec_pid'] = value
    obs[0] = replace(obs[0], **changes)
    with pytest.raises(ValueError):
        compare_native_witness(wire(c, obs, t), row, expected_context=asdict(c), collector_rc=0)


def test_repeated_identical_executions_require_one_witness_in_each_stopped_interval():
    c, obs, t, row = sources()
    obs.append(replace(obs[0], sequence=2, boot_ns=200))
    t = replace(t, kernel_events_observed=2, ring_events_submitted=2,
                userspace_events_received=2, observations_written=2)
    row['observations'].append(dict(deepcopy(row['observations'][0]), stop_observed_boot_ns=210, resume_boot_ns=230))
    row.update(exec_stops=2, handle_count=2)
    result = compare_native_witness(wire(c, obs, t), row, expected_context=asdict(c), collector_rc=0)
    assert [item['native_sequence'] for item in result['matches']] == [1, 2]
    # Two identical witnesses before the first stop must not be arbitrarily paired.
    obs[1] = replace(obs[1], boot_ns=105)
    with pytest.raises(ValueError):
        compare_native_witness(wire(c, obs, t), row, expected_context=asdict(c), collector_rc=0)


@pytest.mark.parametrize('field,value', [('source_host', 'other'), ('run_id', 'other'),
    ('producer_instance_id', 'other'), ('target_cgroup_id', 100), ('scope_match', 'target_and_descendants'),
    ('boot_id', '22222222-2222-4222-8222-222222222222')])
def test_valid_foreign_stream_cannot_join_by_path_or_counts(field, value):
    c, obs, t, row = sources()
    expected = asdict(c)
    c = replace(c, **{field: value})
    if field == 'producer_instance_id':
        obs = [replace(item, producer_instance_id=value) for item in obs]
        t = replace(t, producer_instance_id=value)
    with pytest.raises(ValueError):
        compare_native_witness(wire(c, obs, t), row, expected_context=expected, collector_rc=0)


def test_clean_resealed_stream_with_omitted_or_extra_events_is_rejected():
    c, obs, t, row = sources()
    empty = replace(t, kernel_events_observed=0, ring_events_submitted=0,
                    userspace_events_received=0, observations_written=0)
    with pytest.raises(ValueError):
        compare_native_witness(wire(c, [], empty), row, expected_context=asdict(c), collector_rc=0)
    extra = replace(t, kernel_events_observed=2, ring_events_submitted=2,
                    userspace_events_received=2, observations_written=2)
    obs.append(replace(obs[0], sequence=2, boot_ns=200, tgid=999, exec_pid=999, old_pid=999))
    with pytest.raises(ValueError):
        compare_native_witness(wire(c, obs, extra), row, expected_context=asdict(c), collector_rc=0)


def test_loss_or_bad_exit_cannot_be_excused_by_matching_visible_records():
    c, obs, t, row = sources()
    failed = replace(t, status=TrustedSuccessfulExecStatus.FAILED, kernel_events_observed=2,
                     ring_reservation_failures=1, error_code='ring-loss')
    with pytest.raises(ValueError):
        compare_native_witness(wire(c, obs, failed), row, expected_context=asdict(c), collector_rc=0)
    with pytest.raises(ValueError):
        compare_native_witness(wire(c, obs, t), row, expected_context=asdict(c), collector_rc=5)


def test_untraced_baseline_gets_a_clean_inventory_but_no_handle_binding():
    c, obs, t, row = sources()
    row.update(traced=False, observations=[], exec_stops=0, handle_count=0)
    result = compare_native_witness(wire(c, obs, t), row, expected_context=asdict(c), collector_rc=0)
    assert result['native_exec_count'] == 1
    assert result['matched_exec_count'] == 0
    assert result['independent_success_identity_match'] is False


@pytest.mark.parametrize('changes', [dict(errors=['lost stop']), dict(cleanup_complete=False),
    dict(timed_out=True), dict(handle_count=0), dict(root_exit_code=125)])
def test_native_success_cannot_repair_a_failed_tracer(changes):
    c, obs, t, row = sources()
    row.update(changes)
    with pytest.raises(ValueError):
        compare_native_witness(wire(c, obs, t), row, expected_context=asdict(c), collector_rc=0)


def _package(tmp_path):
    report = dict(schema_version='ambit.executable-exec-stop-diagnostic/v0.2', errors=[], cases={},
                  source_host='node', boot_id='11111111-1111-4111-8111-111111111111')
    for index, label in enumerate(('host', 'apptainer')):
        rows = {}
        for offset, phase in enumerate(('baseline', 'traced')):
            c, obs, t, row = sources()
            token = f'producer-{index}-{offset}'
            path = '/sys/fs/cgroup/' + token
            c = replace(c, producer_instance_id=token, run_id=token, target_cgroup_path=path)
            obs = [replace(item, producer_instance_id=token) for item in obs]
            t = replace(t, producer_instance_id=token)
            row['cgroup'] = path
            row['stdout_sha256'] = row['stderr_sha256'] = hashlib.sha256(b'').hexdigest()
            if phase == 'baseline':
                row.update(traced=False, observations=[], exec_stops=0, handle_count=0)
            payload = wire(c, obs, t)
            row['witness'] = dict(errors=[], collector_exit_code=0, worker_exit_code=0,
                collector_stopped=True, expected_context=asdict(c),
                comparison=compare_native_witness(payload, row, expected_context=asdict(c), collector_rc=0))
            cell = tmp_path / (label + '-' + phase)
            (cell / 'native').mkdir(parents=True)
            (cell / 'subject').mkdir()
            (cell / 'subject' / 'stdout.raw').write_bytes(b'')
            (cell / 'subject' / 'stderr.raw').write_bytes(b'')
            (cell / 'native' / 'successful-exec.jsonl').write_bytes(payload)
            subject = {key: value for key, value in row.items() if key != 'witness'}
            (cell / 'subject' / 'report.json').write_text(json.dumps(subject))
            (cell / 'report.json').write_text(json.dumps(row))
            rows[phase] = row
        report['cases'][label] = dict(**rows, **summarize_witnessed_pair(rows['baseline'], rows['traced']))
    (tmp_path / 'report.json').write_text(json.dumps(report))
    return _seal(tmp_path), report


def _seal(path):
    data = ''.join(hashlib.sha256(item.read_bytes()).hexdigest() + '  ' + item.relative_to(path).as_posix() + '\n'
                   for item in sorted(path.rglob('*')) if item.is_file() and item.name != 'SHA256SUMS').encode()
    (path / 'SHA256SUMS').write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def test_replay_recomputes_native_comparisons_without_writing(tmp_path):
    pin, _ = _package(tmp_path)
    before = {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in tmp_path.rglob('*') if p.is_file()}
    result = replay_witness_report(tmp_path, pin)
    assert result['independent_success_identity_match'] is True
    assert result['full_workflow_qualified'] is False
    assert before == {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in tmp_path.rglob('*') if p.is_file()}


def test_cli_replays_retained_sources_and_refuses_a_wrong_manifest_pin(tmp_path, capsys):
    from src.ambit.executable_exec_stop_diagnostic import main
    pin, _ = _package(tmp_path)
    assert main(['verify', str(tmp_path), '--manifest-sha256', pin]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result['verification'] == 'diagnostic-native-witness-replay'
    assert result['mechanism_feasible'] is None
    assert main(['verify', str(tmp_path), '--manifest-sha256', '0' * 64]) == 2
    assert json.loads(capsys.readouterr().out)['verification'] == 'diagnostic-replay-failed'


def test_good_traced_match_cannot_hide_a_bad_or_different_baseline(tmp_path):
    _, report = _package(tmp_path)
    pair = report['cases']['apptainer']
    baseline, traced = pair['baseline'], pair['traced']
    baseline['witness']['comparison']['native_exec_count'] += 1
    result = summarize_witnessed_pair(baseline, traced)
    assert result['independent_success_identity_match'] is True
    assert result['same_native_exec_count'] is False
    assert result['assessment'] == 'inconclusive'
    baseline['witness']['errors'].append('collector exited early')
    assert summarize_witnessed_pair(baseline, traced)['assessment'] == 'inconclusive'


def test_resealed_derived_match_substitution_is_not_accepted(tmp_path):
    _, report = _package(tmp_path)
    report['cases']['apptainer']['independent_success_identity_match'] = False
    (tmp_path / 'report.json').write_text(json.dumps(report))
    pin = _seal(tmp_path)
    with pytest.raises(ValueError, match='summary'):
        replay_witness_report(tmp_path, pin)


def test_resealed_subject_output_is_checked_against_the_actual_retained_bytes(tmp_path):
    _package(tmp_path)
    (tmp_path / 'apptainer-traced' / 'subject' / 'stderr.raw').write_bytes(b'changed behavior\n')
    with pytest.raises(ValueError, match='subject output'):
        replay_witness_report(tmp_path, _seal(tmp_path))


def test_resealed_top_level_host_cannot_claim_foreign_native_evidence(tmp_path):
    _, report = _package(tmp_path)
    report['source_host'] = 'foreign'
    (tmp_path / 'report.json').write_text(json.dumps(report))
    with pytest.raises(ValueError, match='host or boot'):
        replay_witness_report(tmp_path, _seal(tmp_path))


def test_replay_rejects_uncovered_files_and_manifest_path_traversal(tmp_path):
    pin, _ = _package(tmp_path)
    (tmp_path / 'uncovered.json').write_text('{}')
    with pytest.raises(ValueError, match='inventory'):
        replay_witness_report(tmp_path, pin)
    manifest = (tmp_path / 'SHA256SUMS').read_bytes() + (('a' * 64) + '  ../outside\n').encode()
    (tmp_path / 'SHA256SUMS').write_bytes(manifest)
    with pytest.raises(ValueError, match='path'):
        replay_witness_report(tmp_path, hashlib.sha256(manifest).hexdigest())
