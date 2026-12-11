"""Delivery-worker behavior against real local queues and archive files."""
import hashlib
import json
import os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import signal
import select
import subprocess
import sys
import threading
import time

import pytest

from src.ambit import observer_segment_storage as storage
from src.ambit.observer_delivery_worker import DeliveryWorker
from tests.ambit.test_observer_segment_storage import identity


def setup(tmp_path):
    store = storage.SegmentStore(tmp_path / 'spool', trusted_uid=os.geteuid())
    archive = storage.FilesystemArchive(tmp_path / 'archive', trusted_uid=os.geteuid())
    return store, archive


def writer(store, records, *, closed=True):
    result = storage.SegmentWriter(store, identity(), context_payload=b'fixture-only-native-context',
        segment_bytes=64, interval_seconds=1)
    for record in records:
        result.append(record)
    if closed:
        result.close()
    return result


def finish(worker, store, stream, *, now=1000):
    for _ in range(500):
        worker.step(now=now)
        receipt = store.root / 'streams' / stream / 'archive-terminal-receipt.json'
        if receipt.is_file() and all(r['state'] == 'reclaimed' for r in store.segments(stream)):
            return json.loads(receipt.read_bytes())
    pytest.fail('fixture stream did not finish delivery')


def test_worker_delivers_reclaims_and_publishes_replayable_terminal(tmp_path):
    store, archive = setup(tmp_path)
    source = writer(store, [b'same'] * 31)
    worker = DeliveryWorker(store, archive)
    receipt = finish(worker, store, source.stream_id)
    assert list(storage.iter_archive_records(archive, source.stream_id,
        expected_terminal_sha256=receipt['terminal_sha256'])) == [b'same'] * 31
    assert not list(source.directory.glob('*.data'))
    assert receipt['measurement_complete'] is False


def test_terminal_verification_does_not_duplicate_work_and_yields_to_stop(tmp_path, monkeypatch):
    store, archive = setup(tmp_path)
    source = writer(store, [b"many"] * 31)
    while storage.deliver_once(store, archive)["status"] == "acknowledged":
        pass
    leader, peer = DeliveryWorker(store, archive), DeliveryWorker(store, archive)
    stop = threading.Event()
    entered, release = threading.Event(), threading.Event()
    verify = archive.verify
    reads = []

    def held_verify(descriptor):
        reads.append(descriptor["ordinal"])
        if len(reads) == 1:
            entered.set()
            assert release.wait(5)
        return verify(descriptor)

    monkeypatch.setattr(archive, "verify", held_verify)
    with ThreadPoolExecutor(max_workers=1) as pool:
        publishing = pool.submit(leader._publish_terminal, source.stream_id, stop=stop)
        assert entered.wait(5)
        try:
            assert peer._publish_terminal(source.stream_id) == "publisher-busy"
        finally:
            stop.set()
            release.set()
        assert publishing.result(5) == "shutdown-interrupted"
    assert reads == [0]
    assert not (source.directory / "archive-terminal-receipt.json").exists()
    assert peer._publish_terminal(source.stream_id) == "published"


def test_outage_retains_closed_files_and_input_can_continue(tmp_path, monkeypatch):
    store, archive = setup(tmp_path)
    source = writer(store, [b'first'] * 20, closed=False)
    worker = DeliveryWorker(store, archive)
    accept = archive.accept
    monkeypatch.setattr(archive, 'accept', lambda *a: (_ for _ in ()).throw(OSError('offline')))
    assert worker.step(now=100)['delivery']['status'] == 'retry-pending'
    assert worker.error_count == 1 and worker.last_error['phase'] == 'delivery'
    assert worker.last_error['detail'] == 'offline'
    assert list(source.directory.glob('*.data'))
    source.append(b'after-outage')
    source.close()
    monkeypatch.setattr(archive, 'accept', accept)
    receipt = finish(worker, store, source.stream_id)
    assert list(storage.iter_archive_records(archive, source.stream_id,
        expected_terminal_sha256=receipt['terminal_sha256'])) == [b'first'] * 20 + [b'after-outage']


def test_corrupt_archive_does_not_erase_source_or_starve_other_stream(tmp_path):
    store, archive = setup(tmp_path)
    bad = writer(store, [b'bad'])
    good = writer(store, [b'good'])
    for _ in range(2):
        assert storage.deliver_once(store, archive)['status'] == 'acknowledged'
    descriptor = store.segments(bad.stream_id)[0]['descriptor']
    target = archive.location(descriptor) / 'payload'
    target.chmod(0o600)
    target.write_bytes(b'corrupt')
    target.chmod(0o400)
    worker = DeliveryWorker(store, archive)
    receipt = finish(worker, store, good.stream_id)
    assert receipt['stream_id'] == good.stream_id
    assert list(bad.directory.glob('*.data'))
    assert not (bad.directory / 'archive-terminal-receipt.json').exists()
    assert worker.error_count > 0


def test_zero_event_stream_closes_without_invented_events(tmp_path):
    store, archive = setup(tmp_path)
    source = writer(store, [])
    receipt = finish(DeliveryWorker(store, archive), store, source.stream_id)
    assert list(storage.iter_archive_records(archive, source.stream_id,
        expected_terminal_sha256=receipt['terminal_sha256'])) == []


def test_two_workers_share_claims_while_writer_keeps_running(tmp_path):
    store, archive = setup(tmp_path)
    source = writer(store, [], closed=False)
    stop = threading.Event()
    results = []
    workers = [DeliveryWorker(store, archive) for _ in range(2)]
    threads = [threading.Thread(target=lambda w=w: results.append(w.run(stop, poll_seconds=0.01)))
        for w in workers]
    for thread in threads:
        thread.start()
    try:
        for i in range(50):
            source.append(str(i).encode())
        source.close()
        deadline = time.monotonic() + 10
        while not (source.directory / 'archive-terminal-receipt.json').exists():
            assert time.monotonic() < deadline, results
            stop.wait(0.01)
    finally:
        stop.set()
        for thread in threads:
            thread.join(timeout=5)
        source.abort()
    assert all(not thread.is_alive() for thread in threads)
    assert len(results) == 2
    receipt = json.loads((source.directory / 'archive-terminal-receipt.json').read_bytes())
    assert list(storage.iter_archive_records(archive, source.stream_id,
        expected_terminal_sha256=receipt['terminal_sha256'])) == [str(i).encode() for i in range(50)]


def test_shutdown_finishes_inflight_delivery_without_starting_more_work(tmp_path, monkeypatch):
    from threading import Event
    from src.ambit import observer_delivery_worker as delivery

    store, archive = setup(tmp_path)
    worker = DeliveryWorker(store, archive)
    stop = Event()
    operations = []

    def finish_delivery(*args, **kwargs):
        operations.append('delivery')
        stop.set()
        return {'status': 'acknowledged'}

    monkeypatch.setattr(delivery, 'deliver_once', finish_delivery)
    monkeypatch.setattr(worker, '_candidate', lambda *args, **kwargs: operations.append('new-work'))
    report = worker.run(stop)
    assert operations == ['delivery']
    assert report['shutdown_acknowledged'] is True
    assert report['acknowledgements'] == 1


def test_worker_stop_does_not_close_active_writer(tmp_path):
    store, archive = setup(tmp_path)
    source = writer(store, [b'before'], closed=False)
    stop = threading.Event()
    stop.set()
    result = DeliveryWorker(store, archive).run(stop, poll_seconds=0.01)
    assert result['measurement_complete'] is False
    source.append(b'after')
    assert source.closed is False
    source.close()


def test_parallel_workers_cannot_silently_select_different_archive_roots(tmp_path):
    store, archive = setup(tmp_path)
    source = writer(store, [b'keep-this-source'])
    DeliveryWorker(store, archive)
    other = storage.FilesystemArchive(tmp_path / 'other-archive', trusted_uid=os.geteuid())
    with pytest.raises(ValueError, match='conflicting immutable storage object'):
        DeliveryWorker(store, other)
    assert list(source.directory.glob('*.data'))
    assert store.segments(source.stream_id)[0]['state'] == 'pending'
    assert list((other.root / 'streams').iterdir()) == []


@pytest.mark.parametrize('worker_count', [1, 2])
def test_cli_process_exits_on_requested_stop_and_retains_replayable_archive(tmp_path, worker_count):
    store, archive = setup(tmp_path)
    source = writer(store, [b'actual-process'] * 31)
    configuration = dict(schema_version='ambit.observer-delivery-configuration/v0.1',
        spool=str(store.root), archive=str(archive.root), lease_seconds=60, poll_seconds=0.01)
    raw = (json.dumps(configuration, sort_keys=True, separators=(',', ':')) + '\n').encode()
    config = tmp_path / 'configuration.json'
    config.write_bytes(raw)
    config.chmod(0o400)
    base_command = [sys.executable, '-m', 'src.ambit.observer_delivery_worker',
        '--configuration', str(config), '--configuration-sha256', hashlib.sha256(raw).hexdigest(),
        '--trusted-uid', str(os.geteuid())]
    reports = [tmp_path / f'worker-{index}.json' for index in range(worker_count)]
    children = [subprocess.Popen([*base_command, '--report', str(report)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE) for report in reports]
    try:
        deadline = time.monotonic() + 30
        while (not (source.directory / 'archive-terminal-receipt.json').exists()
                or any(row['state'] != 'reclaimed' for row in store.segments(source.stream_id))):
            for child in children:
                assert child.poll() is None, child.communicate(timeout=2)
            assert time.monotonic() < deadline
            time.sleep(0.01)
        for child in children:
            child.send_signal(signal.SIGTERM)
        for child, report in zip(children, reports):
            stdout, stderr = child.communicate(timeout=5)
            assert child.returncode == 0, (stdout, stderr)
            result = json.loads(report.read_bytes())
            assert result['status'] == 'requested-stop'
            assert result['measurement_complete'] is False
            assert result['backlog']['unacknowledged_bytes'] == 0
        assert sum(json.loads(p.read_bytes())['acknowledgements'] for p in reports) == len(store.segments(source.stream_id))
        assert subprocess.run([*base_command, '--report', str(reports[0])],
            capture_output=True, timeout=5).returncode == 65
        receipt = json.loads((source.directory / 'archive-terminal-receipt.json').read_bytes())
        assert list(storage.iter_archive_records(archive, source.stream_id,
            expected_terminal_sha256=receipt['terminal_sha256'])) == [b'actual-process'] * 31
    finally:
        for child in children:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=5)


def test_ready_is_sent_after_initialization_and_immediate_stop_has_a_clean_report(tmp_path):
    store,archive=setup(tmp_path)
    configuration=dict(schema_version='ambit.observer-delivery-configuration/v0.1',
        spool=str(store.root),archive=str(archive.root),lease_seconds=60,poll_seconds=.01)
    raw=(json.dumps(configuration,sort_keys=True,separators=(',',':'))+'\n').encode()
    config=tmp_path/'ready-configuration.json';config.write_bytes(raw);config.chmod(0o400)
    marker,release=tmp_path/'initializing',tmp_path/'release'
    report=tmp_path/'ready-report.json'
    read_fd,write_fd=os.pipe()
    root=Path(__file__).resolve().parents[2]
    command=[sys.executable,'-I','-S','-c','''
import sys,time
from pathlib import Path
sys.path.insert(0,sys.argv.pop(1))
marker,release=map(Path,(sys.argv.pop(1),sys.argv.pop(1)))
from src.ambit import observer_delivery_worker as worker
Original=worker.DeliveryWorker
class HeldInitialization(Original):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        marker.write_text('initialization-held')
        deadline=time.monotonic()+10
        while not release.exists():
            if time.monotonic()>deadline: raise TimeoutError('test startup release missing')
            time.sleep(.01)
worker.DeliveryWorker=HeldInitialization
raise SystemExit(worker.main(sys.argv[1:]))
''',str(root),str(marker),str(release),'--configuration',str(config),
        '--configuration-sha256',hashlib.sha256(raw).hexdigest(),'--report',str(report),
        '--trusted-uid',str(os.geteuid()),'--ready-fd',str(write_fd)]
    child=subprocess.Popen(command,pass_fds=(write_fd,),stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    os.close(write_fd)
    try:
        deadline=time.monotonic()+10
        while not marker.exists():
            assert child.poll() is None,child.communicate(timeout=2)
            assert time.monotonic()<deadline,'worker did not initialize'
            time.sleep(.01)
        assert not select.select([read_fd],[],[],0)[0], 'readiness preceded completed initialization'
        release.write_text('continue')
        assert select.select([read_fd],[],[],10)[0], 'worker did not confirm readiness'
        assert os.read(read_fd,4096)==b'ambit-observer-delivery-ready-v0.1\n'
        child.terminate()
        stdout,stderr=child.communicate(timeout=5)
        assert child.returncode==0,(stdout,stderr)
        assert json.loads(report.read_bytes())['status']=='requested-stop'
    finally:
        os.close(read_fd)
        if child.poll() is None:child.kill()
        child.wait(timeout=5)


def test_bad_configuration_pin_refuses_start_without_creating_storage(tmp_path):
    config = tmp_path / 'configuration.json'
    value = dict(schema_version='ambit.observer-delivery-configuration/v0.1',
        spool=str(tmp_path / 'never-spool'), archive=str(tmp_path / 'never-archive'),
        lease_seconds=60, poll_seconds=0.01)
    config.write_text(json.dumps(value, sort_keys=True, separators=(',', ':')) + '\n')
    config.chmod(0o400)
    report = tmp_path / 'never-report.json'
    result = subprocess.run([sys.executable, '-m', 'src.ambit.observer_delivery_worker',
        '--configuration', str(config), '--configuration-sha256', '0' * 64,
        '--report', str(report), '--trusted-uid', str(os.geteuid())],
        capture_output=True, text=True, timeout=5)
    assert result.returncode == 65 and 'pin disagrees' in result.stderr
    assert not Path(value['spool']).exists() and not Path(value['archive']).exists()
    assert not report.exists()


def test_recovery_verification_and_verified_removal_cannot_race(tmp_path, monkeypatch):
    store, archive = setup(tmp_path)
    source = writer(store, [b'important'])
    assert storage.deliver_once(store, archive)['status'] == 'acknowledged'
    payload = store.payload_path(store.segments(source.stream_id)[0]['descriptor'])
    original = storage._verify_payload
    verifying = threading.Event()
    release = threading.Event()
    removal_started = threading.Event()
    removal_done = threading.Event()

    def paused_verification(path, descriptor, uid):
        if path == payload and not verifying.is_set():
            verifying.set()
            assert release.wait(5)
        return original(path, descriptor, uid)

    def remove():
        removal_started.set()
        try:
            return storage.reclaim_acknowledged(store, archive)
        finally:
            removal_done.set()

    monkeypatch.setattr(storage, '_verify_payload', paused_verification)
    with ThreadPoolExecutor(max_workers=2) as executor:
        recovery = executor.submit(store.recover)
        try:
            assert verifying.wait(5)
            retention = executor.submit(remove)
            assert removal_started.wait(5)
            assert not removal_done.wait(0.2)
            assert payload.is_file()
        finally:
            release.set()
        assert recovery.result(timeout=5)['unfinished_streams'] == []
        assert retention.result(timeout=5)[0]['status'] == 'reclaimed'


def test_current_capture_terminals_progress_alongside_persistent_backlog(tmp_path):
    store, archive = setup(tmp_path)
    old = [writer(store, []) for _ in range(12)]
    with store.connection() as db:
        boundary = db.execute("SELECT MAX(rowid) FROM streams").fetchone()[0]
    current = [writer(store, []) for _ in range(3)]
    worker = DeliveryWorker(store, archive, new_streams_after=boundary)
    for _ in range(6):
        worker.step()
    assert all((s.directory / "archive-terminal-receipt.json").is_file() for s in current)
    assert (old[0].directory / "archive-terminal-receipt.json").is_file()
    assert not (old[-1].directory / "archive-terminal-receipt.json").exists()
