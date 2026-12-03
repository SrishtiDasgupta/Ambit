"""Continuous profile compatibility; native platforms require separate gates."""
import json
import hashlib
import os
import subprocess
import sys
from pathlib import Path
from dataclasses import replace

import pytest

from src.ambit.slurm_observer_capture import decode_capture_profile
from tests.ambit.test_slurm_observer_capture import profile
from tests.ambit.test_slurm_observer_capture import run_fixture_capture
from tests.ambit.test_process_sensor_stream_writer_c import context
from src.ambit.schemas.process_sensor_records import ProcessSensorScopeMatch
from src.ambit.storage.jsonl_process_sensor_records import encode_process_sensor_record


def continuous_profile(tmp_path):
    value = profile(tmp_path)
    value['schema_version'] = 'ambit.slurm-observer-capture-profile/v0.4'
    del value['maximum_output_bytes']
    value['storage'] = dict(spool=str(tmp_path / 'spool'), archive=str(tmp_path / 'archive'),
        workers=2, segment_bytes=4096, segment_seconds=1, minimum_free_bytes=0,
        delivery_grace_seconds=5, worker_stop_seconds=2)
    return value


def decode(value):
    return decode_capture_profile((json.dumps(value, sort_keys=True, separators=(',', ':')) + '\n').encode())


def test_new_profile_selects_continuous_storage_without_session_byte_cap(tmp_path):
    value = continuous_profile(tmp_path)
    assert decode(value) == value
    assert 'maximum_output_bytes' not in value
    (tmp_path / 'legacy').mkdir()
    assert decode(profile(tmp_path / 'legacy'))['schema_version'].endswith('/v0.3')


@pytest.mark.parametrize('change', ['old-cap', 'unknown-key', 'same-tree', 'nested-tree', 'boolean-workers',
    'unsafe-path', 'nan-seconds', 'missing-storage'])
def test_continuous_profile_refuses_ambiguous_or_unsafe_storage(tmp_path, change):
    value = continuous_profile(tmp_path)
    if change == 'old-cap':
        value['maximum_output_bytes'] = 123
    elif change == 'unknown-key':
        value['storage']['guess-membership-from-job'] = True
    elif change == 'same-tree':
        value['storage']['archive'] = value['storage']['spool']
    elif change == 'nested-tree':
        value['storage']['archive'] = value['storage']['spool'] + '/archive'
    elif change == 'boolean-workers':
        value['storage']['workers'] = True
    elif change == 'unsafe-path':
        value['storage']['spool'] += '/../other'
    elif change == 'nan-seconds':
        value['storage']['segment_seconds'] = float('nan')
    else:
        del value['storage']
    with pytest.raises(ValueError):
        decode(value)


def executable_sources(tmp_path, *, process_mode='normal'):
    value = continuous_profile(tmp_path)
    value['readiness_timeout_seconds'] = 10
    value['stop_timeout_seconds'] = 5
    value['maximum_seconds'] = 5
    value['storage']['delivery_grace_seconds'] = 20
    boot = (Path('/proc/sys/kernel/random/boot_id').read_text().strip() if sys.platform == 'linux'
        else '11111111-1111-4111-8111-111111111111')
    native = replace(context(), node_name=os.uname().nodename, boot_id=boot,
        cluster_name=value['cluster_name'], collector_euid=os.geteuid(), target_cgroup_id=123,
        target_cgroup_path=value['capture_cgroup'], scope_match=ProcessSensorScopeMatch.TARGET_AND_DESCENDANTS)
    template = json.loads(encode_process_sensor_record(native))
    # These stand-ins exercise the real process/pipe/storage lifecycle. Their
    # non-context fixture records and terminal sidecars are NOT native evidence.
    program = r'''#!INTERPRETER
import hashlib,json,os,signal,sys,time
from pathlib import Path
a=sys.argv
data_fd=int(a[-1])
assert a[-2]=='--record-output-fd'
a=a[:-2]
channel=CHANNEL
stopped=False
def stop(*args):
    global stopped
    stopped=True
signal.signal(signal.SIGTERM,stop)
def send(payload):
    offset=0
    while offset<len(payload):
        offset+=os.write(data_fd,payload[offset:])
if channel in ('process','success'):
    ready_fd=int(a[a.index('--ready-fd')+1])
    terminal=None
    if channel=='process':
        first=TEMPLATE
        first['payload']['collector_pid']=os.getpid() + (1 if MODE=='foreign' else 0)
        first['payload']['sensor_binary_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    else:
        first=dict(schema_version='ambit.trusted-successful-exec/v0.2',record_kind='context',payload=dict(
            run_id=a[a.index('--run-id')+1],source_host=a[a.index('--source-host')+1],
            boot_id=a[a.index('--boot-id')+1],producer_instance_id=a[a.index('--producer-instance-id')+1],
            target_cgroup_path=a[a.index('--target-cgroup')+1],target_cgroup_id=123,scope_match='target_and_descendants'))
    send((json.dumps(first,sort_keys=True,separators=(',',':'))+'\n').encode())
    for _ in range(80): send(b'{"fixture-only":"not-native-event"}\n')
    token=b'ambit-process-collector-ready-v0.1\n' if channel=='process' else b'ready\n'
elif channel=='filesystem':
    ready_fd=int(a[9]); terminal=Path(a[8]); token=b'1'
    for _ in range(64): send(bytes(672))
else:
    ready_fd=int(a[-1]); terminal=Path(a[-2]); token=b'1'
    for _ in range(64): send(bytes(1184 if channel=='network-dns' else 352))
os.write(ready_fd,token); os.close(ready_fd)
while not stopped:
    if channel=='process' and MODE=='truncated-after-ready' and Path(TRIGGER).exists() and data_fd>=0:
        send(b'unfinished'); os.close(data_fd); data_fd=-1
    time.sleep(.005)
if terminal is not None: terminal.write_text('{"fixture_only":true}\n')
'''
    for channel, role in (('process', 'process_collector'), ('success', 'successful_exec_collector'),
            ('filesystem', 'filesystem_collector'), ('network-dns', 'network_dns_collector'),
            ('network-connect', 'network_connect_shutdown_collector'),
            ('network-transfer', 'network_lifecycle_transfer_collector')):
        payload = (program.replace('INTERPRETER', sys.executable).replace('CHANNEL', repr(channel))
            .replace('TEMPLATE', repr(template)).replace('MODE', repr(process_mode))
            .replace('TRIGGER', repr(str(tmp_path / 'trigger')))).encode()
        path = Path(value[role])
        path.chmod(0o700)
        path.write_bytes(payload)
        path.chmod(0o500)
        value[role + '_sha256'] = hashlib.sha256(payload).hexdigest()
    return decode(value)


def test_six_real_pipes_rotate_archive_and_close_without_legacy_raw_files(tmp_path):
    value = executable_sources(tmp_path)
    output = tmp_path / 'capture'
    ready_calls = []
    report = run_fixture_capture(value, output, session_id='continuous-fixture',
        trusted_uid=os.geteuid(), on_ready=lambda binding: ready_calls.append(binding),
        stop_requested=lambda: bool(ready_calls))
    assert len(ready_calls) == 1
    assert report['setup_ready'] is True and report['stop_reason'] == 'requested'
    assert report['errors'] == []
    assert report['schema_version'].endswith('/v0.4')
    assert report['capture_lifecycle_complete'] is True, report
    assert report['maximum_output_bytes'] is None and report['budget_exceeded'] is False
    assert report['measurement_complete'] is False
    assert report['source_semantic_verification'] == 'pending-independent-replay'
    checkpoint = json.loads((output / 'capture-ready.json').read_bytes())
    assert checkpoint['schema_version'] == 'ambit.slurm-observer-capture-ready/v0.1'
    assert checkpoint['binding_sha256'] == hashlib.sha256((output / 'binding.json').read_bytes()).hexdigest()
    assert checkpoint['capture_owner_pid'] == os.getpid()
    assert set(checkpoint['recording_readers']) == set(report['collector_exit_codes'])
    assert len(checkpoint['delivery_workers']) == value['storage']['workers']
    assert len(report['storage']['streams']) == 6
    assert len(report['storage']['archive_terminal_receipts']) == 6
    for channel, stream in report['storage']['streams'].items():
        assert stream['native_channel_clean'] is None
        assert stream['records_written'] == (81 if channel in ('process', 'success') else 64)
    assert not list(output.glob('*/events.raw'))
    assert not list(output.glob('*/events.jsonl'))
    assert not (output / 'filesystem/filesystem.raw').exists()
    assert (output / 'SHA256SUMS').is_file()


def test_failed_transfer_helper_prevents_complete_capture_even_if_survivor_drains(tmp_path):
    import signal
    value = executable_sources(tmp_path)
    output = tmp_path / 'capture'
    ready = []
    def kill_owned_helper(binding):
        snapshot = json.loads((output / 'capture-ready.json').read_bytes())
        os.kill(snapshot['delivery_workers'][0]['pid'], signal.SIGKILL)
        ready.append(binding)
    report = run_fixture_capture(value, output, session_id='delivery-failure', trusted_uid=os.geteuid(),
        on_ready=kill_owned_helper, stop_requested=lambda: bool(ready))
    assert report['setup_ready'] is True
    assert report['capture_lifecycle_complete'] is False
    assert any(item.get('phase') == 'delivery-worker-stop' for item in report['storage']['errors'])
    assert len(report['storage']['streams']) == 6
    assert (output / 'SHA256SUMS').is_file()


def test_capture_storage_waits_for_worker_recovery_before_returning(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    import time
    from src.ambit import observer_capture_storage as owners
    value = executable_sources(tmp_path)
    value['storage']['workers'] = 1
    destination = tmp_path / 'capture'
    destination.mkdir(mode=0o700)
    marker, release = tmp_path / 'initializing', tmp_path / 'release-worker'
    root = Path(__file__).resolve().parents[2]
    wrapper = r'''
import sys,time
from pathlib import Path
sys.path.insert(0,sys.argv.pop(1))
marker=Path(sys.argv.pop(1));release=Path(sys.argv.pop(1))
from src.ambit import observer_delivery_worker as worker
original=worker.SegmentStore.recover
def gated(store):
    marker.write_text('initializing')
    deadline=time.monotonic()+10
    while not release.exists():
        if time.monotonic()>deadline: raise TimeoutError('test recovery release missing')
        time.sleep(.01)
    return original(store)
worker.SegmentStore.recover=gated
raise SystemExit(worker.main(sys.argv[1:]))
'''
    monkeypatch.setattr(owners, 'module_command', lambda module: [sys.executable, '-I', '-S', '-c',
        wrapper, str(root), str(marker), str(release)])
    storage_owner = None
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(owners.CaptureStorage, value, destination, {}, trusted_uid=os.geteuid())
        try:
            deadline = time.monotonic() + 10
            while not marker.exists():
                if future.done():
                    storage_owner = future.result()
                    pytest.fail('capture storage returned before worker initialization')
                assert time.monotonic() < deadline, 'worker startup checkpoint timed out'
                time.sleep(.01)
            assert not future.done(), 'capture storage did not await worker recovery'
            release.write_text('continue')
            storage_owner = future.result(timeout=10)
            assert '--ready-fd' in storage_owner.worker_commands[0]
        finally:
            release.touch(exist_ok=True)
            if storage_owner is None:
                try:
                    storage_owner = future.result(timeout=12)
                except Exception:
                    pass
            if storage_owner is not None:
                report = storage_owner.finish()
                assert report['errors'] == []
                assert report['delivery_workers'] == [
                    {'returncode': 0, 'forced': False, 'shutdown_acknowledged': True}]


def test_stop_at_binding_checkpoint_preserves_data_without_claiming_readiness(tmp_path):
    value = executable_sources(tmp_path)
    output = tmp_path / 'capture'
    notifications = []
    # This is deliberately a stop during setup, not a readiness predicate.
    # The binding checkpoint precedes the owner's last stop/health checks.
    report = run_fixture_capture(value, output, session_id='setup-stop-fixture',
        trusted_uid=os.geteuid(), on_ready=lambda binding: notifications.append(binding),
        stop_requested=lambda: (output / 'binding.json').exists())
    assert notifications == []
    assert report['setup_ready'] is False and report['capture_lifecycle_complete'] is False
    assert report['stop_reason'] == 'setup-failed'
    assert report['errors'] == [dict(error_type='ValueError',
        detail='passive capture setup was explicitly stopped')]
    assert report['collector_exit_codes'] == dict.fromkeys(
        ('process', 'success', 'filesystem', 'network-dns', 'network-connect', 'network-transfer'), 0)
    assert report['raw_sources_finalized'] is True
    assert len(report['storage']['streams']) == 6
    assert report['measurement_complete'] is False



def test_foreign_native_context_prevents_setup_without_workload_actions(tmp_path):
    value = executable_sources(tmp_path, process_mode='foreign')
    called = []
    report = run_fixture_capture(value, tmp_path / 'capture', session_id='foreign-fixture',
        trusted_uid=os.geteuid(), on_ready=lambda binding: called.append(binding))
    assert called == []
    assert report['setup_ready'] is False and report['capture_lifecycle_complete'] is False
    assert (tmp_path / 'capture/process/recording-bootstrap-tail.bin').is_file()
    assert all(item['returncode'] is not None for item in report['storage']['delivery_workers'])


def test_reader_failure_after_setup_does_not_interrupt_unrelated_work(tmp_path):
    value = executable_sources(tmp_path, process_mode='truncated-after-ready')
    jobs = []
    def ready(_binding):
        (tmp_path / 'trigger').write_text('exercise-owned-reader-failure')
        jobs.append(subprocess.Popen([sys.executable, '-I', '-S', '-c',
            'import time,pathlib,sys;time.sleep(1);pathlib.Path(sys.argv[1]).write_text("completed")',
            str(tmp_path / 'work-result')]))
    report = run_fixture_capture(value, tmp_path / 'capture', session_id='reader-failure-fixture',
        trusted_uid=os.geteuid(), on_ready=ready, stop_requested=lambda: bool(jobs) and jobs[0].poll() is not None)
    assert jobs[0].wait(timeout=5) == 0
    assert (tmp_path / 'work-result').read_text() == 'completed'
    assert report['setup_ready'] is True and report['capture_lifecycle_complete'] is False
    assert report['measurement_complete'] is False
    assert 'process' in report['collector_failures']
