"""Pressure-probe contracts and actual portable diagnostic load execution."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest


SOURCE = Path(__file__).resolve().parents[2] / 'deploy/ansible/files/observer_ingestion_pressure_v01.py'
spec = importlib.util.spec_from_file_location('ingestion_pressure_probe', SOURCE)
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


def test_candidate_selection_is_pinned_and_does_not_mutate_installed_profile(tmp_path):
    import hashlib
    path = tmp_path / 'candidate'
    path.write_bytes(b'executable candidate bytes')
    path.chmod(0o500)
    pin = hashlib.sha256(path.read_bytes()).hexdigest()
    original = {'filesystem_collector': '/installed/collector',
                'filesystem_collector_sha256': 'a' * 64, 'filesystem_bpf': '/installed/bpf'}
    candidate = {'path': str(path), 'sha256': pin}
    selected = probe.candidate_profile(original, candidate, os.getuid())
    assert selected['filesystem_collector'] == str(path)
    assert selected['filesystem_collector_sha256'] == pin
    assert selected['filesystem_bpf'] == original['filesystem_bpf']
    assert original['filesystem_collector'] == '/installed/collector'
    with pytest.raises(ValueError, match='pin'):
        probe.candidate_profile(original, dict(candidate, sha256='0' * 64), os.getuid())
    path.chmod(0o400)
    with pytest.raises(ValueError, match='executable'):
        probe.candidate_profile(original, candidate, os.getuid())


@pytest.mark.parametrize('candidate', [None, {}, {'path': '/a/../b', 'sha256': 'a'*64},
    {'path': '/a', 'sha256': 'wrong'}, {'path': 'relative', 'sha256': 'a'*64}])
def test_candidate_request_refuses_ambiguous_paths_or_missing_pins(candidate):
    with pytest.raises(ValueError, match='candidate'):
        probe.validate_request(dict(probe_id='obs-pressure-fixture', output_parent='/local',
            archive_parent='/archive', profile={}, collector_candidate=candidate))


@pytest.mark.parametrize('parents', [('/', '/archive'), ('/local', '/local/archive'),
    ('/archive/local', '/archive'), ('/local/../elsewhere', '/archive')])
def test_probe_refuses_ambiguous_or_overlapping_storage_before_native_work(parents):
    with pytest.raises(ValueError):
        probe.validate_request(dict(probe_id='obs-pressure-fixture',
            output_parent=parents[0], archive_parent=parents[1], profile={}))


def test_probe_preserves_loss_and_never_promotes_diagnostic_to_measurement():
    cases = [dict(case=name, native_terminal={'ring_reservation_failures': index})
        for index, name in enumerate(probe.CASES)]
    result = probe.summarize(cases)
    assert [case['native_terminal']['ring_reservation_failures'] for case in result['cases']] == [0, 1, 2, 3]
    assert result['schema_version'] == 'ambit.observer-ingestion-pressure/v0.2'
    assert probe.CASES == ('direct-file', 'segmented', 'segmented-deferred-delivery',
                           'segmented-ledger-contention')
    assert result['scientific_measurement'] is False
    assert result['full_workflow_qualified'] is False
    assert result['original_capture_loss_cause_established'] is False
    assert result['workflow_jobs_submitted'] == 0
    with pytest.raises(ValueError, match='incomplete or reordered'):
        probe.summarize(cases[::-1])


def test_filesystem_scope_comparison_uses_fixed_balanced_order_and_no_other_tuning():
    value = dict(probe_id='obs-pressure-fs-scope-test', output_parent='/local',
                 archive_parent='/archive', profile={}, filesystem_scope_comparison=True)
    probe.validate_request(value)
    assert probe.SCOPE_COMPARISON == ('root', 'narrow', 'narrow', 'root')
    with pytest.raises(ValueError, match='only the filesystem capture scope'):
        probe.validate_request(dict(value, delivery_priority_comparison=True))


@pytest.mark.parametrize('selection', [False, 0, 1, 'yes', None])
def test_native_handoff_requires_an_explicit_true_selection_and_candidate(selection):
    value = dict(probe_id='obs-pressure-fixture', output_parent='/local',
        archive_parent='/archive', profile={}, native_handoff_candidate=selection)
    with pytest.raises(ValueError, match='native handoff'):
        probe.validate_request(value)
    value['native_handoff_candidate'] = True
    with pytest.raises(ValueError, match='native handoff'):
        probe.validate_request(value)


def test_native_handoff_metadata_preserves_overflow_and_partial_prefix():
    value = dict(schema_version='ambit.filesystem-async-output/v0.1', capacity_bytes=11010048,
        accepted_bytes=1344, written_bytes=685, maximum_queued_bytes=1344,
        overflow_failures=1, write_failed=1, shutdown_timeouts=0,
        poll_wait_calls=2, poll_wait_nanoseconds=10000, poll_clock_errors=0,
        shutdown_milliseconds=5000, memory_bytes_are_durable=False)
    raw = ('AMBIT_FILESYSTEM_ASYNC_OUTPUT_V01 ' + json.dumps(value) + '\n').encode()
    assert probe.decode_async_output(raw)['counters'] == value
    assert probe.decode_async_output(b'')['available'] is False
    with pytest.raises(ValueError, match='async output'):
        probe.decode_async_output(raw + raw)
    invalid = dict(value, written_bytes=1345)
    with pytest.raises(ValueError, match='async output'):
        probe.decode_async_output(('AMBIT_FILESYSTEM_ASYNC_OUTPUT_V01 ' + json.dumps(invalid)).encode())


def test_real_load_attempts_only_its_declared_file_after_own_scope_registration(tmp_path):
    # A regular-file stand-in checks worker bootstrap, not real cgroup isolation.
    (tmp_path / 'cgroup.procs').write_text('')
    target = tmp_path / 'fixture'
    target.write_bytes(b'fixed bytes')
    result = subprocess.run([sys.executable, '-I', '-S', '-c', probe.WORKER,
        str(tmp_path), str(target), '64'], capture_output=True, timeout=5)
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report['opens'] == 64 and report['elapsed_nanoseconds'] > 0
    assert report['process_cpu_nanoseconds'] > 0
    assert (tmp_path / 'cgroup.procs').read_text() == str(report['pid'])
    assert target.read_bytes() == b'fixed bytes'


def test_load_fails_before_opening_if_scope_registration_is_unavailable(tmp_path):
    target = tmp_path / 'fixture'
    target.write_bytes(b'fixed bytes')
    result = subprocess.run([sys.executable, '-I', '-S', '-c', probe.WORKER,
        str(tmp_path / 'absent-cgroup'), str(target), '64'], capture_output=True, timeout=5)
    assert result.returncode != 0 and not result.stdout
    assert target.read_bytes() == b'fixed bytes'


def test_closed_case_manifest_binds_original_raw_bytes_and_refuses_reseal(tmp_path):
    import hashlib
    (tmp_path / 'raw').write_bytes(b'\x00\xff\x00')
    (tmp_path / 'metadata').write_text('retained diagnostic\n')
    pin = probe.seal_case(tmp_path)
    manifest = (tmp_path / 'SHA256SUMS').read_bytes()
    assert hashlib.sha256(manifest).hexdigest() == pin
    for line in manifest.decode().splitlines():
        digest, name = line.split('  ', 1)
        assert hashlib.sha256((tmp_path / name).read_bytes()).hexdigest() == digest
        assert (tmp_path / name).stat().st_mode & 0o777 == 0o400
    with pytest.raises(FileExistsError):
        probe.seal_case(tmp_path)


@pytest.mark.parametrize('response,expected_error', [
    ('printf "ambit-cgroup-id-v0.1 7341\\n"', False),
    ('printf "7341\\n"', True),
    ('printf "ambit-cgroup-id-v0.1 7341\\n"; printf "warning\\n" >&2', True),
    ('exit 2', True),
])
def test_pressure_owner_uses_real_cgroup_probe_cli_and_refuses_bad_identity(tmp_path, response, expected_error):
    import shlex
    from src.ambit.filesystem_channel_runtime import FilesystemChannelRuntimeError
    target = tmp_path / 'private group'
    executable = tmp_path / 'probe'
    executable.write_text('#!/bin/sh\n'
        '[ "$#" -eq 2 ] || exit 2\n'
        '[ "$1" = "--cgroup" ] || exit 2\n'
        '[ "$2" = ' + shlex.quote(str(target)) + ' ] || exit 2\n' + response + '\n')
    executable.chmod(0o500)
    if expected_error:
        with pytest.raises(FilesystemChannelRuntimeError):
            probe.read_cgroup_identity(executable, target)
    else:
        assert probe.read_cgroup_identity(executable, target) == 7341


def test_owned_cpu_parser_handles_parentheses_in_command_and_checks_pid():
    fields = ['R'] + ['0'] * 49
    fields[11], fields[12], fields[19] = '7', '5', '123456'
    text = '321 (helper ) with spaces) ' + ' '.join(fields)
    assert probe.parse_cpu_stat(text, 321) == dict(pid=321, user_ticks=7,
        system_ticks=5, started_ticks=123456)
    with pytest.raises(ValueError):
        probe.parse_cpu_stat(text, 322)
    with pytest.raises(ValueError):
        probe.parse_cpu_stat('321 (helper) R 0', 321)
    fields[11] = '-1'
    with pytest.raises(ValueError):
        probe.parse_cpu_stat('321 (helper) ' + ' '.join(fields), 321)


def test_owned_usage_delta_refuses_reused_identity_or_backwards_counters():
    before = dict(available=True, pid=321, started_ticks=100,
        user_ticks=4, system_ticks=2, io={'syscw': 10, 'wchar': 80})
    after = dict(before, user_ticks=7, system_ticks=4, io={'syscw': 12, 'wchar': 96})
    result = probe.usage_delta(before, after, 100)
    assert result['cpu_nanoseconds'] == 50000000
    assert result['io'] == {'syscw': 2, 'wchar': 16}
    with pytest.raises(ValueError):
        probe.usage_delta(before, dict(after, started_ticks=101), 100)
    with pytest.raises(ValueError):
        probe.usage_delta(before, dict(after, user_ticks=3), 100)
    assert probe.usage_delta(before, {'available': False}, 100)['available'] is False


def test_process_scheduler_counters_do_not_depend_on_auxiliary_stats_switch(tmp_path):
    process = tmp_path / 'owned-process'
    process.mkdir()
    setting = tmp_path / 'sched_schedstats'
    setting.write_text('0\n')
    (process / 'schedstat').write_text('100 200 3\n')
    disabled = probe.scheduler_snapshot(process, setting)
    assert disabled['available'] is True
    assert disabled['auxiliary_schedstats_enabled'] is False
    assert disabled['raw_counters']['runnable_wait_nanoseconds'] == 200
    setting.write_text('1\n')
    enabled = probe.scheduler_snapshot(process, setting)
    assert enabled['available'] is True
    later = {**enabled, 'raw_counters': {'running_nanoseconds': 150,
        'runnable_wait_nanoseconds': 270, 'timeslices': 5}}
    assert probe.scheduler_delta(enabled, later)['runnable_wait_nanoseconds'] == 70
    assert probe.scheduler_delta(disabled, later)['runnable_wait_nanoseconds'] == 70
    # Original012's conservative availability label must not erase raw counters.
    assert probe.scheduler_delta(dict(disabled, available=False), later)['runnable_wait_nanoseconds'] == 70
    assert probe.scheduler_delta({'available': False}, later)['available'] is False
    zero = {**enabled, 'raw_counters': dict(running_nanoseconds=0, runnable_wait_nanoseconds=0, timeslices=0)}
    assert probe.scheduler_delta(zero, zero)['available'] is False
    setting.unlink()
    assert probe.scheduler_snapshot(process, setting)['available'] is True
    (process / 'schedstat').unlink()
    assert probe.scheduler_snapshot(process, setting)['available'] is False
    with pytest.raises(ValueError, match='backwards'):
        probe.scheduler_delta(later, enabled)


def test_write_timing_decoder_keeps_absence_and_clock_failure_explicit():
    assert probe.decode_write_timing(b'')['available'] is False
    timing = dict(schema_version='ambit.filesystem-write-timing/v0.1', write_calls=2,
        clock_resolution_available=True, wall_clock_resolution_nanoseconds=1,
        cpu_clock_resolution_nanoseconds=1, resolution_limited_calls=0,
        timed_calls=2, clock_errors=0, completed_bytes=1344, wall_nanoseconds=100,
        cpu_nanoseconds=20, maximum_write_wall_nanoseconds=60,
        cpu_nanoseconds_of_longest_write=10, calls_over_one_millisecond=0,
        scope='all-native-record-output-write-calls', timing_may_perturb_scheduling=True)
    raw = lambda value: b'AMBIT_FILESYSTEM_WRITE_TIMING_V01 ' + json.dumps(value).encode() + b'\n'
    decoded = probe.decode_write_timing(raw(timing))
    assert decoded['available'] is True
    assert decoded['counters']['wall_nanoseconds'] == 100
    assert probe.decode_write_timing(raw(dict(timing, clock_errors=1, timed_calls=1)))['available'] is False
    with pytest.raises(ValueError, match='multiple'):
        probe.decode_write_timing(raw(timing) * 2)
    with pytest.raises(ValueError, match='timing'):
        probe.decode_write_timing(raw(dict(timing, cpu_nanoseconds=-1)))
    limited = dict(timing, wall_nanoseconds=20, cpu_nanoseconds=21,
        maximum_write_wall_nanoseconds=10, cpu_nanoseconds_of_longest_write=11,
        resolution_limited_calls=1)
    decoded = probe.decode_write_timing(raw(limited))
    assert decoded['available'] is True
    assert decoded['counters']['cpu_nanoseconds'] == 21  # Preserve raw precision, no clamping.
    assert decoded['counters']['resolution_limited_calls'] == 1
    with pytest.raises(ValueError, match='timing'):
        probe.decode_write_timing(raw(dict(limited, cpu_nanoseconds=100)))
