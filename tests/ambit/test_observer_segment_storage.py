"""Real files, concurrent transfers and process death for the storage boundary."""
import hashlib
import json
import os
from concurrent.futures import ThreadPoolExecutor
import subprocess
import struct
import sys
import threading
import time
import uuid

import pytest

from src.ambit import observer_segment_storage as storage


def identity(channel='process'):
    return dict(source_host='native-host', boot_id=str(uuid.uuid4()),
        producer_instance_id=str(uuid.uuid4()), channel=channel,
        capture_session_id='fixture-session', source_context_sha256=hashlib.sha256(b'fixture-only-native-context').hexdigest(),
        storage_generation_id=str(uuid.uuid4()))


def setup(tmp_path):
    return storage.SegmentStore(tmp_path/'local', trusted_uid=os.geteuid()), storage.FilesystemArchive(
        tmp_path/'remote', trusted_uid=os.geteuid())


def drain(store, archive):
    results=[]
    while True:
        result=storage.deliver_once(store, archive)
        if result['status']=='idle': return results
        assert result['status']=='acknowledged', result
        results.append(result)


def finish(store, archive, stream):
    drain(store, archive)
    return storage.publish_stream_terminal(store, archive, stream)


def test_rollover_continues_past_segment_limit_and_keeps_identical_occurrences(tmp_path):
    store, archive=setup(tmp_path)
    records=[b'same-event']*31+[b'entry', b'return']
    writer=storage.SegmentWriter(store, identity(), context_payload=b'fixture-only-native-context',segment_bytes=64, interval_seconds=30)
    for record in records: writer.append(record)
    terminal=writer.close()
    assert terminal['segment_count']>1 and terminal['record_count']==len(records)
    pin=finish(store, archive, writer.stream_id)
    assert list(storage.iter_archive_records(archive, writer.stream_id, expected_terminal_sha256=pin))==records
    assert all(item['status']=='reclaimed' for item in storage.reclaim_acknowledged(store, archive))
    assert not list((store.root/'streams'/writer.stream_id).glob('*.data'))
    store.root.rename(tmp_path/'retained-local')
    assert list(storage.iter_archive_records(archive, writer.stream_id, expected_terminal_sha256=pin))==records
    assert terminal['measurement_complete'] is False


def test_batched_appends_keep_framing_multiplicity_and_segment_ranges(tmp_path):
    store, archive = setup(tmp_path)
    writer = storage.SegmentWriter(store, identity(), context_payload=b'fixture-only-native-context',
        segment_bytes=1024, interval_seconds=30)
    records = [b'repeated'] * 125 + [b'z' * 1500] + [b'a', b'b'] * 100
    writer.append_many(records)
    terminal = writer.close()
    assert writer.write_batches < len(records) // 4
    assert terminal['record_count'] == len(records)
    pin = finish(store, archive, writer.stream_id)
    assert list(storage.iter_archive_records(archive, writer.stream_id,
        expected_terminal_sha256=pin)) == records
    ranges = store.segments(writer.stream_id)
    assert sum(row['descriptor']['record_count'] for row in ranges) == len(records)


def test_bad_batch_is_refused_before_any_records_are_admitted(tmp_path):
    store, _ = setup(tmp_path)
    writer = storage.SegmentWriter(store, identity(), context_payload=b'fixture-only-native-context')
    try:
        with pytest.raises(ValueError):
            writer.append_many([b'valid', b''])
        assert writer.count == 0 and writer.fd is None
    finally:
        writer.abort()


def test_time_trigger_closes_file_without_ending_recording(tmp_path):
    store, archive=setup(tmp_path)
    writer=storage.SegmentWriter(store, identity(), context_payload=b'fixture-only-native-context',segment_bytes=4096, interval_seconds=2)
    writer.append(b'first')
    assert writer.rotate_if_due(now=writer.opened_at+3) is True
    writer.append(b'next')
    terminal=writer.close()
    assert terminal['segment_count']==2
    pin=finish(store, archive, writer.stream_id)
    assert list(storage.iter_archive_records(archive, writer.stream_id, expected_terminal_sha256=pin))==[b'first',b'next']


def test_multiple_nodes_and_sensors_transfer_concurrently_without_cross_stream_overwrite(tmp_path):
    store, archive=setup(tmp_path)
    expected={}
    for rank in range(8):
        context=identity('filesystem' if rank%2 else 'network')
        context['source_host']='node-'+str(rank//2)
        writer=storage.SegmentWriter(store,context,context_payload=b'fixture-only-native-context',segment_bytes=64,interval_seconds=30)
        records=[b'identical-payload', str(rank).encode()]*12
        for record in records: writer.append(record)
        writer.close(); expected[writer.stream_id]=records
    def concurrent_drain(_):
        deadline=time.monotonic()+30
        while time.monotonic()<deadline:
            result=storage.deliver_once(store,archive)
            if result['status']=='retry-pending':
                # A busy immutable-metadata lock is ordinary rescheduling,
                # not a successful transfer or permission to drop a record.
                assert result['error_type']=='BlockingIOError',result
            else:
                assert result['status'] in ('acknowledged','idle'),result
            states=store.status()['states']
            if not states.get('pending',0) and not states.get('leased',0):
                return
            if result['status']!='acknowledged':time.sleep(.01)
        pytest.fail('concurrent transfer did not drain retained queue: '+str(store.status()))
    with ThreadPoolExecutor(max_workers=4) as workers:
        list(workers.map(concurrent_drain,range(4)))
    for stream,records in expected.items():
        pin=storage.publish_stream_terminal(store,archive,stream)
        assert list(storage.iter_archive_records(archive,stream,expected_terminal_sha256=pin))==records


def test_transfer_failure_keeps_payload_and_backoff_then_recovers(tmp_path,monkeypatch):
    store,archive=setup(tmp_path)
    writer=storage.SegmentWriter(store,identity(),context_payload=b'fixture-only-native-context',segment_bytes=64,interval_seconds=30)
    writer.append(b'important'); writer.close()
    original=archive.accept
    monkeypatch.setattr(archive,'accept',lambda *a,**k:(_ for _ in ()).throw(OSError(28,'archive disk full')))
    result=storage.deliver_once(store,archive,now=100)
    assert result['status']=='retry-pending'
    assert storage.deliver_once(store,archive,now=100)['status']=='idle'
    assert list((store.root/'streams'/writer.stream_id).glob('*.data'))
    assert storage.reclaim_acknowledged(store,archive)==[]
    monkeypatch.setattr(archive,'accept',original)
    assert storage.deliver_once(store,archive,now=1000)['status']=='acknowledged'
    pin=storage.publish_stream_terminal(store,archive,writer.stream_id)
    assert list(storage.iter_archive_records(archive,writer.stream_id,expected_terminal_sha256=pin))==[b'important']


def test_lost_acknowledgement_retries_same_segment_without_duplicate_records(tmp_path,monkeypatch):
    store,archive=setup(tmp_path)
    writer=storage.SegmentWriter(store,identity(),context_payload=b'fixture-only-native-context',segment_bytes=64,interval_seconds=30)
    writer.append(b'once'); writer.close()
    original=archive.accept
    def ack_lost(*args,**kwargs):
        original(*args,**kwargs)
        raise ConnectionError('acknowledgement lost after durable commit')
    monkeypatch.setattr(archive,'accept',ack_lost)
    assert storage.deliver_once(store,archive,now=100)['status']=='retry-pending'
    monkeypatch.setattr(archive,'accept',original)
    assert storage.deliver_once(store,archive,now=1000)['status']=='acknowledged'
    pin=storage.publish_stream_terminal(store,archive,writer.stream_id)
    assert list(storage.iter_archive_records(archive,writer.stream_id,expected_terminal_sha256=pin))==[b'once']


def test_corrupt_archive_prevents_local_reclamation(tmp_path):
    store,archive=setup(tmp_path)
    writer=storage.SegmentWriter(store,identity(),context_payload=b'fixture-only-native-context',segment_bytes=64,interval_seconds=30)
    writer.append(b'keep-local'); writer.close(); drain(store,archive)
    payload=next((archive.root/'streams'/writer.stream_id).glob('*/payload'))
    payload.chmod(0o600); payload.write_bytes(b'changed')
    with pytest.raises(ValueError): storage.reclaim_acknowledged(store,archive)
    assert list((store.root/'streams'/writer.stream_id).glob('*.data'))


def test_archive_rejects_different_content_at_existing_logical_segment(tmp_path):
    store,archive=setup(tmp_path)
    writer=storage.SegmentWriter(store,identity(),context_payload=b'fixture-only-native-context',segment_bytes=64,interval_seconds=30)
    writer.append(b'original'); writer.close(); drain(store,archive)
    payload=next((archive.root/'streams'/writer.stream_id).glob('*/payload'))
    before=payload.read_bytes()
    row=store.segments(writer.stream_id)[0]
    altered=struct.pack('!Q',9)+b'different'
    source=store.payload_path(row['descriptor'])
    source.chmod(0o600);source.write_bytes(altered);source.chmod(0o400)
    changed=dict(row['descriptor'],payload_sha256=hashlib.sha256(altered).hexdigest(),bytes=len(altered))
    with pytest.raises(ValueError): archive.accept(source,changed)
    assert payload.read_bytes()==before


def test_crashed_writer_keeps_sealed_prefix_and_explicit_unfinished_tail(tmp_path):
    store,archive=setup(tmp_path)
    context=identity()
    code='''import json,os,sys,time
from pathlib import Path
from src.ambit.observer_segment_storage import SegmentStore,SegmentWriter
s=SegmentStore(Path(sys.argv[1]),trusted_uid=os.geteuid())
w=SegmentWriter(s,json.loads(sys.argv[2]),context_payload=b'fixture-only-native-context',segment_bytes=64,interval_seconds=30)
w.append(b'closed-prefix');w.rotate_if_due(now=w.opened_at+31)
w.append(b'unfinished-tail')
print(w.stream_id,flush=True)
time.sleep(60)
'''
    child=subprocess.Popen([sys.executable,'-c',code,str(store.root),json.dumps(context)],
        stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    try:
        stream=child.stdout.readline().strip()
        assert len(stream)==64
        child.kill(); child.wait(timeout=5)
    finally:
        if child.poll() is None: child.kill();child.wait(timeout=5)
    recovered=storage.SegmentStore(store.root,trusted_uid=os.geteuid())
    report=recovered.recover()
    assert stream in report['unfinished_streams']
    assert list((store.root/'streams'/stream).glob('*.partial'))
    drain(recovered,archive)
    with pytest.raises(ValueError,match='terminal'):
        storage.publish_stream_terminal(recovered,archive,stream)


def test_recover_descriptor_published_before_queue_commit(tmp_path,monkeypatch):
    store,archive=setup(tmp_path)
    writer=storage.SegmentWriter(store,identity(),context_payload=b'fixture-only-native-context',segment_bytes=64,interval_seconds=30)
    writer.append(b'durable-before-ledger')
    original=store.enqueue
    monkeypatch.setattr(store,'enqueue',lambda *a,**k:(_ for _ in ()).throw(OSError('ledger unavailable')))
    with pytest.raises(OSError): writer.close()
    writer.abort()
    monkeypatch.setattr(store,'enqueue',original)
    report=store.recover()
    assert report['requeued_segments']==1
    assert storage.deliver_once(store,archive)['status']=='acknowledged'
    assert list((store.root/'streams'/writer.stream_id).glob('*.data'))


def test_symlink_spool_is_refused_before_ledger_creation(tmp_path):
    real=tmp_path/'real';real.mkdir(mode=0o700)
    alias=tmp_path/'alias';alias.symlink_to(real,target_is_directory=True)
    with pytest.raises((ValueError,OSError)):
        storage.SegmentStore(alias,trusted_uid=os.geteuid())
    assert not (real/'delivery.sqlite3').exists()


def test_local_closed_payloads_are_reclaimed_while_same_writer_keeps_recording(tmp_path):
    store,archive=setup(tmp_path)
    writer=storage.SegmentWriter(store,identity(),context_payload=b'fixture-only-native-context',segment_bytes=64,interval_seconds=30)
    records=[]
    for batch in range(12):
        for i in range(5):
            record=f'event-{batch}-{i}'.encode();records.append(record);writer.append(record)
        drain(store,archive)
        storage.reclaim_acknowledged(store,archive)
        assert not list(writer.directory.glob('*.data'))
        assert writer.fd is not None
    writer.close();pin=finish(store,archive,writer.stream_id)
    assert list(storage.iter_archive_records(archive,writer.stream_id,expected_terminal_sha256=pin))==records


def test_expired_transfer_cannot_erase_newer_acknowledgement(tmp_path,monkeypatch):
    store,archive=setup(tmp_path)
    writer=storage.SegmentWriter(store,identity(),context_payload=b'fixture-only-native-context',segment_bytes=64,interval_seconds=30)
    writer.append(b'one');writer.close()
    entered=threading.Event();release=threading.Event();original=archive.accept
    def delayed(*args,**kwargs):
        if threading.current_thread().name.startswith('old-transfer'):
            entered.set();assert release.wait(10)
        return original(*args,**kwargs)
    monkeypatch.setattr(archive,'accept',delayed)
    with ThreadPoolExecutor(max_workers=1,thread_name_prefix='old-transfer') as pool:
        old=pool.submit(storage.deliver_once,store,archive,now=100,lease_seconds=1)
        try:
            assert entered.wait(5)
            assert storage.deliver_once(store,archive,now=102)['status']=='acknowledged'
        finally: release.set()
        assert old.result(timeout=10)['status']=='lease-superseded'
    assert store.segments(writer.stream_id)[0]['state']=='acknowledged'


def test_concurrent_cleanup_only_removes_acknowledged_closed_files_once(tmp_path):
    store,archive=setup(tmp_path)
    writer=storage.SegmentWriter(store,identity(),context_payload=b'fixture-only-native-context',segment_bytes=64,interval_seconds=30)
    for _ in range(12):writer.append(b'same')
    writer.close();pin=finish(store,archive,writer.stream_id)
    with ThreadPoolExecutor(max_workers=3) as pool:
        results=list(pool.map(lambda _:storage.reclaim_acknowledged(store,archive),range(3)))
    assert sum(len(x) for x in results)==len(store.segments(writer.stream_id))
    assert list(storage.iter_archive_records(archive,writer.stream_id,expected_terminal_sha256=pin))==[b'same']*12


def test_unknown_ledger_schema_is_refused_without_resetting_delivery_metadata(tmp_path):
    store,_=setup(tmp_path)
    with store.connection() as db: db.execute('PRAGMA user_version=9')
    with pytest.raises(ValueError,match='unsupported delivery ledger schema'):
        storage.SegmentStore(store.root,trusted_uid=os.geteuid())
    with store.connection() as db:
        assert db.execute('PRAGMA user_version').fetchone()[0]==9


def test_short_write_failure_keeps_an_unfinished_tail_without_publishing_success(tmp_path,monkeypatch):
    store,_=setup(tmp_path)
    writer=storage.SegmentWriter(store,identity(),context_payload=b'fixture-only-native-context',segment_bytes=64,interval_seconds=30)
    original=os.write;calls=0
    def short_then_fail(fd,data):
        nonlocal calls
        if fd!=writer.fd:return original(fd,data)
        calls+=1
        if calls==1:return original(fd,data[:3])
        raise OSError(28,'local disk full after partial header')
    monkeypatch.setattr(storage.os,'write',short_then_fail)
    with pytest.raises(OSError):writer.append(b'must-not-be-admitted')
    writer.abort()
    assert next(writer.directory.glob('*.partial')).read_bytes()
    assert not list(writer.directory.glob('*.data'))
    assert not (writer.directory/'terminal.json').exists()
    assert store.segments(writer.stream_id)==[]


def test_process_crash_after_archive_commit_recovers_expired_queue_lease(tmp_path):
    store,archive=setup(tmp_path)
    writer=storage.SegmentWriter(store,identity(),context_payload=b'fixture-only-native-context',segment_bytes=64,interval_seconds=30)
    writer.append(b'recover-delivery');writer.close()
    code='''import os,sys,time
from pathlib import Path
from src.ambit.observer_segment_storage import SegmentStore,FilesystemArchive,deliver_once
s=SegmentStore(Path(sys.argv[1]),trusted_uid=os.geteuid())
a=FilesystemArchive(Path(sys.argv[2]),trusted_uid=os.geteuid())
original=a.accept
def committed(*args,**kwargs):
    result=original(*args,**kwargs)
    print('committed-before-local-ack',flush=True)
    time.sleep(60)
    return result
a.accept=committed
deliver_once(s,a,now=100,lease_seconds=1)
'''
    child=subprocess.Popen([sys.executable,'-c',code,str(store.root),str(archive.root)],
        stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    try:
        assert child.stdout.readline().strip()=='committed-before-local-ack'
        child.kill();child.wait(timeout=5)
    finally:
        if child.poll() is None:child.kill();child.wait(timeout=5)
    assert storage.deliver_once(store,archive,now=102)['status']=='acknowledged'
    pin=storage.publish_stream_terminal(store,archive,writer.stream_id)
    storage.reclaim_acknowledged(store,archive)
    assert list(storage.iter_archive_records(archive,writer.stream_id,expected_terminal_sha256=pin))==[b'recover-delivery']


def test_storage_restart_does_not_invent_a_new_native_producer_identity(tmp_path):
    store,_=setup(tmp_path)
    native=identity()
    first=storage.SegmentWriter(store,native,context_payload=b'fixture-only-native-context',segment_bytes=64,interval_seconds=30)
    first.append(b'before');first.abort()
    restarted=dict(native,storage_generation_id=str(uuid.uuid4()))
    second=storage.SegmentWriter(store,restarted,context_payload=b'fixture-only-native-context',segment_bytes=64,interval_seconds=30)
    second.append(b'after');second.close()
    assert first.stream_id!=second.stream_id
    assert first.context['producer_instance_id']==second.context['producer_instance_id']
    assert first.context['source_context_sha256']==second.context['source_context_sha256']
    assert first.stream_id in store.recover()['unfinished_streams']


def test_native_context_must_be_retained_as_bytes_not_only_a_claimed_hash(tmp_path):
    store,archive=setup(tmp_path)
    writer=storage.SegmentWriter(store,identity(),context_payload=b'fixture-only-native-context',
        segment_bytes=64,interval_seconds=30)
    writer.append(b'event');writer.close()
    native=writer.directory/'source-context.bin'
    native.chmod(0o600);native.write_bytes(b'changed-context')
    assert storage.deliver_once(store,archive)['status']=='retry-pending'
    assert storage.reclaim_acknowledged(store,archive)==[]
    assert list(writer.directory.glob('*.data'))


def test_empty_stream_retains_context_and_does_not_claim_measurement_completeness(tmp_path):
    store,archive=setup(tmp_path)
    writer=storage.SegmentWriter(store,identity(),context_payload=b'fixture-only-native-context',
        segment_bytes=64,interval_seconds=30)
    terminal=writer.close()
    pin=storage.publish_stream_terminal(store,archive,writer.stream_id)
    assert terminal['record_count']==0 and terminal['segment_count']==0
    assert terminal['measurement_complete'] is False
    assert list(storage.iter_archive_records(archive,writer.stream_id,expected_terminal_sha256=pin))==[]


def test_recovery_skips_a_live_writer_and_recovers_data_closed_before_descriptor(tmp_path,monkeypatch):
    store,archive=setup(tmp_path)
    writer=storage.SegmentWriter(store,identity(),context_payload=b'fixture-only-native-context',
        segment_bytes=64,interval_seconds=30)
    writer.append(b'closed-data')
    assert writer.stream_id in store.recover()['active_streams']
    original=storage._write_new
    def fail_descriptor(path,payload):
        if path.name.endswith('.segment.json'):raise OSError('crash before descriptor publication')
        return original(path,payload)
    monkeypatch.setattr(storage,'_write_new',fail_descriptor)
    with pytest.raises(OSError):writer.close()
    writer.abort();monkeypatch.setattr(storage,'_write_new',original)
    assert list(writer.directory.glob('*.data'))
    assert not list(writer.directory.glob('*.segment.json'))
    report=store.recover()
    assert report['requeued_segments']==1 and writer.stream_id in report['unfinished_streams']
    assert storage.deliver_once(store,archive)['status']=='acknowledged'
    with pytest.raises(ValueError,match='terminal'):
        storage.publish_stream_terminal(store,archive,writer.stream_id)
