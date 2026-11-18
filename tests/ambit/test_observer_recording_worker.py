"""Actual inherited-pipe reader process; fixture context is not kernel evidence."""
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import select
import subprocess
import sys
import threading
import time
import uuid

import pytest

from src.ambit import observer_segment_storage as storage
from src.ambit.storage.jsonl_process_sensor_records import encode_process_sensor_record
from src.ambit.schemas.process_sensor_records import ProcessSensorScopeMatch
from tests.ambit.test_process_sensor_stream_writer_c import context


def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(',', ':')) + '\n').encode()


def recording_fixture(tmp_path, *, foreign=False, minimum_free_bytes=0):
    source = tmp_path / 'source'
    source.mkdir(mode=0o700)
    boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip() if sys.platform == 'linux' else str(uuid.uuid4())
    native = replace(context(), node_name=os.uname().nodename, boot_id=boot,
        collector_euid=os.geteuid(), target_cgroup_id=123, target_cgroup_path=str(tmp_path / 'cgroup'),
        scope_match=ProcessSensorScopeMatch.TARGET_AND_DESCENDANTS)
    expectation = dict(source_host=native.node_name, boot_id=boot, cluster_name=native.cluster_name,
        collector_pid=native.collector_pid + int(foreign), collector_sha256=native.sensor_binary_sha256,
        bpf_sha256='b' * 64, capture_profile_sha256='c' * 64,
        target_cgroup_id=123, target_cgroup_path=native.target_cgroup_path,
        producer_instance_id=None)
    config = dict(schema_version='ambit.observer-recording-configuration/v0.1', channel='process',
        session_id='fixture-session', expectation=expectation, metadata={}, source_directory=str(source),
        spool=str(tmp_path / 'spool'), segment_bytes=64, segment_seconds=0.05,
        minimum_free_bytes=minimum_free_bytes, readiness_seconds=5)
    payload = canonical(config)
    path = source / 'recording-configuration.json'
    path.write_bytes(payload)
    path.chmod(0o400)
    return config, path, native, source


def start_reader(tmp_path, *, foreign=False, minimum_free_bytes=0, prefetch_bytes=None):
    config, path, native, source = recording_fixture(tmp_path, foreign=foreign,
        minimum_free_bytes=minimum_free_bytes)
    payload = canonical(config)
    data_read, data_write = os.pipe()
    ready_read, ready_write = os.pipe()
    os.set_blocking(data_read, False)
    command = [sys.executable, '-m', 'src.ambit.observer_recording_worker',
        '--configuration', str(path), '--configuration-sha256', hashlib.sha256(payload).hexdigest(),
        '--record-fd', str(data_read), '--ready-fd', str(ready_write), '--trusted-uid', str(os.geteuid())]
    if prefetch_bytes is not None:
        command += ['--prefetch-bytes', str(prefetch_bytes)]
    child = subprocess.Popen(command, pass_fds=(data_read, ready_write), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    os.close(data_read)
    os.close(ready_write)
    return child, data_write, ready_read, native, source


def stop(child, descriptors):
    for descriptor in descriptors:
        try:
            os.close(descriptor)
        except OSError:
            pass
    if child.poll() is None:
        child.kill()
        child.wait(timeout=5)


@pytest.mark.parametrize('prefetch_bytes', [0, 16 * 1024**2])
def test_recording_idle_wait_uses_input_readiness_and_preserves_archive_bytes(tmp_path, monkeypatch, prefetch_bytes):
    from src.ambit.observer_collector_stream import CollectorStream
    from src.ambit.observer_recording_worker import run_recording
    config, _, native, _ = recording_fixture(tmp_path)
    reader, producer = os.pipe()
    ready_reader, ready_writer = os.pipe()
    os.set_blocking(reader, False)
    records = [encode_process_sensor_record(native), b'{"fixture":1}\n']
    os.write(producer, records[0])
    can_send = threading.Event()
    errors = []
    class NoTimerStop:
        def is_set(self):
            return False
        def wait(self, timeout):
            raise AssertionError('recording used a fixed timer instead of input readiness')
    wait_readable = CollectorStream.wait_readable
    def notify_and_wait(stream, timeout):
        can_send.set()
        return wait_readable(stream, timeout)
    monkeypatch.setattr(CollectorStream, 'wait_readable', notify_and_wait)
    def feed():
        try:
            if not can_send.wait(3):
                raise RuntimeError('recorder did not reach input readiness wait')
            os.write(producer, records[1])
        except Exception as error:
            errors.append(error)
        finally:
            os.close(producer)
    feeder = threading.Thread(target=feed)
    feeder.start()
    try:
        report = run_recording(config, reader, ready_writer, trusted_uid=os.geteuid(),
            stop=NoTimerStop(), prefetch_bytes=prefetch_bytes)
        assert report['status'] == 'eof' and report['records_written'] == 2
        assert report['native_channel_clean'] is None
        assert can_send.is_set() and not errors
        store = storage.SegmentStore(tmp_path / 'spool', trusted_uid=os.geteuid())
        archive = storage.FilesystemArchive(tmp_path / 'archive', trusted_uid=os.geteuid())
        for _ in range(100):
            result = storage.deliver_once(store, archive)
            if result['status'] == 'idle':
                break
            assert result['status'] == 'acknowledged'
        pin = storage.publish_stream_terminal(store, archive, report['stream_id'])
        assert list(storage.iter_archive_records(archive, report['stream_id'], expected_terminal_sha256=pin)) == records
    finally:
        can_send.set()
        feeder.join(5)
        os.close(reader)
        os.close(ready_reader)
    assert not feeder.is_alive() and not errors


@pytest.mark.parametrize('prefetch_bytes', [None, 0], ids=['default-reader-buffer', 'native-buffer-upstream'])
def test_reader_binds_native_context_and_preserves_initial_and_later_records(tmp_path, prefetch_bytes):
    child, fd, ready, native, source = start_reader(tmp_path, prefetch_bytes=prefetch_bytes)
    records = [encode_process_sensor_record(native), b'{"fixture-record":1}\n', b'{"fixture-record":1}\n']
    try:
        # Context and following bytes can arrive together in the first read.
        os.write(fd, b''.join(records[:2]))
        assert select.select([ready], [], [], 8)[0]
        assert os.read(ready, 1024) == b'ambit-observer-recording-ready-v0.1\n'
        os.write(fd, records[2])
        os.close(fd)
        fd = -1
        stdout, stderr = child.communicate(timeout=8)
        assert child.returncode == 0, (stdout, stderr)
        report = json.loads((source / 'recording-report.json').read_bytes())
        assert report['native_channel_clean'] is None
        assert report['source_context']['producer_instance_id'] == native.sensor_instance_id
        assert report['records_written'] == 3 and report['measurement_complete'] is False
        assert (report['storage_pressure']['pipe_buffer'] is None) == (prefetch_bytes == 0)
        store = storage.SegmentStore(tmp_path / 'spool', trusted_uid=os.geteuid())
        archive = storage.FilesystemArchive(tmp_path / 'archive', trusted_uid=os.geteuid())
        for _ in range(100):
            result = storage.deliver_once(store, archive)
            if result['status'] == 'idle':
                break
            assert result['status'] == 'acknowledged'
        pin = storage.publish_stream_terminal(store, archive, report['stream_id'])
        assert list(storage.iter_archive_records(archive, report['stream_id'],
            expected_terminal_sha256=pin)) == records
    finally:
        stop(child, [fd, ready])


def test_foreign_context_is_preserved_but_never_admitted_as_this_source(tmp_path):
    child, fd, ready, native, source = start_reader(tmp_path, foreign=True)
    payload = encode_process_sensor_record(native)
    try:
        os.write(fd, payload)
        os.close(fd)
        fd = -1
        stdout, stderr = child.communicate(timeout=8)
        assert child.returncode == 65, (stdout, stderr)
        assert os.read(ready, 1024) == b''
        assert (source / 'recording-bootstrap-tail.bin').read_bytes() == payload
        assert not (source / 'recording-report.json').exists()
        assert not list((tmp_path / 'spool').glob('streams/*/terminal.json'))
    finally:
        stop(child, [fd, ready])


def test_reader_closes_idle_segment_before_source_eof(tmp_path):
    child, fd, ready, native, source = start_reader(tmp_path)
    try:
        os.write(fd, encode_process_sensor_record(native))
        assert select.select([ready], [], [], 8)[0]
        assert os.read(ready, 1024).startswith(b'ambit-observer-recording-ready')
        deadline = time.monotonic() + 5
        while not list((tmp_path / 'spool').glob('streams/*/*.segment.json')):
            assert child.poll() is None
            assert time.monotonic() < deadline
            time.sleep(0.01)
        assert not list((tmp_path / 'spool').glob('streams/*/terminal.json'))
        os.close(fd)
        fd = -1
        assert child.communicate(timeout=8)[1] == b''
        assert child.returncode == 0
    finally:
        stop(child, [fd, ready])


def test_physical_free_space_guard_is_reported_without_native_clean_claim(tmp_path):
    child, fd, ready, native, source = start_reader(tmp_path, minimum_free_bytes=2**62)
    try:
        os.write(fd, encode_process_sensor_record(native))
        assert child.communicate(timeout=8)[0] == b''
        assert child.returncode == 65
        failure = json.loads((source / 'recording-failure.json').read_bytes())
        assert 'physical' in failure['detail']
        assert failure['measurement_complete'] is False
        assert not list((tmp_path / 'spool').glob('streams/*/terminal.json'))
    finally:
        stop(child, [fd, ready])
