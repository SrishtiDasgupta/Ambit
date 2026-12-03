"""Real pipe/readers/delivery processes; synthetic records are not kernel evidence."""
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import sys
import time

import pytest

from src.ambit.observer_capture_storage import CaptureStorage, _stop_owned
from src.ambit.observer_segment_storage import FilesystemArchive, iter_archive_records
from src.ambit.schemas.process_sensor_records import ProcessSensorScopeMatch
from src.ambit.slurm_observer_service import _canonical
from src.ambit.storage.jsonl_process_sensor_records import encode_process_sensor_record
from tests.ambit.test_process_sensor_stream_writer_c import context


@pytest.mark.parametrize('selection', [True, False, -1, 1, 65536, 33554432])
def test_invalid_prefetch_selection_fails_before_any_storage_is_created(tmp_path, selection):
    with pytest.raises(ValueError, match='prefetch selection'):
        CaptureStorage({}, tmp_path, {}, trusted_uid=os.geteuid(), prefetch_bytes=selection)
    assert list(tmp_path.iterdir()) == []


def prepare(tmp_path, defer):
    destination = tmp_path / 'capture'
    destination.mkdir(mode=0o700)
    (destination / 'process').mkdir(mode=0o700)
    boot = (Path('/proc/sys/kernel/random/boot_id').read_text().strip() if sys.platform == 'linux'
            else '11111111-1111-4111-8111-111111111111')
    native = replace(context(), node_name=os.uname().nodename, boot_id=boot,
        collector_pid=os.getpid(), collector_euid=os.geteuid(), target_cgroup_id=123,
        target_cgroup_path=str(tmp_path / 'cgroup'),
        scope_match=ProcessSensorScopeMatch.TARGET_AND_DESCENDANTS)
    profile = dict(cluster_name=native.cluster_name, capture_cgroup=native.target_cgroup_path,
        process_collector_sha256=native.sensor_binary_sha256, process_bpf_sha256='b' * 64,
        readiness_timeout_seconds=15, stop_timeout_seconds=15,
        storage=dict(spool=str(tmp_path / 'spool'), archive=str(tmp_path / 'archive'), workers=2,
            segment_bytes=4096, segment_seconds=.05, minimum_free_bytes=0,
            delivery_grace_seconds=30, worker_stop_seconds=5))
    binding = dict(session_id='delivery-phase-fixture', source_host=native.node_name,
        boot_id=boot, target_cgroup_id=123)
    owner = CaptureStorage(profile, destination, binding, trusted_uid=os.geteuid(),
                           defer_delivery_until_finish=defer)
    return owner, destination, native


@pytest.mark.parametrize('defer', [False, True], ids=['production-default', 'diagnostic-deferred'])
def test_delivery_phase_preserves_actual_pipe_records_and_archives_after_eof(tmp_path, defer):
    owner, destination, native = prepare(tmp_path, defer)
    reader, producer = os.pipe()
    os.set_blocking(reader, False)
    records = [encode_process_sensor_record(native)] + [
        (json.dumps({'fixture': ordinal, 'payload': 'x' * 1024}) + '\n').encode()
        for ordinal in range(12)]
    try:
        assert len(owner.workers) == (0 if defer else 2)
        os.write(producer, records[0])
        owner.start_reader('process', reader, native.collector_pid, progress_check=lambda: None)
        os.close(reader)
        reader = -1
        for record in records[1:]:
            view = memoryview(record)
            while view:
                view = view[os.write(producer, view):]
        source = json.loads((destination / 'process/recording-source.json').read_bytes())
        stream_id = hashlib.sha256(_canonical(source['source_context'])).hexdigest()
        deadline = time.monotonic() + 15
        while not owner.store.segments(stream_id):
            assert owner.readers['process'].poll() is None
            assert time.monotonic() < deadline, 'local segment was not published'
            time.sleep(.01)
        if defer:
            assert owner.workers == []
            with pytest.raises(ValueError, match='local reader closure'):
                owner._start_delivery()
            assert not (destination / 'storage-deferred-delivery-checkpoint.json').exists()
            assert all(row['state'] == 'pending' for row in owner.store.segments(stream_id))
            assert not any(path.is_file() for path in (tmp_path / 'archive').rglob('*'))
        os.close(producer)
        producer = -1
        report = owner.finish()
        owner = None
        assert report['errors'] == [], report
        assert report['archive_publication_complete_for_closed_streams'] is True
        assert report['recording_readers']['process'] == {'returncode': 0, 'forced': False}
        assert report['delivery_workers'] == [
            {'returncode': 0, 'forced': False, 'shutdown_acknowledged': True}] * 2
        checkpoint = destination / 'storage-deferred-delivery-checkpoint.json'
        if defer:
            phase = json.loads(checkpoint.read_bytes())
            assert phase['event'] == 'delivery-start-request-after-local-closure'
            assert phase['recording_readers']['process']['returncode'] == 0
            assert phase['recording_readers']['process']['recording_report_sha256'] == hashlib.sha256(
                (destination / 'process/recording-report.json').read_bytes()).hexdigest()
        else:
            assert not checkpoint.exists()
        stream = report['streams']['process']
        assert stream['records_written'] == len(records)
        assert stream['native_channel_clean'] is None
        pin = report['archive_terminal_receipts']['process']['terminal_sha256']
        archive = FilesystemArchive(tmp_path / 'archive', trusted_uid=os.geteuid())
        assert list(iter_archive_records(archive, stream_id, expected_terminal_sha256=pin)) == records
    finally:
        for fd in (reader, producer):
            if fd >= 0:
                os.close(fd)
        if owner is not None:
            for handle in (*owner.readers.values(), *owner.workers):
                if handle.poll() is None:
                    _stop_owned(handle, 5)


def test_failed_local_reader_does_not_start_deferred_delivery_or_claim_completion(tmp_path):
    owner, destination, native = prepare(tmp_path, True)
    reader, producer = os.pipe()
    os.set_blocking(reader, False)
    try:
        os.write(producer, encode_process_sensor_record(native))
        owner.start_reader('process', reader, native.collector_pid, progress_check=lambda: None)
        os.close(reader)
        reader = -1
        os.write(producer, b'{"truncated":')
        os.close(producer)
        producer = -1
        report = owner.finish()
        assert owner.workers == []
        owner = None
        assert report['errors']
        assert report['recording_readers']['process']['returncode'] != 0
        assert report['archive_publication_complete_for_closed_streams'] is False
        assert report['archive_terminal_receipts'] == {}
        assert not (destination / 'storage-deferred-delivery-checkpoint.json').exists()
        tails = list((tmp_path / 'spool/streams').glob('*/transport-tail.bin'))
        assert len(tails) == 1 and tails[0].read_bytes() == b'{"truncated":'
    finally:
        for fd in (reader, producer):
            if fd >= 0:
                os.close(fd)
        if owner is not None:
            for handle in (*owner.readers.values(), *owner.workers):
                if handle.poll() is None:
                    _stop_owned(handle, 5)


def test_deferred_startup_failure_keeps_local_source_and_never_publishes_success(tmp_path):
    owner, destination, native = prepare(tmp_path, True)
    reader, producer = os.pipe()
    os.set_blocking(reader, False)
    try:
        os.write(producer, encode_process_sensor_record(native))
        owner.start_reader('process', reader, native.collector_pid, progress_check=lambda: None)
        os.close(reader)
        reader = -1
        # Corrupt the protected test configuration after its expected hash was
        # captured. Real worker startup must reject it, not silently recalculate.
        configuration = destination / 'storage-delivery-configuration.json'
        configuration.chmod(0o600)
        configuration.write_bytes(b'{}\n')
        configuration.chmod(0o400)
        os.close(producer)
        producer = -1
        with pytest.raises(ValueError, match='delivery worker initialization'):
            owner.finish()
        assert owner.workers and all(handle.poll() is not None for handle in owner.workers)
        assert not (destination / 'storage-report.json').exists()
        terminals = list((tmp_path / 'spool/streams').glob('*/terminal.json'))
        assert len(terminals) == 1
        assert not list((tmp_path / 'spool/streams').glob('*/archive-terminal-receipt.json'))
        assert (destination / 'process/recording-report.json').is_file()
        with pytest.raises(ValueError, match='already attempted'):
            owner._start_delivery()
    finally:
        for fd in (reader, producer):
            if fd >= 0:
                os.close(fd)
        for handle in (*owner.readers.values(), *owner.workers):
            if handle.poll() is None:
                _stop_owned(handle, 5)
