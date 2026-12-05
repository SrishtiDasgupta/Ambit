"""Operator policy and real six-pipe capture wiring; no native visibility claims."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys

import pytest

from src.ambit.observer_capture_storage import decode_recording_policy, decode_filesystem_queue_health
from src.ambit.slurm_observer_capture import decode_capture_profile
from src.ambit.slurm_observer_release import ARTIFACTS, build_release, stage_release, verify_release
from tests.ambit.test_slurm_observer_continuous_capture import continuous_profile, executable_sources
from tests.ambit.test_slurm_observer_capture import profile, run_fixture_capture


def policy():
    return dict(schema_version='ambit.observer-recording-policy/v0.1',
        cpu_affinity=sorted(os.sched_getaffinity(0)) if sys.platform == 'linux' else [0],
        filesystem_output_mode='native-async-v0.1', filesystem_prefetch_bytes=0)


def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(',', ':')) + '\n').encode()


def queue():
    return dict(schema_version='ambit.filesystem-async-output/v0.1', capacity_bytes=16777216,
        accepted_bytes=43008, written_bytes=43008, maximum_queued_bytes=43008,
        overflow_failures=0, write_failed=0, shutdown_timeouts=0, poll_clock_errors=0,
        poll_wait_calls=1, poll_wait_nanoseconds=10, shutdown_milliseconds=5000,
        memory_bytes_are_durable=False)


@pytest.mark.parametrize('change', ['unknown', 'boolean-cpu', 'duplicate-cpu', 'unordered-cpus',
                                   'bad-mode', 'double-buffer', 'missing'])
def test_operator_policy_refuses_ambiguous_cpu_and_buffer_choices(change):
    value = policy()
    if change == 'unknown': value['workflow_id'] = 'task-controlled'
    elif change == 'boolean-cpu': value['cpu_affinity'] = [True]
    elif change == 'duplicate-cpu': value['cpu_affinity'] = [0, 0]
    elif change == 'unordered-cpus': value['cpu_affinity'] = [1, 0]
    elif change == 'bad-mode': value['filesystem_output_mode'] = 'guess-from-executable-name'
    elif change == 'double-buffer': value['filesystem_prefetch_bytes'] = 16777216
    else: del value['cpu_affinity']
    with pytest.raises(ValueError, match='recording policy'):
        decode_recording_policy(value)


def test_policy_is_opt_in_and_changes_release_identity(tmp_path):
    pins = {role: hashlib.sha256(role.encode()).hexdigest() for role in ARTIFACTS}
    storage = continuous_profile(tmp_path)['storage']
    old = build_release(pins, storage_policy=storage)
    assert 'recording_policy' not in old['capture_profile']
    selected = build_release(pins, storage_policy=storage, recording_policy=policy())
    assert selected['release_id'] != old['release_id']
    assert selected['capture_profile']['recording_policy'] == policy()
    assert decode_capture_profile(canonical(selected['capture_profile'])) == selected['capture_profile']
    (tmp_path / 'legacy').mkdir()
    legacy = profile(tmp_path / 'legacy')
    legacy['recording_policy'] = policy()
    with pytest.raises(ValueError): decode_capture_profile(canonical(legacy))
    with pytest.raises(ValueError, match='continuous'):
        build_release(pins, recording_policy=policy())


def test_session_cpu_setting_is_bound_to_operator_policy():
    source = Path(__file__).resolve().parents[2] / 'deploy/ansible/files/slurm_observer_session_v01.py'
    spec = importlib.util.spec_from_file_location('recording_session_policy', source)
    driver = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(driver)
    pins = {role: hashlib.sha256(role.encode()).hexdigest() for role in ARTIFACTS}
    storage = dict(spool='/var/lib/ambit/private-spool', archive='/nfshome/private-archive',
        workers=2, segment_bytes=4096, segment_seconds=1, minimum_free_bytes=0,
        delivery_grace_seconds=5, worker_stop_seconds=2)
    old = driver.session_plan('obs-live-policy-old', build_release(pins, storage_policy=storage))
    selected_policy = dict(policy(), cpu_affinity=[2, 3])
    selected = driver.session_plan('obs-live-policy-new',
        build_release(pins, storage_policy=storage, recording_policy=selected_policy))
    assert all('CPUAffinity=' not in unit for unit in old['units'].values())
    assert all('\nCPUAffinity=2 3\n' in unit for unit in selected['units'].values())


def test_recording_policy_survives_real_staging_and_manifest_replay(tmp_path):
    from tests.ambit.test_slurm_observer_release import inputs
    incoming, parent, pins = inputs(tmp_path)
    storage = dict(spool='/var/lib/ambit/private-spool', archive='/nfshome/private-archive',
        workers=2, segment_bytes=4096, segment_seconds=1, minimum_free_bytes=0,
        delivery_grace_seconds=5, worker_stop_seconds=2)
    release = stage_release(incoming, parent, pins, trusted_uid=os.geteuid(),
        storage_policy=storage, recording_policy=policy())
    assert verify_release(parent / release['release_id'], trusted_uid=os.geteuid()) == release
    assert release['capture_profile']['recording_policy'] == policy()
    assert release['activation'] == 'disabled'


def test_native_queue_health_retains_failure_instead_of_promoting_to_clean():
    good = b'AMBIT_FILESYSTEM_ASYNC_OUTPUT_V01 ' + canonical(queue())
    assert decode_filesystem_queue_health(good, events_written=64)['clean'] is True
    bad = dict(queue(), overflow_failures=1)
    result = decode_filesystem_queue_health(b'AMBIT_FILESYSTEM_ASYNC_OUTPUT_V01 ' + canonical(bad), events_written=64)
    assert result['clean'] is False and result['counters']['overflow_failures'] == 1
    for payload in (b'', good + good):
        with pytest.raises(ValueError): decode_filesystem_queue_health(payload, events_written=64)
    with pytest.raises(ValueError): decode_filesystem_queue_health(good, events_written=63)


@pytest.mark.parametrize('health_mode', ['clean', 'overflow', 'missing', 'wrong-mode'])
def test_actual_capture_uses_zero_filesystem_prefetch_and_retains_queue_stdout(tmp_path, health_mode):
    value = executable_sources(tmp_path)
    value['recording_policy'] = policy()
    if health_mode == 'wrong-mode':
        value['recording_policy'].update(filesystem_output_mode='synchronous-v0.1', filesystem_prefetch_bytes=16777216)
    if health_mode != 'missing':
        counters = dict(queue(), overflow_failures=1 if health_mode == 'overflow' else 0)
        path = Path(value['filesystem_collector'])
        payload = path.read_bytes() + (
            '\nterminal.write_text(' + repr(json.dumps({'fixture_only': True, 'events_written': 64})) + ')\n'
            'print(' + repr('AMBIT_FILESYSTEM_ASYNC_OUTPUT_V01 ' + json.dumps(counters)) + ',flush=True)\n').encode()
        path.chmod(0o700)
        path.write_bytes(payload)
        path.chmod(0o500)
        value['filesystem_collector_sha256'] = hashlib.sha256(payload).hexdigest()
    output = tmp_path / 'selected-capture'
    ready = []
    report = run_fixture_capture(value, output, session_id='recording-policy-fixture',
        trusted_uid=os.geteuid(), on_ready=lambda binding: ready.append(binding),
        stop_requested=lambda: bool(ready))
    assert report['storage']['streams']['filesystem']['prefetch_capacity_bytes'] == (16777216 if health_mode == 'wrong-mode' else 0)
    assert report['storage']['streams']['process']['prefetch_capacity_bytes'] == 16777216
    assert report['storage']['streams']['filesystem']['records_written'] == 64
    assert (output / 'filesystem/collector.stdout').is_file()
    manifest = (output / 'SHA256SUMS').read_text()
    assert 'filesystem/collector.stdout' in manifest
    if health_mode in ('missing', 'wrong-mode'):
        assert report['capture_lifecycle_complete'] is False
        assert any('queue health' in row['detail'] for row in report['errors'])
    else:
        health = report['filesystem_output_health']
        assert health['clean'] is (health_mode == 'clean')
        assert report['capture_lifecycle_complete'] is (health_mode == 'clean')
        assert health['collector_stdout_sha256'] == hashlib.sha256((output / 'filesystem/collector.stdout').read_bytes()).hexdigest()
        if health_mode == 'clean':
            from src.ambit.observer_capture_replay import materialize_capture
            from src.ambit.observer_segment_storage import FilesystemArchive
            archive = FilesystemArchive(Path(value['storage']['archive']), trusted_uid=os.geteuid(), create=False)
            restored = tmp_path / 'restored-policy'
            materialize_capture(output, archive, restored,
                expected_manifest_sha256=hashlib.sha256((output / 'SHA256SUMS').read_bytes()).hexdigest(),
                trusted_uid=os.geteuid(), source_uid=os.geteuid())
            assert (restored / 'filesystem/filesystem.raw').read_bytes() == bytes(64 * 672)
            assert (restored / 'filesystem/collector.stdout').read_bytes() == (output / 'filesystem/collector.stdout').read_bytes()
            assert (restored / 'filesystem/collector-output-health.json').read_bytes() == (output / 'filesystem/collector-output-health.json').read_bytes()
            # Alter only a new copy of this synthetic fixture, reseal it and
            # require replay to recompute health from the retained native tag.
            import shutil
            tampered = tmp_path / 'tampered-fixture'
            shutil.copytree(output, tampered)
            changed = tampered / 'filesystem/collector-output-health.json'
            changed.chmod(0o600)
            altered = json.loads(changed.read_bytes())
            altered['clean'] = False
            changed.write_bytes(canonical(altered))
            changed.chmod(0o400)
            inventory = tampered / 'SHA256SUMS'
            names = [line.split('  ', 1)[1] for line in inventory.read_text().splitlines()]
            inventory.chmod(0o600)
            inventory.write_text(''.join(hashlib.sha256((tampered / name).read_bytes()).hexdigest()
                + '  ' + name + '\n' for name in names))
            inventory.chmod(0o400)
            with pytest.raises(ValueError, match='queue health replay disagrees'):
                materialize_capture(tampered, archive, tmp_path / 'unpublished-tamper',
                    expected_manifest_sha256=hashlib.sha256(inventory.read_bytes()).hexdigest(),
                    trusted_uid=os.geteuid(), source_uid=os.geteuid())
            assert not (tmp_path / 'unpublished-tamper').exists()
            assert json.loads((output / 'filesystem/collector-output-health.json').read_bytes())['clean'] is True
    assert report['measurement_complete'] is False


@pytest.mark.skipif(sys.platform != 'linux', reason='live CPU policy must fail before capture setup')
def test_wrong_live_cpu_allowance_fails_before_creating_output(tmp_path):
    value = executable_sources(tmp_path)
    value['recording_policy'] = dict(policy(), cpu_affinity=[max(os.sched_getaffinity(0)) + 1])
    with pytest.raises(ValueError, match='CPU allowance'):
        run_fixture_capture(value, tmp_path / 'never-created', session_id='wrong-cpu-policy',
            trusted_uid=os.geteuid())
    assert not (tmp_path / 'never-created').exists()


def test_synchronous_filesystem_clean_closure_without_async_queue_line(tmp_path):
    value = executable_sources(tmp_path)
    value['recording_policy'] = dict(policy(), filesystem_output_mode='synchronous-v0.1',
                                     filesystem_prefetch_bytes=16777216)
    ready = []
    result = run_fixture_capture(value, tmp_path / 'out', session_id='sync-policy-fixture',
        trusted_uid=os.geteuid(), on_ready=ready.append, stop_requested=lambda: bool(ready))
    assert (tmp_path / 'out/filesystem/collector.stdout').read_bytes() == b''
    assert result['capture_lifecycle_complete'], result['errors']


@pytest.mark.parametrize('ring', [64 << 20, 128 << 20])
def test_large_ring_queue_health_checks_declared_capacity_and_reports_overflow(ring):
    prefix = b'AMBIT_FILESYSTEM_ASYNC_OUTPUT_V01 '
    health = dict(queue(), capacity_bytes=64 << 20)
    assert decode_filesystem_queue_health(prefix + canonical(health), events_written=64, ring_bytes=ring)['clean']
    health['overflow_failures'] = 1
    assert not decode_filesystem_queue_health(prefix + canonical(health), events_written=64, ring_bytes=ring)['clean']
    with pytest.raises(ValueError):
        decode_filesystem_queue_health(prefix + canonical(queue()), events_written=64, ring_bytes=ring)
    with pytest.raises(ValueError):
        decode_filesystem_queue_health(prefix + canonical(health), events_written=64)
