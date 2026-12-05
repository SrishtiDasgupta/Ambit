"""Actual process/pipe/file lifecycle controls; these do not load Linux BPF."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import pytest

from src.ambit.slurm_observer_capture import decode_capture_profile, run_passive_node_capture
from src.ambit.filesystem_channel_runtime import FilesystemChannelPlatformIdentity
from src.ambit.slurm_observer_capture import replay_network_capture


def artifact(path, content, executable=False):
    path.write_bytes(content)
    path.chmod(0o555 if executable else 0o444)
    return str(path), hashlib.sha256(content).hexdigest()


NETWORK = ('network-dns', 'network-connect', 'network-transfer')
ALL_SOURCES = ('process', 'success', 'filesystem', *NETWORK)


def profile(tmp_path, *, process_mode='normal', success_mode='normal', filesystem_mode='normal',
            network_modes=None, budget=1048576):
    # These programs implement only the native process/ready protocol. Their
    # deliberately non-sensor output must never establish valid kernel evidence.
    source = '''#!PYTHON
import os,signal,sys,time
from pathlib import Path
a=sys.argv
root=Path(a[a.index('--output-directory')+1])
partial=root/a[a.index('--partial-name')+1]
final=root/a[a.index('--final-name')+1]
fd=int(a[a.index('--ready-fd')+1])
stopped=False
def stop(*_):
    global stopped
    stopped=True
signal.signal(signal.SIGTERM,stop)
with partial.open('xb') as output:
    output.write(b'fixture-only-not-native-evidence\\n'); output.flush()
    if 'MODE' == 'fill-before-ready':
        output.write(b'x'*65536); output.flush()
        while not stopped: time.sleep(.01)
    elif 'MODE' == 'never-ready':
        while not stopped: time.sleep(.01)
    else:
        os.write(fd,b'TOKEN'); os.close(fd)
        if 'MODE' == 'exit-after-ready':
            while not (root.parent.parent/'release-test-fault').exists() and not stopped: time.sleep(.01)
            if not stopped: sys.exit(9)
        if 'MODE' == 'fill-budget':
            while not (root.parent.parent/'release-test-fault').exists() and not stopped: time.sleep(.01)
            if not stopped:
                output.write(b'x'*65536); output.flush()
        while not stopped: time.sleep(.01)
partial.rename(final)
'''
    result = dict(schema_version='ambit.slurm-observer-capture-profile/v0.3', dns_server_port=53,
                  cluster_name='test-cluster', capture_cgroup=str(tmp_path / 'existing-cgroup'),
                  maximum_seconds=5, maximum_output_bytes=budget,
                  readiness_timeout_seconds=1, stop_timeout_seconds=2)
    Path(result['capture_cgroup']).mkdir()
    for role, mode, token in (('process_collector', process_mode, r'ambit-process-collector-ready-v0.1\n'),
                              ('successful_exec_collector', success_mode, r'ready\n')):
        payload = source.replace('PYTHON', sys.executable).replace('MODE', mode).replace('TOKEN', token).encode()
        result[role], result[role + '_sha256'] = artifact(tmp_path / role, payload, True)
    filesystem = '''#!PYTHON
import os,signal,sys,time,json
from pathlib import Path
a=sys.argv
if len(a)!=10 or a[3]!='123' or a[4]!='target-and-descendants' or a[5]!='262144' or a[6]!='1000':
    sys.exit(64)
raw,terminal,fd=Path(a[7]),Path(a[8]),int(a[9])
stopped=False
def stop(*_):
    global stopped
    stopped=True
signal.signal(signal.SIGTERM,stop)
with raw.open('xb') as output:
    output.write(b'fixture-only-not-native-filesystem-data'); output.flush()
    if 'MODE' == 'fill-before-ready':
        output.write(b'x'*65536); output.flush()
        while not stopped: time.sleep(.01)
    else:
        os.write(fd,b'wrong' if 'MODE' == 'bad-ready' else b'1'); os.close(fd)
        if 'MODE' == 'exit-after-ready':
            while not (raw.parent.parent.parent/'release-test-fault').exists() and not stopped: time.sleep(.01)
            if not stopped: sys.exit(9)
        while not stopped: time.sleep(.01)
terminal.write_text(json.dumps({'fixture_only':True})+'\\n')
'''
    result['filesystem_collector'], result['filesystem_collector_sha256'] = artifact(
        tmp_path / 'filesystem_collector', filesystem.replace('PYTHON', sys.executable).replace('MODE', filesystem_mode).encode(), True)
    network = '''#!PYTHON
import os,signal,sys,time,json
from pathlib import Path
a=sys.argv
if (len(a)!=(9 if 'ROLE'=='network-dns' else 7) or a[3]!='123'
    or ('ROLE'=='network-dns' and a[4:6]!=['target-and-descendants','53'])): sys.exit(64)
raw,terminal,fd=Path(a[-3]),Path(a[-2]),int(a[-1])
stopped=False
def stop(*_):
    global stopped
    stopped=True
signal.signal(signal.SIGTERM,stop)
with raw.open('xb') as output:
    output.write(b'fixture-only-not-native-network-data'); output.flush()
    if 'MODE'=='fill-before-ready':
        output.write(b'x'*65536); output.flush()
        while not stopped: time.sleep(.01)
    else:
        os.write(fd,b'wrong' if 'MODE'=='bad-ready' else b'1'); os.close(fd)
        if 'MODE'=='exit-after-ready':
            while not (raw.parent.parent.parent/'release-test-fault').exists() and not stopped: time.sleep(.01)
            if not stopped: sys.exit(9)
        while not stopped: time.sleep(.01)
terminal.write_text(json.dumps({'fixture_only':True})+'\\n')
'''
    for channel, role in (('network-dns','network_dns'), ('network-connect','network_connect_shutdown'),
                          ('network-transfer','network_lifecycle_transfer')):
        payload = (network.replace('PYTHON', sys.executable).replace('ROLE', channel)
                   .replace('MODE', (network_modes or {}).get(channel, 'normal')).encode())
        key = role + '_collector'
        result[key], result[key + '_sha256'] = artifact(tmp_path / key, payload, True)
    for role in ('process_bpf', 'successful_exec_bpf', 'filesystem_bpf', 'network_dns_bpf',
                 'network_connect_shutdown_bpf', 'network_lifecycle_transfer_bpf'):
        result[role], result[role + '_sha256'] = artifact(tmp_path / role, b'fixture BPF input')
    probe = ('#!' + sys.executable + '\nprint("ambit-cgroup-id-v0.1 123")\n').encode()
    result['cgroup_probe'], result['cgroup_probe_sha256'] = artifact(tmp_path / 'probe', probe, True)
    return decode_capture_profile((json.dumps(result, sort_keys=True, separators=(',', ':')) + '\n').encode())


def run_fixture_capture(config, destination, **kwargs):
    """Supply explicitly synthetic BTF/platform context for process controls only."""
    boot = (Path('/proc/sys/kernel/random/boot_id').read_text().strip() if sys.platform == 'linux'
            else '11111111-1111-4111-8111-111111111111')
    platform = FilesystemChannelPlatformIdentity(node_name=os.uname().nodename,
        effective_user_id=os.geteuid(), boot_id=boot,
        kernel_release='portable-process-fixture', btf_sha256='b' * 64)
    return run_passive_node_capture(config, destination, platform_fixture=platform, **kwargs)


def subject(path):
    return subprocess.Popen([sys.executable, '-I', '-S', '-c',
        'import pathlib,sys,time; p=pathlib.Path(sys.argv[1]); '
        'p.write_text("started"); time.sleep(.35); p.write_text("real-work-result")', str(path)])


def test_collectors_are_ready_before_notification_and_only_their_own_processes_are_stopped(tmp_path):
    config = profile(tmp_path)
    work = []
    destination = tmp_path / 'capture'
    def ready(binding):
        assert len(binding['collector_pids']) == 6
        assert all((destination / role / 'events.jsonl.partial').is_file() for role in ('process', 'success'))
        assert (destination / 'filesystem/context.jsonl').is_file()
        assert (destination / 'filesystem/filesystem.raw').is_file()
        for channel in NETWORK:
            assert (destination / channel / 'context.jsonl').is_file()
            assert (destination / channel / 'events.raw').is_file()
        work.append(subject(tmp_path / 'work'))
    report = run_fixture_capture(config, destination, session_id='native-control',
        trusted_uid=os.geteuid(), on_ready=ready,
        stop_requested=lambda: bool(work) and work[0].poll() is not None)
    assert work[0].wait(timeout=3) == 0
    assert (tmp_path / 'work').read_text() == 'real-work-result'
    assert report['collector_exit_codes'] == dict.fromkeys(ALL_SOURCES, 0)
    assert report['capture_lifecycle_complete'] is True
    assert report['measurement_complete'] is False
    assert report['source_semantic_verification'] == 'pending-independent-replay'
    assert report['workflow_attribution'] == 'not-established'
    assert report['capture_scope'] == 'target_and_descendants'
    assert (destination / 'SHA256SUMS').is_file()
    for line in (destination / 'SHA256SUMS').read_text().splitlines():
        digest, name = line.split('  ', 1)
        assert hashlib.sha256((destination / name).read_bytes()).hexdigest() == digest
    assert (destination / 'process/collector.stderr').read_bytes() == b''


def test_collector_exit_cannot_fail_or_cancel_independent_work_or_stop_its_peer_early(tmp_path):
    config = profile(tmp_path, success_mode='exit-after-ready')
    work = []
    started = time.monotonic()
    def ready(_):
        work.append(subject(tmp_path / 'work'))
        (tmp_path / 'release-test-fault').write_bytes(b'fault after subject release')
    report = run_fixture_capture(config, tmp_path / 'capture', session_id='native-control',
        trusted_uid=os.geteuid(), on_ready=ready,
        stop_requested=lambda: bool(work) and work[0].poll() is not None)
    assert time.monotonic() - started >= .3
    assert work[0].wait(timeout=3) == 0
    assert (tmp_path / 'work').read_text() == 'real-work-result'
    assert report['collector_exit_codes'] == dict(dict.fromkeys(ALL_SOURCES, 0), success=9)
    assert report['capture_lifecycle_complete'] is False
    assert report['collector_failures']['success']['returncode'] == 9
    assert (tmp_path / 'capture/success/events.jsonl.partial').exists()


def test_capture_storage_budget_stops_collectors_but_independent_work_finishes(tmp_path):
    config = profile(tmp_path, success_mode='fill-budget', budget=32768)
    work = []
    def ready(_):
        work.append(subject(tmp_path / 'work'))
        (tmp_path / 'release-test-fault').write_bytes(b'fault after subject release')
    report = run_fixture_capture(config, tmp_path / 'capture', session_id='native-control',
        trusted_uid=os.geteuid(), on_ready=ready)
    assert work[0].wait(timeout=3) == 0
    assert (tmp_path / 'work').read_text() == 'real-work-result'
    assert report['stop_reason'] == 'capture-output-budget'
    assert report['capture_lifecycle_complete'] is False
    assert report['observed_output_bytes'] > config['maximum_output_bytes']
    assert report['budget_enforcement'] == 'observer-polled-soft-limit'


def test_readiness_failure_cleans_up_only_started_collectors_and_never_notifies_ready(tmp_path):
    config = profile(tmp_path, success_mode='never-ready')
    notifications = []
    report = run_fixture_capture(config, tmp_path / 'capture', session_id='native-control',
        trusted_uid=os.geteuid(), on_ready=lambda _: notifications.append(True))
    assert notifications == []
    assert report['stop_reason'] == 'setup-failed'
    assert report['capture_lifecycle_complete'] is False
    assert set(report['collector_exit_codes']) == {'process', 'success'}


def test_output_allowance_is_checked_while_waiting_for_readiness(tmp_path):
    config = profile(tmp_path, success_mode='fill-before-ready', budget=32768)
    notifications = []
    report = run_fixture_capture(config, tmp_path / 'capture', session_id='native-control',
        trusted_uid=os.geteuid(), on_ready=lambda _: notifications.append(True))
    assert notifications == []
    assert report['setup_ready'] is False
    assert report['capture_lifecycle_complete'] is False
    assert report['budget_exceeded'] is True
    assert any('allowance' in error['detail'] for error in report['errors'])


def test_filesystem_collector_failure_keeps_other_recorders_and_real_work_running(tmp_path):
    config = profile(tmp_path, filesystem_mode='exit-after-ready')
    work = []
    def ready(binding):
        assert 'filesystem' in binding['collector_pids']
        work.append(subject(tmp_path / 'work'))
        (tmp_path / 'release-test-fault').write_bytes(b'filesystem fault after work release')
    report = run_fixture_capture(config, tmp_path / 'capture', session_id='native-control',
        trusted_uid=os.geteuid(), on_ready=ready,
        stop_requested=lambda: bool(work) and work[0].poll() is not None)
    assert work[0].wait(timeout=3) == 0
    assert (tmp_path / 'work').read_text() == 'real-work-result'
    assert report['collector_exit_codes'] == dict(dict.fromkeys(ALL_SOURCES, 0), filesystem=9)
    assert report['capture_lifecycle_complete'] is False
    assert report['collector_failures']['filesystem']['returncode'] == 9
    assert (tmp_path / 'capture/filesystem/filesystem.raw').is_file()
    assert not (tmp_path / 'capture/filesystem/collector-terminal.json').exists()


@pytest.mark.parametrize('mode', ['bad-ready', 'fill-before-ready'])
def test_filesystem_setup_failure_cannot_publish_readiness_and_reaps_only_recorders(tmp_path, mode):
    config = profile(tmp_path, filesystem_mode=mode, budget=32768)
    notifications = []
    report = run_fixture_capture(config, tmp_path / 'capture', session_id='native-control',
        trusted_uid=os.geteuid(), on_ready=lambda _: notifications.append(True))
    assert notifications == []
    assert report['capture_lifecycle_complete'] is False
    assert report['stop_reason'] == 'setup-failed'
    assert set(report['collector_exit_codes']) == {'process', 'success', 'filesystem'}
    assert (tmp_path / 'capture/filesystem/filesystem.raw').is_file()


def test_two_source_live_profile_is_not_silently_admitted_as_three_source_capture(tmp_path):
    config = profile(tmp_path)
    config['schema_version'] = 'ambit.slurm-observer-capture-profile/v0.1'
    for key in ('filesystem_collector', 'filesystem_collector_sha256', 'filesystem_bpf', 'filesystem_bpf_sha256'):
        del config[key]
    with pytest.raises(ValueError, match='schema'):
        decode_capture_profile((json.dumps(config, sort_keys=True, separators=(',', ':')) + '\n').encode())


def test_three_source_profile_cannot_start_a_new_network_observer_session(tmp_path):
    config = profile(tmp_path)
    config['schema_version'] = 'ambit.slurm-observer-capture-profile/v0.2'
    del config['dns_server_port']
    for prefix in ('network_dns', 'network_connect_shutdown', 'network_lifecycle_transfer'):
        for suffix in ('_collector', '_bpf', '_collector_sha256', '_bpf_sha256'):
            del config[prefix + suffix]
    with pytest.raises(ValueError, match='schema'):
        decode_capture_profile((json.dumps(config, sort_keys=True, separators=(',', ':'))+'\n').encode())


@pytest.mark.parametrize('channel', NETWORK)
def test_each_network_recorder_can_fail_without_stopping_work_or_surviving_sources(tmp_path, channel):
    config = profile(tmp_path, network_modes={channel:'exit-after-ready'})
    work = []
    def ready(binding):
        assert set(binding['collector_pids']) == set(ALL_SOURCES)
        work.append(subject(tmp_path / 'work'))
        (tmp_path / 'release-test-fault').write_bytes(b'fault after independent work release')
    report = run_fixture_capture(config, tmp_path / 'capture', session_id='network-control',
        trusted_uid=os.geteuid(), on_ready=ready,
        stop_requested=lambda: bool(work) and work[0].poll() is not None)
    assert work[0].wait(timeout=3) == 0
    assert (tmp_path / 'work').read_text() == 'real-work-result'
    expected = dict.fromkeys(ALL_SOURCES, 0)
    expected[channel] = 9
    assert report['collector_exit_codes'] == expected
    assert set(report['collector_failures']) == {channel}
    assert report['capture_lifecycle_complete'] is False
    assert report['measurement_complete'] is False
    assert (tmp_path / 'capture' / channel / 'events.raw').is_file()
    assert not (tmp_path / 'capture' / channel / 'terminal.json').exists()


@pytest.mark.parametrize('channel', NETWORK)
@pytest.mark.parametrize('mode', ['bad-ready', 'fill-before-ready'])
def test_network_setup_failure_never_publishes_ready_and_reaps_started_recorders(tmp_path, channel, mode):
    config = profile(tmp_path, network_modes={channel:mode}, budget=32768)
    notifications = []
    report = run_fixture_capture(config, tmp_path / 'capture', session_id='network-control',
        trusted_uid=os.geteuid(), on_ready=lambda _: notifications.append(True))
    assert not notifications
    assert report['stop_reason'] == 'setup-failed'
    assert report['capture_lifecycle_complete'] is False
    assert set(report['collector_exit_codes']) == set(ALL_SOURCES[:ALL_SOURCES.index(channel)+1])
    assert (tmp_path / 'capture' / channel / 'events.raw').is_file()


@pytest.mark.parametrize('value', [True, 0, 65536])
def test_network_dns_port_is_explicit_and_bounded(tmp_path, value):
    config = profile(tmp_path)
    config['dns_server_port'] = value
    with pytest.raises(ValueError, match='port'):
        decode_capture_profile((json.dumps(config, sort_keys=True, separators=(',', ':'))+'\n').encode())


def network_replay_inputs(tmp_path):
    from dataclasses import replace
    from tests.ambit.test_network_channel_dynamic_capture import sources
    from src.ambit.slurm_observer_capture import SCHEMA
    config = profile(tmp_path)
    items = []
    binding = dict(schema_version=SCHEMA, session_id='native-fixture', source_host=sources()[0].context.node_name,
        boot_id=sources()[0].context.boot_id, target_cgroup_id=42,
        capture_cgroup=config['capture_cgroup'], network_platform_source='live-linux',
        collector_pids={}, network_sensor_instances={}, collectors_ready_boottime_ns=2)
    mapping = {'dns':('network-dns','network_dns'),
               'socket-connect-shutdown':('network-connect','network_connect_shutdown'),
               'socket-lifecycle-transfer':('network-transfer','network_lifecycle_transfer')}
    for index, item in enumerate(sources()):
        channel,prefix = mapping[item.role.value]
        ctx = replace(item.context, cluster_name=config['cluster_name'], collector_pid=130+index,
            sensor_binary_sha256=config[prefix+'_collector_sha256'], target_cgroup_path=config['capture_cgroup'],
            ring_buffer_capacity_bytes=4194304, drain_interval_microseconds=25000 if item.role.value=='dns' else 100000)
        binding['collector_pids'][channel] = ctx.collector_pid
        binding['network_sensor_instances'][channel] = ctx.sensor_instance_id
        items.append(replace(item, context=ctx))
    terminal = dict(schema_version=SCHEMA, session_id=binding['session_id'], source_host=binding['source_host'],
        boot_id=binding['boot_id'], setup_ready=True, measurement_complete=False,
        errors=[], budget_exceeded=False, collector_exit_codes=dict.fromkeys(NETWORK,0), collector_failures={},
        capture_stopped_boottime_ns=1000)
    return config, binding, terminal, tuple(items)


def test_network_replay_uses_existing_native_decoders_without_claiming_workflow_coverage(tmp_path):
    config,binding,terminal,items = network_replay_inputs(tmp_path)
    result = replay_network_capture(config,binding,terminal,items)
    assert result['network_channel_clean'] is True
    assert result['event_count'] == 3
    assert result['dns_wire_query_count'] == 1
    assert result['workflow_attribution'] == 'not-established'
    assert result['measurement_complete'] is False


@pytest.mark.parametrize('mutation', ['boot', 'pid', 'artifact', 'scope', 'fixture', 'after-stop', 'owner-error'])
def test_network_replay_rejects_foreign_or_unestablished_capture_context(tmp_path, mutation):
    config,binding,terminal,items = network_replay_inputs(tmp_path)
    if mutation == 'boot':
        binding['boot_id'] = '11111111-1111-4111-8111-111111111111'
        terminal['boot_id'] = binding['boot_id']
    elif mutation == 'pid':
        binding['collector_pids']['network-dns'] += 1
    elif mutation == 'artifact':
        config['network_dns_collector_sha256'] = 'f'*64
    elif mutation == 'scope':
        binding['target_cgroup_id'] += 1
    elif mutation == 'fixture':
        binding['network_platform_source'] = 'explicit-test-context'
    elif mutation == 'after-stop':
        terminal['capture_stopped_boottime_ns'] = 3
    else:
        terminal['errors'] = [{'detail':'scope changed'}]
    with pytest.raises(ValueError):
        replay_network_capture(config,binding,terminal,items)


def test_network_replay_preserves_native_loss_instead_of_promoting_clean_peers(tmp_path):
    from dataclasses import replace
    from tests.ambit.test_network_dns_dynamic_capture import raw_record, terminal as dns_terminal
    config,binding,terminal,items = network_replay_inputs(tmp_path)
    items = tuple(replace(item, raw_payload=raw_record(kind=3), terminal_payload=dns_terminal(
        disposition='detected-incomplete', responses_observed=0, pending_queries=1,
        ring_events_submitted=1, userspace_events_received=1, events_written=1, runtime_status=12))
        if item.role.value=='dns' else item for item in items)
    result = replay_network_capture(config,binding,terminal,items)
    assert result['network_channel_clean'] is False
    assert result['failed_roles'] == ['dns']
    assert result['dns_wire_query_count'] == 1
    assert result['event_count'] == 2


def test_changed_artifact_is_refused_before_any_collector_or_ready_notification(tmp_path):
    config = profile(tmp_path)
    path = Path(config['successful_exec_bpf'])
    path.chmod(0o600)
    path.write_bytes(b'changed')
    path.chmod(0o444)
    with pytest.raises(ValueError, match='artifact'):
        run_fixture_capture(config, tmp_path / 'capture', session_id='native-control',
                                 trusted_uid=os.geteuid())
    assert not (tmp_path / 'capture').exists()


def test_artifact_change_after_readiness_invalidates_capture_without_interfering_with_work(tmp_path):
    config = profile(tmp_path)
    work = []
    def ready(_):
        work.append(subject(tmp_path / 'work'))
        bpf = Path(config['successful_exec_bpf'])
        bpf.chmod(0o600)
        bpf.write_bytes(b'changed during independent work')
        bpf.chmod(0o444)
    report = run_fixture_capture(config, tmp_path / 'capture', session_id='native-control',
        trusted_uid=os.geteuid(), on_ready=ready,
        stop_requested=lambda: bool(work) and work[0].poll() is not None)
    assert work[0].wait(timeout=3) == 0
    assert (tmp_path / 'work').read_text() == 'real-work-result'
    assert report['capture_lifecycle_complete'] is False
    assert any('artifact' in error['detail'] for error in report['errors'])


def test_existing_capture_is_never_replaced(tmp_path):
    config = profile(tmp_path)
    destination = tmp_path / 'capture'
    destination.mkdir()
    witness = destination / 'retained'
    witness.write_bytes(b'prior evidence')
    with pytest.raises(FileExistsError):
        run_fixture_capture(config, destination, session_id='native-control', trusted_uid=os.geteuid())
    assert witness.read_bytes() == b'prior evidence'


@pytest.mark.parametrize('field,value', [('maximum_seconds', True), ('maximum_output_bytes', 0),
                                        ('capture_cgroup', '/sys/fs/cgroup/../escape')])
def test_invalid_profiles_cannot_start_observation(tmp_path, field, value):
    config = profile(tmp_path)
    config[field] = value
    with pytest.raises(ValueError):
        decode_capture_profile((json.dumps(config, sort_keys=True, separators=(',', ':')) + '\n').encode())


def test_permission_producer_cannot_be_added_to_the_closed_passive_profile(tmp_path):
    config = profile(tmp_path)
    config['executable_handoff_collector'] = '/opt/permission-producer'
    with pytest.raises(ValueError, match='schema'):
        decode_capture_profile((json.dumps(config, sort_keys=True, separators=(',', ':')) + '\n').encode())


def test_network_context_waits_for_child_exec_without_consuming_the_ready_pipe(monkeypatch):
    from src.ambit.slurm_observer_capture import _await_native_exec
    from types import SimpleNamespace
    sampled = []
    transitions = iter((True, True, False))
    def samefile(child, parent):
        sampled.append((str(child), str(parent)))
        return next(transitions)
    monkeypatch.setattr(os.path, 'samefile', samefile)
    _await_native_exec(SimpleNamespace(pid=1234, poll=lambda: None), 1)
    assert sampled == [('/proc/1234/exe', '/proc/self/exe')] * 3
    monkeypatch.setattr(os.path, 'samefile', lambda *_: True)
    with pytest.raises(ValueError, match='exec'):
        _await_native_exec(SimpleNamespace(pid=1234, poll=lambda: 1), 1)
