"""Archive-only reconstruction from a sealed capture with real pipe fixtures."""
import hashlib
import json
import os
from pathlib import Path
import shutil

import pytest

from src.ambit.observer_capture_replay import materialize_capture
from src.ambit.observer_segment_storage import FilesystemArchive
from tests.ambit.test_slurm_observer_continuous_capture import executable_sources
from tests.ambit.test_slurm_observer_capture import run_fixture_capture
from tests.ambit.test_checkpoint_mount_observation import failed_open, policy as mount_policy
from tests.ambit.test_observer_recording_policy import policy as recording_policy


def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(',', ':')) + '\n').encode()


@pytest.fixture(scope='module')
def captured(tmp_path_factory):
    root = tmp_path_factory.mktemp('archive-replay-source')
    profile = executable_sources(root)
    ready = []
    capture = root / 'capture'
    report = run_fixture_capture(profile, capture, session_id='archive-replay-fixture',
        trusted_uid=os.geteuid(), on_ready=lambda binding: ready.append(binding),
        stop_requested=lambda: bool(ready))
    assert report['capture_lifecycle_complete'] is True, report
    assert len(report['storage']['archive_terminal_receipts']) == 6
    return root, capture, Path(profile['storage']['archive'])


def replay(captured, destination, *, capture=None, archive=None, **options):
    root, original, backend = captured
    capture = capture or original
    archive = archive or backend
    return materialize_capture(capture, FilesystemArchive(archive, trusted_uid=os.geteuid(), create=False),
        destination, expected_manifest_sha256=hashlib.sha256((capture / 'SHA256SUMS').read_bytes()).hexdigest(),
        trusted_uid=os.geteuid(), source_uid=os.geteuid(), **options)


def reseal(capture):
    manifest = capture / 'SHA256SUMS'
    paths = sorted(p for p in capture.rglob('*') if p.is_file() and p != manifest)
    lines = ''.join(hashlib.sha256(p.read_bytes()).hexdigest() + '  ' + p.relative_to(capture).as_posix() + '\n'
        for p in paths)
    manifest.chmod(0o600)
    manifest.write_text(lines)
    manifest.chmod(0o400)


@pytest.mark.parametrize('capture_loss', [False, True])
def test_explicit_replay_recovers_only_delivery_shutdown(captured, tmp_path, capture_loss):
    capture = tmp_path / 'interrupted'
    shutil.copytree(captured[1], capture)
    terminal_path = capture / 'terminal.json'
    storage_path = capture / 'storage-report.json'
    terminal = json.loads(terminal_path.read_bytes())
    storage = terminal['storage']
    storage['delivery_workers'][0] = {'returncode': -9, 'forced': True}
    storage['errors'] = [dict(phase='delivery-worker-stop', worker=0,
        error_type='DeliveryWorkerExit', detail="{'returncode': -9, 'forced': True}")]
    terminal['raw_sources_finalized'] = False
    terminal['capture_lifecycle_complete'] = False
    if capture_loss:
        terminal['collector_exit_codes']['filesystem'] = 1
    for path, report in ((terminal_path, terminal), (storage_path, storage)):
        path.chmod(0o600)
        path.write_bytes(canonical(report))
        path.chmod(0o400)
    reseal(capture)
    manifest = (capture / 'SHA256SUMS').read_bytes()
    with pytest.raises(ValueError, match='capture/storage'):
        replay(captured, tmp_path / 'strict', capture=capture)
    if capture_loss:
        with pytest.raises(ValueError, match='capture/storage'):
            replay(captured, tmp_path / 'rejected', capture=capture, recover_delivery_shutdown=True)
    else:
        corrupt = tmp_path / 'missing-archive'
        shutil.copytree(captured[2], corrupt)
        next(corrupt.glob('streams/*/terminal.json')).unlink()
        with pytest.raises((FileNotFoundError, ValueError)):
            replay(captured, tmp_path / 'missing', capture=capture, archive=corrupt,
                   recover_delivery_shutdown=True)
        restored = tmp_path / 'recovered'
        result = replay(captured, restored, capture=capture, recover_delivery_shutdown=True)
        assert result['delivery_shutdown_recovered'] is True
        assert result['original_capture_lifecycle_complete'] is False
        assert (restored / 'capture-terminal.json').read_bytes() == terminal_path.read_bytes()
    assert (capture / 'SHA256SUMS').read_bytes() == manifest


def test_archive_replay_restores_exact_native_bytes_and_terminal_sidecars(captured, tmp_path):
    result = replay(captured, tmp_path / 'restored')
    original = captured[1]
    assert result['measurement_complete'] is False
    assert result['native_semantics_verified'] is False
    assert len(result['sources']) == 6
    for channel, source in result['sources'].items():
        raw = tmp_path / 'restored' / source['raw_path']
        if channel in ('process', 'success'):
            assert len(raw.read_bytes().splitlines()) == 81
            assert raw.read_bytes().count(b'{"fixture-only":"not-native-event"}\n') == 80
        else:
            size = {'filesystem': 672, 'network-dns': 1184}.get(channel, 352)
            assert raw.read_bytes() == bytes(size) * 64
            terminal = 'collector-terminal.json' if channel == 'filesystem' else 'terminal.json'
            assert (raw.parent / terminal).read_bytes() == (original / channel / terminal).read_bytes()
        assert raw.stat().st_size == source['native_bytes']
    assert (tmp_path / 'restored/SHA256SUMS').is_file()


def test_original_local_segments_are_not_needed_for_archive_replay(captured, tmp_path):
    spool = captured[0] / 'spool'
    retained = captured[0] / 'spool-not-available-to-reader'
    spool.rename(retained)
    try:
        assert len(replay(captured, tmp_path / 'restored')['sources']) == 6
    finally:
        retained.rename(spool)


def test_corrupt_archived_payload_leaves_destination_unpublished(captured, tmp_path):
    backend = tmp_path / 'corrupt-archive'
    shutil.copytree(captured[2], backend)
    payload = next(backend.glob('streams/*/*/payload'))
    payload.chmod(0o600)
    content = bytearray(payload.read_bytes())
    content[-1] ^= 1
    payload.write_bytes(content)
    payload.chmod(0o400)
    with pytest.raises(ValueError):
        replay(captured, tmp_path / 'restored', archive=backend)
    assert not (tmp_path / 'restored').exists()
    assert (tmp_path / 'restored.partial/replay-failure.json').is_file()


def test_resealed_foreign_collector_binding_is_refused(captured, tmp_path):
    capture = tmp_path / 'foreign-capture'
    shutil.copytree(captured[1], capture)
    path = capture / 'binding.json'
    binding = json.loads(path.read_bytes())
    binding['collector_pids']['process'] += 1
    path.chmod(0o600)
    path.write_bytes(canonical(binding))
    path.chmod(0o400)
    reseal(capture)
    with pytest.raises(ValueError, match='launch binding'):
        replay(captured, tmp_path / 'restored', capture=capture)
    assert not (tmp_path / 'restored').exists()


def test_existing_replay_destination_and_wrong_input_pin_are_never_overwritten(captured, tmp_path):
    destination = tmp_path / 'restored'
    replay(captured, destination)
    before = (destination / 'SHA256SUMS').read_bytes()
    with pytest.raises((FileExistsError, ValueError)):
        replay(captured, destination)
    assert (destination / 'SHA256SUMS').read_bytes() == before
    with pytest.raises(ValueError, match='manifest pin'):
        materialize_capture(captured[1], FilesystemArchive(captured[2], trusted_uid=os.geteuid()),
            tmp_path / 'wrong-pin', expected_manifest_sha256='0' * 64,
            trusted_uid=os.geteuid(), source_uid=os.geteuid())
    assert not (tmp_path / 'wrong-pin').exists()


def test_later_archive_delivery_can_finish_without_rewriting_closed_capture(captured, tmp_path):
    capture = tmp_path / 'pending-at-stop'
    backend = tmp_path / 'late-archive'
    shutil.copytree(captured[1], capture)
    shutil.copytree(captured[2], backend)
    # Represent a capture closed while transfers were still pending. Its local
    # source closure pins already exist independently of archive receipts.
    store_path = capture / 'storage-report.json'
    store = json.loads(store_path.read_bytes())
    store['archive_terminal_receipts'] = {}
    store['archive_publication_complete_for_closed_streams'] = False
    terminal_path = capture / 'terminal.json'
    terminal = json.loads(terminal_path.read_bytes())
    terminal['storage'] = store
    for path, value in ((store_path, store), (terminal_path, terminal)):
        path.chmod(0o600)
        path.write_bytes(canonical(value))
        path.chmod(0o400)
    reseal(capture)
    before = (capture / 'SHA256SUMS').read_bytes()
    missing = next(backend.glob('streams/*/terminal.json'))
    payload = missing.read_bytes()
    missing.unlink()
    with pytest.raises((FileNotFoundError, ValueError)):
        replay(captured, tmp_path / 'not-ready', capture=capture, archive=backend)
    assert not (tmp_path / 'not-ready').exists()
    missing.write_bytes(payload)
    missing.chmod(0o400)
    result = replay(captured, tmp_path / 'after-delivery', capture=capture, archive=backend)
    assert len(result['sources']) == 6
    assert (capture / 'SHA256SUMS').read_bytes() == before


def test_archive_reader_does_not_create_missing_backend_directories(tmp_path):
    absent = tmp_path / 'missing'
    with pytest.raises(FileNotFoundError):
        FilesystemArchive(absent, trusted_uid=os.geteuid(), create=False)
    assert not absent.exists()


def test_checkpoint_mount_observation_survives_capture_and_archive_replay(tmp_path):
    profile = executable_sources(tmp_path)
    profile['recording_policy'] = dict(recording_policy(), checkpoint_mount=mount_policy(),
        filesystem_output_mode='synchronous-v0.1', filesystem_prefetch_bytes=16 * 1024**2)
    path = Path(profile['filesystem_collector'])
    script = path.read_bytes().replace(b'for _ in range(64): send(bytes(672))',
        b'send(bytes(672))\n    send(' + repr(failed_open()).encode() + b')\n    print("sync fixture", flush=True)')
    assert script != path.read_bytes()
    path.chmod(0o700)
    path.write_bytes(script)
    path.chmod(0o500)
    profile['filesystem_collector_sha256'] = hashlib.sha256(script).hexdigest()
    capture = tmp_path / 'capture'
    ready = []
    report = run_fixture_capture(profile, capture, session_id='checkpoint-mount-fixture',
        trusted_uid=os.geteuid(), on_ready=ready.append, stop_requested=lambda: bool(ready))
    assert report['capture_lifecycle_complete'] is True, report
    archive = Path(profile['storage']['archive'])
    replay((tmp_path, capture, archive), tmp_path / 'restored')
    original = capture / 'filesystem/checkpoint-mounts.json'
    restored = tmp_path / 'restored/filesystem/checkpoint-mounts.json'
    assert restored.read_bytes() == original.read_bytes()
    observation, = json.loads(restored.read_bytes())['observations']
    assert observation['ordinal'] == 1
    assert observation['event_sha256'] == hashlib.sha256(failed_open()).hexdigest()
    assert observation['status'] == 'unavailable'

    value = json.loads(original.read_bytes())
    value['observations'][0]['ordinal'] = 0
    original.chmod(0o600)
    original.write_bytes(canonical(value))
    original.chmod(0o400)
    reseal(capture)
    with pytest.raises(ValueError, match='ordinal disagrees'):
        replay((tmp_path, capture, archive), tmp_path / 'rejected')
