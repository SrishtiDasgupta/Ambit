"""Real worker processes, local queues and independent archive replay."""
import json
import os

import pytest

from src.ambit.observer_storage_probe import run_storage_probe
from src.ambit.slurm_observer_service import ObserverNoticeStorageError


def parents(tmp_path):
    local, archive = tmp_path / 'local', tmp_path / 'archive'
    local.mkdir(mode=0o700)
    archive.mkdir(mode=0o700)
    return local, archive


def test_real_workers_restart_and_replay_all_six_distinct_streams(tmp_path):
    local, archive = parents(tmp_path)
    result = run_storage_probe(local, archive, 'obs-store-test-001',
        trusted_uid=os.geteuid(), record_bytes=128, records_per_source=32, timeout_seconds=30)
    assert result['verification'] == 'scoped-storage-probe-pass', result
    assert len(result['streams']) == 6
    assert len({item['stream_id'] for item in result['streams'].values()}) == 6
    assert all(item['replayed_records'] == 32 for item in result['streams'].values())
    assert all(item['local_segments_remaining'] == 0 for item in result['streams'].values())
    assert result['interrupted_worker_returncode'] == -9
    assert result['replacement_worker_started'] is True
    assert result['pending_bytes'] == 0
    assert result['measurement_complete'] is False
    assert result['native_sources_qualified'] is False
    assert result['backend_power_loss_durability_qualified'] is False
    report = local / 'obs-store-test-001' / 'qualification.json'
    assert json.loads(report.read_bytes()) == result
    assert report.stat().st_mode & 0o777 == 0o400
    with pytest.raises(FileExistsError):
        run_storage_probe(local, archive, 'obs-store-test-001', trusted_uid=os.geteuid())
    assert json.loads(report.read_bytes()) == result


def test_existing_remote_namespace_is_never_reused_or_modified(tmp_path):
    import socket
    local, archive = parents(tmp_path)
    namespace = archive / 'obs-store-test-002'
    namespace.mkdir(mode=0o700)
    old = namespace / socket.gethostname()
    old.mkdir(mode=0o700)
    (old / 'keep').write_bytes(b'existing-evidence')
    with pytest.raises(FileExistsError):
        run_storage_probe(local, archive, 'obs-store-test-002', trusted_uid=os.geteuid())
    assert (old / 'keep').read_bytes() == b'existing-evidence'
    assert not (local / 'obs-store-test-002').exists()


def test_unsafe_archive_ancestry_is_refused_before_local_test_creation(tmp_path):
    local, archive = parents(tmp_path)
    archive.chmod(0o777)
    try:
        with pytest.raises(ObserverNoticeStorageError, match='directory ancestry is unsafe'):
            run_storage_probe(local, archive, 'obs-store-test-003', trusted_uid=os.geteuid())
        assert not (local / 'obs-store-test-003').exists()
    finally:
        archive.chmod(0o700)


@pytest.mark.parametrize('label', ['../escape', 'same/name', ''])
def test_invalid_ids_cannot_choose_test_paths(tmp_path, label):
    local, archive = parents(tmp_path)
    with pytest.raises(ValueError):
        run_storage_probe(local, archive, label, trusted_uid=os.geteuid())
    assert list(local.iterdir()) == [] and list(archive.iterdir()) == []
