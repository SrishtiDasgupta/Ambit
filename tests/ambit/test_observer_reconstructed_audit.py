"""Audit real native wire fixtures through sealed reconstructed files."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from src.ambit.observer_reconstructed_audit import audit_reconstructed_capture
from tests.ambit.test_observer_source_health import encoded, sources


CAPTURE_PIN = 'a' * 64


def seal(root):
    manifest = root / 'SHA256SUMS'
    if manifest.exists():
        manifest.chmod(0o600)
    manifest.write_text(''.join(hashlib.sha256(path.read_bytes()).hexdigest() + '  ' +
        path.relative_to(root).as_posix() + '\n' for path in sorted(root.rglob('*'))
        if path.is_file() and path != manifest))
    manifest.chmod(0o400)
    return hashlib.sha256(manifest.read_bytes()).hexdigest()


def reconstructed(tmp_path):
    profile, binding, terminal, payloads = sources(tmp_path)
    root = tmp_path / 'restored'
    root.mkdir(mode=0o700)
    stream_sources = {}
    for channel in ('process', 'success', 'filesystem', 'network-dns', 'network-connect', 'network-transfer'):
        name = 'events.jsonl' if channel in ('process', 'success') else (
            'filesystem.raw' if channel == 'filesystem' else 'events.raw')
        raw = payloads[channel + '/' + name]
        width = {'filesystem': 672, 'network-dns': 1184}.get(channel, 352)
        stream_sources[channel] = dict(raw_path=channel + '/' + name, native_bytes=len(raw),
            record_count=len(raw.splitlines()) if name.endswith('jsonl') else len(raw) // width,
            stream_id='b'*64, source_context_sha256='c'*64, archive_terminal_sha256='d'*64)
    payloads.update({'capture-profile.json': encoded(profile), 'capture-binding.json': encoded(binding),
        'capture-terminal.json': encoded(terminal), 'capture-storage-report.json': encoded({}),
        'replay.json': encoded(dict(schema_version='ambit.observer-capture-replay/v0.1',
            source_capture_manifest_sha256=CAPTURE_PIN, source_uid=0, sources=stream_sources,
            original_capture_lifecycle_complete=True, native_semantics_verified=False,
            verification='transport-byte-replay-pass', measurement_complete=False, scientific_measurement=False))})
    for name, payload in payloads.items():
        path = root / name
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.write_bytes(payload)
        path.chmod(0o400)
    return root, seal(root)


def audit(root, pin, output, **kwargs):
    return audit_reconstructed_capture(root, output, replay_manifest_sha256=pin,
        capture_manifest_sha256=CAPTURE_PIN, trusted_uid=os.geteuid(), **kwargs)


def recording_reconstruction(tmp_path, *, overflow=False, checkpoint=False):
    from tests.ambit.test_observer_recording_policy import policy, queue
    from src.ambit.observer_capture_storage import decode_filesystem_queue_health
    root, _ = reconstructed(tmp_path)
    profile = json.loads((root / 'capture-profile.json').read_bytes())
    profile['recording_policy'] = policy()
    native = (root / 'filesystem/collector-terminal.json').read_bytes()
    count = json.loads(native)['events_written']
    counters = dict(queue(), accepted_bytes=count * 672, written_bytes=count * 672,
                    maximum_queued_bytes=count * 672, overflow_failures=int(overflow))
    stdout = b'AMBIT_FILESYSTEM_ASYNC_OUTPUT_V01 ' + encoded(counters)
    health = decode_filesystem_queue_health(stdout, events_written=count)
    health.update(collector_stdout_sha256=hashlib.sha256(stdout).hexdigest(),
                  collector_terminal_sha256=hashlib.sha256(native).hexdigest())
    terminal = json.loads((root / 'capture-terminal.json').read_bytes())
    terminal['filesystem_output_health'] = health
    changes = {'capture-profile.json': encoded(profile), 'capture-terminal.json': encoded(terminal),
        'filesystem/collector.stdout': stdout, 'filesystem/collector-output-health.json': encoded(health)}
    if checkpoint:
        from src.ambit.checkpoint_mount_observation import CheckpointMountRecorder
        from tests.ambit.test_checkpoint_mount_observation import policy as mount_policy
        binding = json.loads((root / 'capture-binding.json').read_bytes())
        context = {'source_host': binding['source_host'], 'boot_id': binding['boot_id']}
        profile['recording_policy']['checkpoint_mount'] = mount_policy()
        changes['capture-profile.json'] = encoded(profile)
        changes['capture-storage-report.json'] = encoded({'streams': {'filesystem': {'source_context': context}}})
        changes['filesystem/checkpoint-mounts.json'] = encoded(
            CheckpointMountRecorder(mount_policy(), context).finish('b' * 64))
    for name, payload in changes.items():
        path = root / name
        if path.exists(): path.chmod(0o600)
        path.write_bytes(payload)
        path.chmod(0o400)
    return root, seal(root)


def test_file_audit_reports_declared_checkpoint_mount_observations(tmp_path):
    root, pin = recording_reconstruction(tmp_path, checkpoint=True)
    result = audit(root, pin, tmp_path / 'health.json')
    assert result['checkpoint_mount_observations'] == dict(matched=0, omitted=0, sampled=0, unavailable=0)


@pytest.mark.parametrize('overflow', [False, True])
def test_recording_queue_evidence_replays_native_sources_and_keeps_loss(tmp_path, overflow):
    root, pin = recording_reconstruction(tmp_path, overflow=overflow)
    before = {str(p): p.read_bytes() for p in root.rglob('*') if p.is_file()}
    result = audit(root, pin, tmp_path / 'health.json')
    assert result['all_sources_replayed'] is True
    assert result['all_sources_clean'] is (not overflow)
    assert result['filesystem_output_health']['clean'] is (not overflow)
    assert result['filesystem_output_health']['counters']['overflow_failures'] == int(overflow)
    assert before == {str(p): p.read_bytes() for p in root.rglob('*') if p.is_file()}


@pytest.mark.parametrize('mutation', ['sidecar', 'terminal', 'missing', 'undeclared', 'foreign'])
def test_recording_queue_resealed_disagreement_never_publishes(tmp_path, mutation):
    root, _ = recording_reconstruction(tmp_path)
    if mutation == 'missing':
        (root / 'filesystem/collector.stdout').unlink()
    else:
        name = {'sidecar': 'filesystem/collector-output-health.json',
                'terminal': 'capture-terminal.json', 'undeclared': 'capture-profile.json',
                'foreign': 'filesystem/unrecognized.json'}[mutation]
        path = root / name
        value = json.loads(path.read_bytes()) if path.exists() else {}
        if mutation == 'sidecar': value['counters']['accepted_bytes'] += 672
        elif mutation == 'terminal': value['filesystem_output_health']['counters']['written_bytes'] += 672
        elif mutation == 'undeclared': value.pop('recording_policy')
        if path.exists(): path.chmod(0o600)
        path.write_bytes(encoded(value))
        path.chmod(0o400)
    output = tmp_path / 'health.json'
    with pytest.raises((ValueError, KeyError)):
        audit(root, seal(root), output)
    assert not output.exists()


def test_file_audit_preserves_inputs_and_publishes_distinct_source_health(tmp_path):
    root, pin = reconstructed(tmp_path)
    before = {str(p): p.read_bytes() for p in root.rglob('*') if p.is_file()}
    result = audit(root, pin, tmp_path / 'health.json')
    assert result['all_sources_replayed'] and result['all_sources_clean'], result
    assert result['replay_manifest_sha256'] == pin
    assert result['capture_manifest_sha256'] == CAPTURE_PIN
    assert result['measurement_complete'] is False and result['platform_qualified'] is False
    assert result == json.loads((tmp_path / 'health.json').read_bytes())
    assert before == {str(p): p.read_bytes() for p in root.rglob('*') if p.is_file()}


def test_saved_linux_temporary_open_survives_complete_native_source_audit(tmp_path):
    from dataclasses import replace
    from src.ambit.filesystem_sensor_abi import decode_filesystem_open_record, encode_filesystem_open_record
    root, _ = recording_reconstruction(tmp_path)
    path = root / 'filesystem/filesystem.raw'
    raw = replace(decode_filesystem_open_record(path.read_bytes()), flags=0x410082)
    path.chmod(0o600)
    path.write_bytes(encode_filesystem_open_record(raw))
    path.chmod(0o400)
    result = audit(root, seal(root), tmp_path / 'health.json')
    assert result['all_sources_replayed'] is True
    assert result['all_sources_clean'] is True
    assert result['sources']['filesystem']['event_count'] == 1
    assert result['sources']['filesystem']['status'] == 'clean'
    assert result['measurement_complete'] is False


def test_successful_open_with_unknown_resource_remains_an_event_with_explicit_uncertainty(tmp_path):
    from dataclasses import replace
    from src.ambit.filesystem_sensor_abi import encode_filesystem_open_record
    from tests.ambit.test_filesystem_sensor_abi import raw_record
    root, _ = reconstructed(tmp_path)
    path = root / 'filesystem/filesystem.raw'
    raw = replace(raw_record(result=6, enriched=False), input_path=b'', input_path_status=-14)
    path.chmod(0o600)
    path.write_bytes(encode_filesystem_open_record(raw))
    path.chmod(0o400)
    terminal = root / 'filesystem/collector-terminal.json'
    counters = json.loads(terminal.read_bytes())
    counters['objects_enriched'] = 0
    terminal.chmod(0o600)
    terminal.write_bytes(encoded(counters))
    terminal.chmod(0o400)
    result = audit(root, seal(root), tmp_path / 'health.json')
    source = result['sources']['filesystem']
    assert result['all_sources_replayed'] is True
    assert source['event_count'] == 1
    assert source['object_identity_unavailable_count'] == 1
    assert source['path_and_object_unavailable_count'] == 1
    assert source['successful_unresolved_resource_count'] == 1
    assert source['resource_identity_complete'] is False
    assert result['measurement_complete'] is False


@pytest.mark.parametrize('mutation', ['wrong-pin', 'corrupt', 'extra', 'symlink', 'resealed-foreign', 'counts', 'records'])
def test_custody_and_binding_failure_never_publish_a_report(tmp_path, mutation):
    root, pin = reconstructed(tmp_path)
    if mutation == 'wrong-pin':
        pin = '0' * 64
    elif mutation == 'extra':
        (root / 'unlisted').write_bytes(b'foreign')
    elif mutation == 'symlink':
        target = root / 'process/events.jsonl'
        target.unlink()
        target.symlink_to(root / 'success/events.jsonl')
    elif mutation == 'corrupt':
        path = root / 'process/events.jsonl'
        path.chmod(0o600)
        path.write_bytes(b'corrupt\n')
        path.chmod(0o400)
    else:
        path = root / 'replay.json'
        value = json.loads(path.read_bytes())
        if mutation == 'resealed-foreign':
            value['source_capture_manifest_sha256'] = 'f' * 64
        elif mutation == 'counts':
            value['sources']['process']['native_bytes'] += 1
        else:
            value['sources']['process']['record_count'] += 1
        path.chmod(0o600)
        path.write_bytes(encoded(value))
        path.chmod(0o400)
        pin = seal(root)
    output = tmp_path / 'health.json'
    with pytest.raises((ValueError, OSError)):
        audit(root, pin, output)
    assert not output.exists()


def test_semantic_failure_is_a_diagnostic_result_not_a_clean_trace(tmp_path):
    root, pin = reconstructed(tmp_path)
    path = root / 'filesystem/filesystem.raw'
    path.chmod(0o600)
    path.write_bytes(b'\0' * path.stat().st_size)
    path.chmod(0o400)
    result = audit(root, seal(root), tmp_path / 'health.json')
    assert not result['all_sources_clean'] and not result['all_sources_replayed']
    assert result['sources']['filesystem']['status'] == 'invalid'
    assert result['sources']['process']['status'] == 'clean'


def test_file_audit_retains_valid_loss_and_does_not_upgrade_original_closure(tmp_path):
    from tests.ambit.test_filesystem_sensor_capture import terminal as fs_terminal
    root, _ = reconstructed(tmp_path)
    failed = fs_terminal(disposition='detected-incomplete')
    failed.update(kernel_operations_observed=2, ring_reservation_failures=1,
        syscall_entries_observed=2, syscall_exits_observed=2)
    changes = {'filesystem/collector-terminal.json': failed}
    capture = json.loads((root / 'capture-terminal.json').read_bytes())
    capture['collector_exit_codes']['filesystem'] = 1
    changes['capture-terminal.json'] = capture
    replay = json.loads((root / 'replay.json').read_bytes())
    replay['original_capture_lifecycle_complete'] = False
    changes['replay.json'] = replay
    for name, value in changes.items():
        path = root / name
        path.chmod(0o600)
        path.write_bytes(encoded(value))
        path.chmod(0o400)
    result = audit(root, seal(root), tmp_path / 'health.json')
    assert result['all_sources_replayed'] is True
    assert result['all_sources_clean'] is False
    assert result['original_capture_lifecycle_complete'] is False
    assert result['sources']['filesystem']['status'] == 'incomplete'
    assert result['sources']['filesystem']['health']['ring_reservation_failures'] == 1


@pytest.mark.parametrize('unrelated_capture_error', [False, True])
def test_archive_recovery_keeps_original_shutdown_and_audits_native_sources(tmp_path, unrelated_capture_error):
    root, _ = reconstructed(tmp_path)
    terminal = json.loads((root / 'capture-terminal.json').read_bytes())
    readers = dict.fromkeys(terminal['collector_exit_codes'], {'returncode': 0, 'forced': False})
    storage = dict(recording_readers=readers, delivery_workers=[{'returncode': -9, 'forced': True}],
        errors=[dict(phase='delivery-worker-stop', error_type='DeliveryWorkerExit', worker=0)])
    terminal.update(capture_lifecycle_complete=False, raw_sources_finalized=False, stop_reason='requested',
                    collector_failures={}, budget_exceeded=False, storage=storage)
    if unrelated_capture_error:
        terminal['errors'] = [{'error_type': 'reader-failure'}]
    replay = json.loads((root / 'replay.json').read_bytes())
    replay.update(original_capture_lifecycle_complete=False, delivery_shutdown_recovered=True)
    for name, value in (('capture-terminal.json', terminal), ('capture-storage-report.json', storage),
                        ('replay.json', replay)):
        path = root / name
        path.chmod(0o600)
        path.write_bytes(encoded(value))
        path.chmod(0o400)
    pin = seal(root)
    if unrelated_capture_error:
        with pytest.raises(ValueError, match='shutdown status'):
            audit(root, pin, tmp_path / 'health.json')
    else:
        result = audit(root, pin, tmp_path / 'health.json')
        assert result['all_sources_clean'] is True
        assert result['original_capture_lifecycle_complete'] is False
        assert result['delivery_shutdown_recovered'] is True


def test_cli_creates_a_diagnostic_without_overwriting_existing_results(tmp_path):
    root, pin = reconstructed(tmp_path)
    output = tmp_path / 'cli.json'
    command = [sys.executable, '-m', 'src.ambit.observer_reconstructed_audit', '--replay', str(root),
        '--replay-manifest-sha256', pin, '--capture-manifest-sha256', CAPTURE_PIN,
        '--output', str(output), '--trusted-uid', str(os.geteuid())]
    result = subprocess.run(command, capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stderr
    before = output.read_bytes()
    repeated = subprocess.run(command, capture_output=True, text=True, timeout=20)
    assert repeated.returncode == 65, repeated.stderr
    assert output.read_bytes() == before
    with pytest.raises(ValueError, match='input'):
        audit(root, pin, root / 'health.json')
