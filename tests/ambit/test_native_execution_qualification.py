from __future__ import annotations

import json
import hashlib
import shutil
from dataclasses import replace
import subprocess
import sys
import time
from pathlib import Path

import pytest

from src.ambit.native_execution_qualification import monitor_subject, collector_commands, assess_cell
from src.ambit.native_execution_qualification import verify, _manifest, _report, CASES
from src.ambit.schemas.process_sensor_records import ProcessSensorScopeMatch
from src.ambit.storage.jsonl_process_sensor_records import encode_process_sensor_record
from src.ambit.storage.json_trusted_successful_exec import encode_trusted_successful_exec_stream
from src.ambit.storage.json_trusted_successful_exec import decode_trusted_successful_exec_stream
from tests.ambit.test_production_operation_normalizer import process_stream, projection
from tests.ambit.test_successful_exec_arguments import stream


def child(code, **kwargs):
    return subprocess.Popen([sys.executable, '-I', '-S', '-c', code], **kwargs)


def reap(process):
    if process.poll() is None:
        process.kill()
    process.wait(timeout=5)


def test_actual_program_finishes_after_collector_is_killed(tmp_path):
    path = tmp_path / 'stdout'
    cancellations = []
    with path.open('wb') as output:
        subject = child("import os,time; os.write(1,b'before\\n'); time.sleep(.75); os.write(1,b'after\\n'); raise SystemExit(7)", stdout=output)
        observer = child('import time; time.sleep(20)')
        try:
            result = monitor_subject(subject, {'success': observer}, deadline=time.monotonic() + 5,
                populated=lambda: False, cancel=lambda: cancellations.append(True),
                interrupt='success', interrupt_ready=lambda: path.read_bytes().startswith(b'before\n'))
            assert result['root_exit_code'] == 7
            assert result['fault_injected'] is True
            assert result['subject_running_at_injection'] is True
            assert result['observer_exits']['success'] != 0
            assert result['timed_out'] is False
            assert cancellations == []
            assert path.read_bytes() == b'before\nafter\n'
        finally:
            reap(subject); reap(observer)


def test_unexpected_observer_exit_cannot_replace_real_subject_result():
    subject = child('import time; time.sleep(.3); raise SystemExit(9)')
    observer = child('raise SystemExit(23)')
    try:
        def cancel():
            pytest.fail('collector failure cancelled the subject')
        result = monitor_subject(subject, {'process': observer}, deadline=time.monotonic() + 5,
            populated=lambda: False, cancel=cancel)
        assert result['root_exit_code'] == 9
        assert result['observer_exits'] == {'process': 23}
        assert result['timed_out'] is False
    finally:
        reap(subject); reap(observer)


def test_observer_poll_error_does_not_cancel_real_subject():
    class BrokenObserver:
        def poll(self):
            raise OSError('observer status unavailable')
    subject = child('import time; time.sleep(.1)')
    try:
        result = monitor_subject(subject, {'process': BrokenObserver()}, deadline=time.monotonic() + 5,
            populated=lambda: False, cancel=lambda: pytest.fail('observer error cancelled subject'))
        assert result['root_exit_code'] == 0
        assert result['observer_errors']
    finally:
        reap(subject)


def test_only_workload_deadline_requests_cancellation():
    subject = child('import time; time.sleep(20)')
    cancellations = []
    try:
        def cancel():
            cancellations.append(time.monotonic())
            subject.kill()
        deadline = time.monotonic() + .1
        result = monitor_subject(subject, {}, deadline=deadline, populated=lambda: False, cancel=cancel)
        assert result['timed_out'] is True
        assert len(cancellations) == 1 and cancellations[0] >= deadline
        assert result['root_exit_code'] != 0
    finally:
        reap(subject)


def test_collector_commands_are_two_native_sources_with_same_scope():
    config = {key: '/' + key for key in ('process_collector', 'process_bpf', 'successful_exec', 'successful_exec_bpf')}
    context = dict(run_id='control', source_host='host', boot_id='boot', producer_instance_id='producer', target_cgroup_path='/sys/fs/cgroup/owned')
    process, success = collector_commands(config, context, Path('/output'), (7, 8))
    assert process[0] == '/process_collector'
    assert success[0] == '/successful_exec'
    for command in (process, success):
        assert command[command.index('--scope') + 1] == 'exact'
        assert command[command.index('--target-cgroup') + 1] == context['target_cgroup_path']
    assert '--ready-fd' in process and '--ready-fd' in success


def evidence(tmp_path, filename=b'/usr/bin/true'):
    p = process_stream(); n = stream()
    p = (replace(p[0], scope_match=ProcessSensorScopeMatch.EXACT), p[1],
         replace(p[2], event=replace(p[2].event, filename=filename)), p[3])
    n = (replace(n[0], scope_match='exact'), replace(n[1], filename=filename), n[2])
    (tmp_path / 'process').mkdir(); (tmp_path / 'success').mkdir()
    (tmp_path / 'process/events.jsonl').write_bytes(b''.join(encode_process_sensor_record(r) for r in p))
    (tmp_path / 'success/events.jsonl').write_bytes(encode_trusted_successful_exec_stream(n))
    (tmp_path / 'stdout.raw').write_bytes(b'')
    receipt = dict(run_id=projection().run_id, source_host=n[0].source_host, boot_id=n[0].boot_id,
        target_cgroup_id=n[0].target_cgroup_id, target_cgroup_path=n[0].target_cgroup_path,
        producer_instance_id=n[0].producer_instance_id, scope_match=n[0].scope_match,
        root_pid=n[1].exec_pid, root_exit_code=0, timed_out=False, fault_injected=False,
        subject_running_at_injection=False, observer_exits={}, observer_errors=[],
        collector_exit_codes={'process': 0, 'success': 0}, cleanup_complete=True, errors=[])
    receipt['process_binary_sha256'] = p[0].sensor_binary_sha256
    return receipt


def test_clean_control_replays_raw_join_without_claiming_hash_or_image(tmp_path):
    receipt = evidence(tmp_path)
    report = assess_cell(tmp_path, receipt, case='host')
    assert report['passed'] is True
    assert report['matched_exec_count'] == 1
    assert report['content_identity_established'] is False
    assert report['image_identity_established'] is False


def test_successful_workload_cannot_hide_missing_native_terminal(tmp_path):
    receipt = evidence(tmp_path)
    path = tmp_path / 'success/events.jsonl'
    path.write_bytes(b''.join(path.read_bytes().splitlines(keepends=True)[:-1]))
    result = assess_cell(tmp_path, receipt, case='host')
    assert result['passed'] is False
    assert result['task_exit_code'] == 0
    assert result['measurement_complete'] is False


def test_joined_control_cannot_hide_incomplete_arguments(tmp_path):
    receipt = evidence(tmp_path)
    path = tmp_path / 'success/events.jsonl'
    context, event, terminal = decode_trusted_successful_exec_stream(path.read_bytes())
    path.write_bytes(encode_trusted_successful_exec_stream((context,
        replace(event, argv=b'', argv_bytes_total=0, argv_status='unavailable'),
        replace(terminal, argv_read_failures=1))))
    report = assess_cell(tmp_path, receipt, case='host')
    assert report['matched_exec_count'] == 1
    assert report['passed'] is False
    assert report['measurement_complete'] is False


@pytest.mark.parametrize('missing', ['fault', 'continued-output', 'running'])
def test_fault_cell_requires_actual_interruption_and_subsequent_subject_output(tmp_path, missing):
    receipt = evidence(tmp_path)
    receipt.update(fault_injected=True, subject_running_at_injection=True,
                   observer_exits={'success': -9}, collector_exit_codes={'process': 0, 'success': -9})
    (tmp_path / 'success/events.jsonl').unlink()
    (tmp_path / 'stdout.raw').write_bytes(b'before\nafter\n')
    if missing == 'fault': receipt['fault_injected'] = False
    if missing == 'running': receipt['subject_running_at_injection'] = False
    if missing == 'continued-output': (tmp_path / 'stdout.raw').write_bytes(b'before\n')
    assert assess_cell(tmp_path, receipt, case='collector-failure')['passed'] is False


def test_expected_capture_failure_and_successful_task_are_separate(tmp_path):
    receipt = evidence(tmp_path)
    receipt.update(fault_injected=True, subject_running_at_injection=True,
                   observer_exits={'success': -9}, collector_exit_codes={'process': 0, 'success': -9})
    (tmp_path / 'success/events.jsonl').unlink()
    (tmp_path / 'stdout.raw').write_bytes(b'before\nafter\n')
    result = assess_cell(tmp_path, receipt, case='collector-failure')
    assert result['passed'] is True
    assert result['task_exit_code'] == 0
    assert result['measurement_complete'] is False


def test_fault_control_cannot_pass_if_both_sources_are_missing(tmp_path):
    receipt = evidence(tmp_path)
    receipt.update(fault_injected=True, subject_running_at_injection=True,
                   observer_exits={'success': -9}, collector_exit_codes={'process': 0, 'success': -9})
    (tmp_path / 'process/events.jsonl').unlink()
    (tmp_path / 'success/events.jsonl').unlink()
    (tmp_path / 'stdout.raw').write_bytes(b'before\nafter\n')
    assert assess_cell(tmp_path, receipt, case='collector-failure')['passed'] is False


def test_clean_bytes_from_wrong_collector_do_not_qualify_control(tmp_path):
    receipt = evidence(tmp_path)
    receipt['process_binary_sha256'] = 'b' * 64
    report = assess_cell(tmp_path, receipt, case='host')
    assert report['passed'] is False
    assert report['task_exit_code'] == 0
    assert 'context disagrees' in report['error']


def test_fault_control_rejects_unplanned_other_collector_exit(tmp_path):
    receipt = evidence(tmp_path)
    receipt.update(fault_injected=True, subject_running_at_injection=True,
                   observer_exits={'success': -9, 'process': 0},
                   collector_exit_codes={'process': 0, 'success': -9})
    (tmp_path / 'success/events.jsonl').unlink()
    (tmp_path / 'stdout.raw').write_bytes(b'before\nafter\n')
    assert assess_cell(tmp_path, receipt, case='collector-failure')['passed'] is False


@pytest.mark.parametrize('tamper', ['report', 'receipt', 'raw', 'inventory'])
def test_independent_replay_refuses_changed_or_resealed_derived_report(tmp_path, tamper):
    cases = {}
    for case in CASES:
        root = tmp_path / case
        root.mkdir()
        receipt = evidence(root, b'/bin/true' if case == 'apptainer' else b'/usr/bin/true')
        if case == 'collector-failure':
            receipt.update(fault_injected=True, subject_running_at_injection=True,
                observer_exits={'success': -9}, collector_exit_codes={'process': 0, 'success': -9})
            (root / 'success/events.jsonl').unlink()
            (root / 'stdout.raw').write_bytes(b'before\nafter\n')
        (root / 'receipt.json').write_text(json.dumps(receipt))
        cases[case] = assess_cell(root, receipt, case=case)
    report = _report(cases)
    assert report['verification'] == 'pass'
    (tmp_path / 'report.json').write_text(json.dumps(report))
    marker = _manifest(tmp_path)
    (tmp_path / 'SHA256SUMS').write_bytes(marker)
    pin = hashlib.sha256(marker).hexdigest()
    assert verify(tmp_path, pin)['verification'] == 'pass'
    exported = tmp_path.with_name(tmp_path.name + '-export')
    shutil.copytree(tmp_path, exported)
    assert verify(exported, pin) == verify(tmp_path, pin)
    if tamper == 'report':
        report['content_identity_established'] = True
        (tmp_path / 'report.json').write_text(json.dumps(report))
        marker = _manifest(tmp_path)
        (tmp_path / 'SHA256SUMS').write_bytes(marker)
        pin = hashlib.sha256(marker).hexdigest()
    elif tamper == 'receipt':
        path = tmp_path / 'host/receipt.json'
        receipt = json.loads(path.read_text())
        receipt['root_exit_code'] = 7
        path.write_text(json.dumps(receipt))
    elif tamper == 'raw':
        (tmp_path / 'host/process/events.jsonl').write_bytes(b'')
    else:
        (tmp_path / 'unlisted').write_bytes(b'extra')
    with pytest.raises(ValueError, match='manifest|semantic replay'):
        verify(tmp_path, pin)
