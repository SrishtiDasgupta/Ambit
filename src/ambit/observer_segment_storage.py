"""Segmented raw-record storage with a per-host durable delivery ledger.

Native event bytes are framed, never interpreted as workflow membership. The
SQLite ledger stores delivery metadata, not event payloads. Collectors call the
writer; background workers call delivery. This module has no workload handles.
"""
from __future__ import annotations

from collections.abc import Callable, Iterator
from collections import deque
from bisect import bisect_right
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import stat
import struct
import threading
import time
import uuid

from .observer_storage_io import read_bytes as _read, write_new as _write_new
from .observer_storage_io import valid_digest as _pin, open_regular as _open
from .observer_archive_publication import publish_archive_metadata
from .slurm_observer_service import _canonical, _directory, _identity

SCHEMA = 'ambit.observer-segment/v0.1'
TERMINAL = 'ambit.observer-storage-terminal/v0.1'
MAX_RECORD = 4*1024*1024
_CONTEXT = {'source_host','boot_id','producer_instance_id','channel',
            'capture_session_id','source_context_sha256','storage_generation_id'}


def _hash(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _sync(directory: Path) -> None:
    fd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try: os.fsync(fd)
    finally: os.close(fd)


def _private(directory: Path, uid: int) -> None:
    parent=_directory(directory.parent,uid)
    try:
        try: os.mkdir(directory.name,0o700,dir_fd=parent)
        except FileExistsError: pass
    finally: os.close(parent)
    fd=_directory(directory,uid)
    try:
        info=os.fstat(fd)
        if info.st_uid!=uid or stat.S_IMODE(info.st_mode)!=0o700:
            raise ValueError('storage directory is not private and owned')
    finally: os.close(fd)
    _sync(directory.parent)


def _same(path: Path, payload: bytes, uid: int) -> None:
    try: _write_new(path,payload)
    except FileExistsError:
        # Exclusive atomic metadata publication exposes only a single final
        # link. Unexplained aliases remain unsafe, including old crash artifacts.
        actual=_read(path,uid)
        if actual!=payload: raise ValueError('conflicting immutable storage object')


def _context(context: dict) -> str:
    if (not isinstance(context,dict) or set(context)!=_CONTEXT
            or any(not isinstance(context[k],str) or not 1<=len(context[k])<=256
                   or re.fullmatch('[A-Za-z0-9_.:-]+',context[k]) is None for k in _CONTEXT)
            or not _pin(context['source_context_sha256'])):
        raise ValueError('invalid storage source context')
    try:
        if str(uuid.UUID(context['boot_id']))!=context['boot_id']: raise ValueError
        if str(uuid.UUID(context['storage_generation_id']))!=context['storage_generation_id']:raise ValueError
    except (ValueError,AttributeError) as error:
        raise ValueError('invalid source boot or storage generation identity') from error
    return _hash(_canonical(context))


def _descriptor(value: dict) -> dict:
    keys={'schema_version','stream_id','ordinal','first_record','record_count',
          'bytes','payload_sha256','source_context','measurement_complete'}
    if (not isinstance(value,dict) or set(value)!=keys or value['schema_version']!=SCHEMA
            or value['stream_id']!=_context(value['source_context'])
            or not _pin(value['payload_sha256']) or value['measurement_complete'] is not False
            or any(type(value[k]) is not int or not 0<=value[k]<2**63
                   for k in ('ordinal','first_record','record_count','bytes'))
            or value['record_count']<1 or value['bytes']<8*value['record_count']):
        raise ValueError('invalid segment descriptor')
    return value


def _terminal(value: dict) -> dict:
    keys={'schema_version','stream_id','source_context','segment_count','record_count',
          'measurement_complete','segments'}
    if (not isinstance(value,dict) or set(value)!=keys or value['schema_version']!=TERMINAL
            or value['stream_id']!=_context(value['source_context'])
            or value['measurement_complete'] is not False
            or any(type(value[k]) is not int or not 0<=value[k]<2**63
                   for k in ('segment_count','record_count'))
            or not isinstance(value['segments'],list) or len(value['segments'])!=value['segment_count']):
        raise ValueError('invalid storage stream terminal')
    for ordinal,reference in enumerate(value['segments']):
        if (not isinstance(reference,dict) or set(reference)!={'ordinal','descriptor_sha256'}
                or type(reference['ordinal']) is not int or reference['ordinal']!=ordinal
                or not _pin(reference['descriptor_sha256'])):
            raise ValueError('invalid terminal segment range')
    return value


def _frame_details(path: Path, uid: int) -> tuple[str,int,int]:
    fd=_open(path,uid)
    try:
        before=os.fstat(fd);records=0;digest=hashlib.sha256()
        with os.fdopen(os.dup(fd),'rb') as source:
            while True:
                header=source.read(8)
                if not header: break
                if len(header)!=8: raise ValueError('incomplete storage record header')
                length=struct.unpack('!Q',header)[0]
                if not 1<=length<=MAX_RECORD: raise ValueError('invalid storage record length')
                digest.update(header)
                while length:
                    payload=source.read(min(length,1024*1024))
                    if not payload: raise ValueError('incomplete storage record')
                    digest.update(payload);length-=len(payload)
                records+=1
        if _identity(before)!=_identity(os.fstat(fd)):
            raise ValueError('storage bytes changed while reading')
        return digest.hexdigest(),before.st_size,records
    finally:os.close(fd)


def _verify_payload(path: Path, descriptor: dict, uid: int) -> None:
    descriptor=_descriptor(descriptor)
    if _frame_details(path,uid)!=(descriptor['payload_sha256'],descriptor['bytes'],descriptor['record_count']):
        raise ValueError('storage frame count or payload bytes disagree')


@contextmanager
def _stream_bootstrap_guard(root: Path, uid: int) -> Iterator[None]:
    """Publish directory/owner-lock together to recovery, never serialize records."""
    lock = os.open(root / 'stream-bootstrap.lock',
        os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        info = os.fstat(lock)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != uid
                or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) != 0o600):
            raise ValueError('unsafe stream bootstrap lock')
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield
    finally:
        os.close(lock)


@contextmanager
def _retention_guard(path: Path, uid: int) -> Iterator[None]:
    """Serialize recovery reads with verified local payload removal."""
    lock=os.open(path.with_suffix('.retention.lock'),os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    try:
        info=os.fstat(lock)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid!=uid
                or info.st_nlink!=1 or info.st_mode&0o022):
            raise ValueError('unsafe retention lock')
        fcntl.flock(lock,fcntl.LOCK_EX)
        yield
    finally:os.close(lock)


def _reject_network_ledger(root: Path) -> None:
    """SQLite bookkeeping is per-host; never place it on a shared network mount."""
    mounts=Path('/proc/self/mountinfo')
    if not mounts.is_file(): return  # Portable tests do not qualify a production mount.
    candidates=[]
    for row in mounts.read_text().splitlines():
        left,right=row.split(' - ',1)
        target=re.sub(r'\\([0-7]{3})',lambda m:chr(int(m[1],8)),left.split()[4])
        if root==Path(target) or Path(target) in root.parents:
            candidates.append((len(Path(target).parts),right.split()[0]))
    if not candidates: raise ValueError('cannot establish ledger mount type')
    kind=max(candidates)[1]
    if kind in {'nfs','nfs4','cifs','smb3','9p'} or kind.startswith('fuse.'):
        raise ValueError('delivery ledger requires local storage, not a network filesystem')


class SegmentStore:
    """One node's protected spool and small transactional delivery metadata."""

    def __init__(self, root: Path, *, trusted_uid: int = 0) -> None:
        if type(trusted_uid) is not int or trusted_uid!=os.geteuid():
            raise ValueError('storage process and trusted owner disagree')
        self.root,self.uid=root,trusted_uid
        _private(root,self.uid);_reject_network_ledger(root)
        _private(root/'streams',self.uid)
        self.database=root/'delivery.sqlite3'
        try:
            fd=os.open(self.database,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600)
            os.close(fd);_sync(root)
        except FileExistsError:
            fd=_open(self.database,self.uid);os.close(fd)
        with self.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            version=db.execute('PRAGMA user_version').fetchone()[0]
            if version not in (0,1): raise ValueError('unsupported delivery ledger schema')
            if version==0:
                if db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchone():
                    raise ValueError('unversioned nonempty delivery ledger')
                db.execute('CREATE TABLE streams(id TEXT PRIMARY KEY, context TEXT NOT NULL)')
                db.execute('''CREATE TABLE segments(
                stream TEXT NOT NULL REFERENCES streams(id), ordinal INTEGER NOT NULL,
                descriptor TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'pending',
                attempts INTEGER NOT NULL DEFAULT 0, ready_at REAL NOT NULL DEFAULT 0,
                token TEXT, lease_until REAL, receipt TEXT, last_error TEXT,
                PRIMARY KEY(stream,ordinal))''')
                db.execute('CREATE INDEX delivery_ready ON segments(state,ready_at,lease_until)')
                db.execute('PRAGMA user_version=1')
            db.execute('COMMIT')

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        # No long-lived connections shared between processes/threads; no event
        # payload transactions. Rollback journaling avoids WAL shared-memory
        # requirements and keeps metadata write transactions short.
        fd=_open(self.database,self.uid);os.close(fd)
        db=sqlite3.connect(self.database,timeout=10,isolation_level=None)
        db.row_factory=sqlite3.Row
        try:
            if db.execute('PRAGMA journal_mode').fetchone()[0]!='delete':
                raise ValueError('unsupported delivery ledger journal mode')
            db.execute('PRAGMA synchronous=EXTRA')
            db.execute('PRAGMA foreign_keys=ON')
            if (db.execute('PRAGMA synchronous').fetchone()[0]!=3
                    or db.execute('PRAGMA foreign_keys').fetchone()[0]!=1):
                raise ValueError('delivery ledger durability or integrity settings unavailable')
            yield db
        finally: db.close()

    def payload_path(self, descriptor: dict) -> Path:
        value=_descriptor(descriptor)
        return self.root/'streams'/value['stream_id']/f'{value["ordinal"]:020d}.data'

    def enqueue(self, descriptor: dict) -> None:
        descriptor=_descriptor(descriptor)
        # The writer has already synced and hashed this payload. Queueing is a
        # metadata operation; full byte/framing checks happen in delivery workers
        # before archive acceptance. A pending row is not a validity claim.
        fd=_open(self.payload_path(descriptor),self.uid)
        try:
            if os.fstat(fd).st_size!=descriptor['bytes']:
                raise ValueError('queued payload length disagrees')
        finally:os.close(fd)
        text=_canonical(descriptor).decode()
        with self.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            old=db.execute('SELECT descriptor FROM segments WHERE stream=? AND ordinal=?',
                (descriptor['stream_id'],descriptor['ordinal'])).fetchone()
            if old and old['descriptor']!=text:
                raise ValueError('segment identity reused for different content')
            db.execute('INSERT OR IGNORE INTO segments(stream,ordinal,descriptor) VALUES(?,?,?)',
                (descriptor['stream_id'],descriptor['ordinal'],text))
            db.execute('COMMIT')

    def segments(self, stream: str) -> list[dict]:
        if not _pin(stream): raise ValueError('invalid stream identity')
        with self.connection() as db:
            rows=db.execute('SELECT * FROM segments WHERE stream=? ORDER BY ordinal',(stream,)).fetchall()
        return [dict(row,descriptor=json.loads(row['descriptor'])) for row in rows]

    def status(self) -> dict:
        """Administrative backlog and capacity, never workflow or trace quality."""
        counts={};sizes={}
        with self.connection() as db:
            for row in db.execute('SELECT state,descriptor FROM segments'):
                state=row['state'];counts[state]=counts.get(state,0)+1
                sizes[state]=sizes.get(state,0)+json.loads(row['descriptor'])['bytes']
        space=os.statvfs(self.root)
        return {'states':counts,'bytes_by_state':sizes,
                'unacknowledged_bytes':sum(sizes.get(k,0) for k in ('pending','leased')),
                'available_bytes':space.f_bavail*space.f_frsize,
                'measurement_complete':False}

    def recover(self) -> dict:
        requeued=0;unfinished=[];active=[]
        with _stream_bootstrap_guard(self.root, self.uid):
            directories = sorted((self.root/'streams').iterdir())
        for directory in directories:
            owner = -1
            try:
                with _stream_bootstrap_guard(self.root, self.uid):
                    fd=_directory(directory,self.uid);os.close(fd)
                    owner=os.open(directory/'writer.lock',os.O_RDWR|os.O_NOFOLLOW)
                    info=os.fstat(owner)
                    if (not stat.S_ISREG(info.st_mode) or info.st_uid!=self.uid or
                            info.st_nlink!=1 or info.st_mode&0o022):raise ValueError('unsafe writer lock')
                    try:fcntl.flock(owner,fcntl.LOCK_EX|fcntl.LOCK_NB)
                    except BlockingIOError:
                        active.append(directory.name);continue
                # Release the namespace lock before reading/recovering payloads.
                requeued+=self._recover_closed(directory)
                if not (directory/'terminal.json').exists() or list(directory.glob('*.partial')):
                    unfinished.append(directory.name)
            finally:
                if owner >= 0: os.close(owner)
        return {'requeued_segments':requeued,'unfinished_streams':unfinished,'active_streams':active,
                'measurement_complete':False}

    def _recover_closed(self, directory: Path) -> int:
        context=json.loads(_read(directory/'context.json',self.uid))
        if _context(context)!=directory.name: raise ValueError('stream directory/context disagree')
        if _hash(_read(directory/'source-context.bin',self.uid,MAX_RECORD))!=context['source_context_sha256']:
            raise ValueError('recovered native context bytes disagree')
        with self.connection() as db:
            db.execute('INSERT OR IGNORE INTO streams(id,context) VALUES(?,?)',
                (directory.name,_canonical(context).decode()))
            old=db.execute('SELECT context FROM streams WHERE id=?',(directory.name,)).fetchone()
            if old['context']!=_canonical(context).decode():
                raise ValueError('recovered context disagrees with delivery ledger')
        numbers=set()
        for pattern,suffix in (('*.data','.data'),('*.segment.json','.segment.json')):
            for path in directory.glob(pattern):
                prefix=path.name[:-len(suffix)]
                if not re.fullmatch('[0-9]{20}',prefix):raise ValueError('invalid segment ordinal')
                numbers.add(int(prefix))
        first=0;requeued=0
        for expected,ordinal in enumerate(sorted(numbers)):
            if ordinal!=expected:raise ValueError('recovered segment ordinal gap')
            data=directory/f'{ordinal:020d}.data';meta=directory/f'{ordinal:020d}.segment.json'
            if not meta.exists():
                info=data.lstat();partial=data.with_suffix('.partial')
                if os.path.lexists(partial):
                    other=partial.lstat()
                    if ((info.st_dev,info.st_ino)!=(other.st_dev,other.st_ino)
                            or info.st_nlink!=2 or info.st_uid!=self.uid or stat.S_IMODE(info.st_mode)!=0o400):
                        raise ValueError('ambiguous crash-left segment aliases')
                    partial.unlink();_sync(directory)
                if stat.S_IMODE(data.lstat().st_mode)!=0o400:
                    raise ValueError('crash-left segment was not closed immutably')
                pin,size,count=_frame_details(data,self.uid)
                value=dict(schema_version=SCHEMA,stream_id=directory.name,ordinal=ordinal,
                    first_record=first,record_count=count,bytes=size,payload_sha256=pin,
                    source_context=context,measurement_complete=False)
                _write_new(meta,_canonical(_descriptor(value)))
            value=_descriptor(json.loads(_read(meta,self.uid)))
            if (value['stream_id']!=directory.name or value['ordinal']!=ordinal
                    or value['first_record']!=first):raise ValueError('recovered record range disagrees')
            first+=value['record_count']
            with _retention_guard(data,self.uid):
                with self.connection() as db:
                    present=db.execute('SELECT descriptor,state,receipt FROM segments WHERE stream=? AND ordinal=?',
                        (directory.name,ordinal)).fetchone()
                if present and present['descriptor']!=_canonical(value).decode():
                    raise ValueError('recovered descriptor disagrees with delivery ledger')
                if data.exists():_verify_payload(data,value,self.uid)
                elif not present or present['state'] not in ('acknowledged','reclaimed') or not present['receipt']:
                    raise ValueError('unacknowledged local payload is absent')
                if not present:self.enqueue(value);requeued+=1
        return requeued


class SegmentWriter:
    """One append owner per source generation; rollover never ends observation.

    The collection owner must call rotate_if_due from its timer/idle loop, as
    well as appending records. This class does not run an implicit timer thread.
    A crash-left active tail remains explicit; restart uses a new storage
    generation ID without changing the native producer identity. Optional local
    publication uses one ordered worker and at most two frozen segments; source
    closure and owner-lock release wait for publication, not just submission.
    """

    def __init__(self, store: SegmentStore, source_context: dict, *, context_payload: bytes,
                 segment_bytes: int = 16*1024*1024, interval_seconds: float = 30,
                 asynchronous_publication: bool = False) -> None:
        if (type(segment_bytes) is not int or not 32<=segment_bytes<=1024**3
                or type(interval_seconds) not in (int,float) or not math.isfinite(interval_seconds)
                or not 0<interval_seconds<=3600 or type(asynchronous_publication) is not bool):
            raise ValueError('invalid segment rollover settings')
        self.store,self.context=store,dict(source_context)
        self.stream_id=_context(self.context)
        if (not isinstance(context_payload,bytes) or not 1<=len(context_payload)<=MAX_RECORD
                or _hash(context_payload)!=self.context['source_context_sha256']):
            raise ValueError('native context bytes disagree with source context pin')
        self.directory=store.root/'streams'/self.stream_id
        # Reopening an existing generation is deliberately refused. Recover its
        # sealed prefix and report its unfinished tail, never append over it.
        self.owner_fd = None
        try:
            with _stream_bootstrap_guard(store.root, store.uid):
                self.directory.mkdir(mode=0o700)
                _sync(self.directory.parent)
                self.owner_fd=os.open(self.directory/'writer.lock',os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
                fcntl.flock(self.owner_fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            _write_new(self.directory/'context.json',_canonical(self.context))
            _write_new(self.directory/'source-context.bin',context_payload)
            with store.connection() as db:
                db.execute('INSERT INTO streams(id,context) VALUES(?,?)',
                    (self.stream_id,_canonical(self.context).decode()))
        except BaseException:
            if self.owner_fd is not None:
                os.close(self.owner_fd);self.owner_fd=None
            raise
        self.segment_bytes,self.interval=segment_bytes,float(interval_seconds)
        self.lock=threading.RLock();self.ordinal=0;self.count=0;self.segment_count=0
        self.fd=None;self.opened_at=time.monotonic();self.bytes=0;self.records=0
        self.closed=False;self.failed=False
        # Administrative timings only. No extra per-record I/O or event identity
        # is introduced; they cannot establish why a native record was lost.
        self.seal_count = 0
        self.maximum_seal_nanoseconds = 0
        self.maximum_sync_nanoseconds = 0
        self.maximum_enqueue_nanoseconds = 0
        self.write_batches = 0
        self.asynchronous_publication = asynchronous_publication
        self.publisher = (ThreadPoolExecutor(max_workers=1, thread_name_prefix='ambit-segment-publisher')
                          if asynchronous_publication else None)
        self.pending_publications = deque()
        self.publication_failed = threading.Event()
        self.maximum_pending_publications = 0
        self.maximum_publication_wait_nanoseconds = 0

    def _check_publications(self, *, wait: bool = False) -> None:
        while self.pending_publications and (wait or self.pending_publications[0].done()):
            try:
                self.pending_publications[0].result()
            except BaseException:
                self.failed = True
                raise
            self.pending_publications.popleft()

    def append(self, record: bytes) -> None:
        self.append_many((record,))

    def _open_segment(self) -> None:
        if self.fd is None:
            self.active=self.directory/f'{self.ordinal:020d}.partial'
            self.fd=os.open(self.active,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
            self.opened_at=time.monotonic();self.digest=hashlib.sha256()
            self.bytes=0;self.records=0

    def _write_frames(self, framed: bytes, *, boundaries: list[int] | None = None,
                      fixed_frame_bytes: int | None = None) -> None:
        if (boundaries is None) == (fixed_frame_bytes is None):
            raise ValueError('exactly one frame boundary representation is required')
        offset = admitted = 0
        view = memoryview(framed)
        try:
            while offset < len(framed):
                try: n = os.write(self.fd, view[offset:])
                except InterruptedError: continue
                if n <= 0: raise OSError('short segment write')
                self.digest.update(view[offset:offset + n])
                self.bytes += n
                offset += n
                if fixed_frame_bytes is not None:
                    complete = offset // fixed_frame_bytes
                else:
                    assert boundaries is not None
                    complete = bisect_right(boundaries, offset)
                self.records += complete - admitted
                self.count += complete - admitted
                admitted = complete
        except BaseException:
            self.failed = True
            raise
        finally:
            view.release()
        self.write_batches += 1

    def append_fixed_block(self, block: bytes, record_bytes: int) -> None:
        """Frame an aligned native block without repeated per-record validation.

        Framing width is selected by the trusted owner's declared native ABI.
        This interprets no event fields and produces the exact existing disk
        format: one eight-byte length and original payload per native record.
        """
        if (type(record_bytes) is not int or not 1 <= record_bytes <= MAX_RECORD
                or not isinstance(block, bytes) or not 0 < len(block) <= MAX_RECORD + 65536
                or len(block) % record_bytes or len(block) // record_bytes > 65536):
            raise ValueError('invalid or unaligned fixed native block')
        count = len(block) // record_bytes
        frame_bytes = 8 + record_bytes
        header = struct.pack('!Q', record_bytes)
        with self.lock:
            self._check_publications()
            if self.closed or self.failed:
                raise ValueError('storage writer is closed or failed')
            index = 0
            while index < count:
                if self.fd is not None and (self.bytes + frame_bytes > self.segment_bytes
                        or time.monotonic() - self.opened_at >= self.interval):
                    self._seal()
                self._open_segment()
                take = min(count - index, max(1, (self.segment_bytes - self.bytes) // frame_bytes))
                first = index * record_bytes
                end = (index + take) * record_bytes
                framed = b''.join(header + block[position:position + record_bytes]
                    for position in range(first, end, record_bytes))
                self._write_frames(framed, fixed_frame_bytes=frame_bytes)
                index += take

    def append_many(self, records: list[bytes] | tuple[bytes, ...]) -> None:
        """Write a bounded input batch, preserving each record's existing frame.

        Validate the whole batch before admission. On an I/O/seal failure, count
        advances only for fully written record frames; the owner must preserve its
        unadmitted input tail and must not concatenate it with crash-left data.
        Oversized individual records keep the existing one-record segment rule.
        """
        if (not isinstance(records, (tuple, list)) or not records or len(records) > 65536
                or any(not isinstance(record, bytes) or not 0 < len(record) <= MAX_RECORD for record in records)
                or sum(len(record) for record in records) > MAX_RECORD + 65536):
            raise ValueError('invalid or oversized record batch; observation completeness is not established')
        with self.lock:
            self._check_publications()
            if self.closed or self.failed: raise ValueError('storage writer is closed or failed')
            index = 0
            while index < len(records):
                if self.fd is not None and (self.bytes + 8 + len(records[index]) > self.segment_bytes
                        or time.monotonic() - self.opened_at >= self.interval):
                    self._seal()
                self._open_segment()
                end = index
                size = 0
                while end < len(records):
                    next_size = 8 + len(records[end])
                    if end > index and self.bytes + size + next_size > self.segment_bytes:
                        break
                    size += next_size
                    end += 1
                    if self.bytes + size >= self.segment_bytes:
                        break
                framed = b''.join(struct.pack('!Q', len(record)) + record for record in records[index:end])
                boundaries = []
                boundary = 0
                for record in records[index:end]:
                    boundary += 8 + len(record)
                    boundaries.append(boundary)
                self._write_frames(framed, boundaries=boundaries)
                index = end

    def rotate_if_due(self, *, now: float | None = None) -> bool:
        with self.lock:
            self._check_publications()
            if self.closed or self.failed: raise ValueError('storage writer is closed or failed')
            now=time.monotonic() if now is None else now
            if type(now) not in (int,float) or not math.isfinite(now):raise ValueError('invalid timer clock')
            if self.fd is not None and now-self.opened_at>=self.interval:
                self._seal();return True
            return False

    def _seal(self) -> None:
        if self.fd is None: return
        self._check_publications()
        if self.publisher is not None and len(self.pending_publications) >= 2:
            waiting = time.monotonic_ns()
            try:
                # Bound frozen local segments, not cumulative observations.
                # Only the observer writer waits when its commit queue is full.
                try:
                    self.pending_publications[0].result()
                except BaseException:
                    self.failed = True
                    raise
                self.pending_publications.popleft()
            finally:
                self.maximum_publication_wait_nanoseconds = max(self.maximum_publication_wait_nanoseconds,
                    time.monotonic_ns() - waiting)
        descriptor=dict(schema_version=SCHEMA,stream_id=self.stream_id,ordinal=self.ordinal,
            first_record=self.count-self.records,record_count=self.records,bytes=self.bytes,
            payload_sha256=self.digest.hexdigest(),source_context=self.context,measurement_complete=False)
        descriptor_fd, active = self.fd, self.active
        self.fd = None
        if self.publisher is None:
            self._publish_segment(descriptor_fd, active, descriptor)
        else:
            try:
                future = self.publisher.submit(self._publish_segment, descriptor_fd, active, descriptor)
            except BaseException:
                self.fd = descriptor_fd
                self.failed = True
                raise
            self.pending_publications.append(future)
            self.maximum_pending_publications = max(self.maximum_pending_publications,
                len(self.pending_publications))
        self.ordinal += 1
        self.segment_count += 1

    def _publish_segment(self, descriptor_fd: int, active: Path, descriptor: dict) -> None:
        """Publish one frozen fd in order; never touch the current append fd."""
        started = time.monotonic_ns()
        try:
            if self.publication_failed.is_set():
                raise ValueError('earlier local segment publication failed')
            sync_started = time.monotonic_ns()
            try:
                os.fchmod(descriptor_fd,0o400);os.fsync(descriptor_fd)
            finally:
                self.maximum_sync_nanoseconds = max(self.maximum_sync_nanoseconds,
                    time.monotonic_ns() - sync_started)
            target=self.store.payload_path(descriptor)
            os.link(active,target,follow_symlinks=False);active.unlink();_sync(self.directory)
            _write_new(self.directory/f'{descriptor["ordinal"]:020d}.segment.json',_canonical(descriptor))
            enqueue_started = time.monotonic_ns()
            try:
                self.store.enqueue(descriptor)
            finally:
                self.maximum_enqueue_nanoseconds = max(self.maximum_enqueue_nanoseconds,
                    time.monotonic_ns() - enqueue_started)
            self.seal_count += 1
        except BaseException:
            self.publication_failed.set()
            if self.publisher is None:
                self.failed = True
            raise
        finally:
            self.maximum_seal_nanoseconds = max(self.maximum_seal_nanoseconds,
                time.monotonic_ns() - started)
            os.close(descriptor_fd)

    def close(self) -> dict:
        with self.lock:
            self._check_publications()
            if self.closed or self.failed: raise ValueError('storage writer is closed or failed')
            self._seal()
            self._check_publications(wait=True)
            if self.publisher is not None:
                self.publisher.shutdown(wait=True)
                self.publisher = None
            rows=self.store.segments(self.stream_id)
            if (len(rows) != self.segment_count
                    or sum(row['descriptor']['record_count'] for row in rows) != self.count):
                self.failed = True
                raise ValueError('local segment publication is incomplete')
            terminal=dict(schema_version=TERMINAL,stream_id=self.stream_id,source_context=self.context,
                segment_count=self.segment_count,record_count=self.count,measurement_complete=False,
                segments=[{'ordinal':row['ordinal'],'descriptor_sha256':_hash(_canonical(row['descriptor']))}
                          for row in rows])
            _write_new(self.directory/'terminal.json',_canonical(terminal))
            self.closed=True
            os.close(self.owner_fd);self.owner_fd=None
            return terminal

    def abort(self) -> None:
        with self.lock:
            try:
                if self.publisher is not None:
                    # Frozen fds belong to these tasks. Join before releasing
                    # the owner lock, so recovery never races a live publisher.
                    self.publisher.shutdown(wait=True)
                    self.publisher = None
                if self.fd is not None:
                    try: os.fsync(self.fd)
                    finally: os.close(self.fd);self.fd=None
            finally:
                if self.owner_fd is not None:os.close(self.owner_fd);self.owner_fd=None
                self.failed=True;self.closed=True


class FilesystemArchive:
    """Protected POSIX archive adapter; filesystem durability needs native admission."""

    def __init__(self, root: Path, *, trusted_uid: int = 0, create: bool = True) -> None:
        self.root,self.uid=root,trusted_uid
        if type(create) is not bool:
            raise ValueError('invalid archive creation policy')
        for directory in (root, root/'streams'):
            if create:
                _private(directory,self.uid)
            else:
                fd=_directory(directory,self.uid)
                try:
                    info=os.fstat(fd)
                    if info.st_uid!=self.uid or stat.S_IMODE(info.st_mode)!=0o700:
                        raise ValueError('archive directory is not private and owned')
                finally:os.close(fd)

    def location(self, descriptor: dict) -> Path:
        descriptor=_descriptor(descriptor)
        return self.root/'streams'/descriptor['stream_id']/f'{descriptor["ordinal"]:020d}'

    def accept(self, source: Path, descriptor: dict) -> dict:
        descriptor=_descriptor(descriptor)
        _verify_payload(source,descriptor,self.uid)
        stream=self.root/'streams'/descriptor['stream_id'];_private(stream,self.uid)
        context_payload=_read(source.parent/'source-context.bin',self.uid,MAX_RECORD)
        if _hash(context_payload)!=descriptor['source_context']['source_context_sha256']:
            raise ValueError('source context payload changed')
        publish_archive_metadata(stream/'context.json',_canonical(descriptor['source_context']),trusted_uid=self.uid)
        publish_archive_metadata(stream/'source-context.bin',context_payload,trusted_uid=self.uid)
        target=self.location(descriptor);_private(target,self.uid)
        lock=os.open(target/'upload.lock',os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
        try:
            info=os.fstat(lock)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid!=self.uid
                    or info.st_nlink!=1 or info.st_mode&0o022):
                raise ValueError('unsafe archive publication lock')
            # This adapter requires qualified cross-client POSIX lock semantics.
            # A busy transfer is retried; it never blocks a collector or job.
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            temporary=target/'.payload.partial'
            if os.path.lexists(temporary):
                info=temporary.lstat()
                same=False
                if os.path.lexists(target/'payload'):
                    final=(target/'payload').lstat()
                    same=(info.st_dev,info.st_ino)==(final.st_dev,final.st_ino)
                if (not stat.S_ISREG(info.st_mode) or info.st_uid!=self.uid or info.st_mode&0o022
                        or info.st_nlink!=(2 if same else 1)):
                    raise ValueError('unsafe abandoned archive temporary file')
                # No compliant uploader can still own this temporary while we
                # hold the archive lock. Published evidence is never truncated.
                temporary.unlink();_sync(target)
            if not os.path.lexists(target/'payload'):
                fd=os.open(temporary,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
                try:
                    with os.fdopen(fd,'wb') as out:
                        source_fd=_open(source,self.uid)
                        try:
                            before=os.fstat(source_fd)
                            with os.fdopen(os.dup(source_fd),'rb') as incoming:
                                for block in iter(lambda:incoming.read(1024*1024),b''): out.write(block)
                            out.flush();os.fchmod(out.fileno(),0o400);os.fsync(out.fileno())
                            if _identity(before)!=_identity(os.fstat(source_fd)):
                                raise ValueError('source changed during upload')
                        finally: os.close(source_fd)
                    _verify_payload(temporary,descriptor,self.uid)
                    os.link(temporary,target/'payload',follow_symlinks=False)
                finally:
                    if os.path.lexists(temporary):temporary.unlink()
            _verify_payload(target/'payload',descriptor,self.uid);_sync(target)
            publish_archive_metadata(target/'commit.json',_canonical(descriptor),trusted_uid=self.uid)
            return self.verify(descriptor)
        finally:os.close(lock)

    def verify(self, descriptor: dict) -> dict:
        descriptor=_descriptor(descriptor);target=self.location(descriptor)
        if _read(target/'commit.json',self.uid)!=_canonical(descriptor):
            raise ValueError('archive commit disagrees')
        if _read(target.parent/'context.json',self.uid)!=_canonical(descriptor['source_context']):
            raise ValueError('archive source context disagrees')
        if _hash(_read(target.parent/'source-context.bin',self.uid,MAX_RECORD))!=descriptor['source_context']['source_context_sha256']:
            raise ValueError('archive context payload disagrees')
        _verify_payload(target/'payload',descriptor,self.uid)
        return {'archive_root':str(self.root),'stream_id':descriptor['stream_id'],
                'ordinal':descriptor['ordinal'],'descriptor_sha256':_hash(_canonical(descriptor)),
                'payload_sha256':descriptor['payload_sha256'],'verification':'archive-readback-pass',
                'durability_contract':'posix-file-and-directory-fsync; backend-qualification-required'}


def deliver_once(store: SegmentStore, archive: FilesystemArchive, *, now: float | None = None,
                 lease_seconds: float = 60) -> dict:
    """Claim briefly, transfer outside the transaction, then persist exact receipt.

    Lease time is administrative wall time, never observation identity/order.
    Expired workers may deliver twice; archive publication is idempotent and only
    the current token can acknowledge the local queue item.
    """
    now=time.time() if now is None else now
    if (type(now) not in (int,float) or not math.isfinite(now)
            or type(lease_seconds) not in (int,float) or not math.isfinite(lease_seconds)
            or not 0<lease_seconds<=3600):raise ValueError('invalid delivery lease')
    token=str(uuid.uuid4())
    with store.connection() as db:
        db.execute('BEGIN IMMEDIATE')
        row=db.execute('''SELECT * FROM segments WHERE (state='pending' AND ready_at<=?)
            OR (state='leased' AND lease_until<=?) ORDER BY rowid LIMIT 1''',(now,now)).fetchone()
        if row is None:
            db.execute('COMMIT');return {'status':'idle'}
        db.execute("UPDATE segments SET state='leased',token=?,lease_until=?,attempts=attempts+1 WHERE stream=? AND ordinal=?",
                   (token,now+lease_seconds,row['stream'],row['ordinal']))
        db.execute('COMMIT')
    descriptor=json.loads(row['descriptor'])
    try:
        receipt=archive.accept(store.payload_path(descriptor),descriptor)
    except Exception as error:
        delay=min(300,2**min(row['attempts'],8))
        with store.connection() as db:
            changed=db.execute("UPDATE segments SET state='pending',ready_at=?,token=NULL,lease_until=NULL,last_error=? WHERE stream=? AND ordinal=? AND token=?",
                (now+delay,type(error).__name__,row['stream'],row['ordinal'],token)).rowcount
        return {'status':'retry-pending' if changed else 'lease-superseded',
                'error_type':type(error).__name__,'error_detail':str(error)[:512],
                'error_errno':getattr(error,'errno',None),'retry_after_seconds':delay}
    with store.connection() as db:
        changed=db.execute("UPDATE segments SET state='acknowledged',receipt=?,token=NULL,lease_until=NULL,last_error=NULL WHERE stream=? AND ordinal=? AND token=?",
            (_canonical(receipt).decode(),row['stream'],row['ordinal'],token)).rowcount
    return {'status':'acknowledged' if changed else 'lease-superseded',
            'stream_id':row['stream'],'ordinal':row['ordinal']}


def reclaim_acknowledged(store: SegmentStore, archive: FilesystemArchive, *,
                         segment: tuple[str, int] | None = None) -> list[dict]:
    """Verify remote custody again before removing only a closed local payload."""
    if segment is not None and (not isinstance(segment,tuple) or len(segment)!=2
            or not _pin(segment[0]) or type(segment[1]) is not int or not 0<=segment[1]<2**63):
        raise ValueError('invalid retention segment selection')
    with store.connection() as db:
        if segment is None:
            rows=db.execute("SELECT * FROM segments WHERE state='acknowledged' ORDER BY stream,ordinal").fetchall()
        else:
            rows=db.execute("SELECT * FROM segments WHERE state='acknowledged' AND stream=? AND ordinal=?",
                            segment).fetchall()
    results=[]
    for row in rows:
        descriptor=json.loads(row['descriptor']);path=store.payload_path(descriptor)
        with _retention_guard(path,store.uid):
            with store.connection() as db:
                current=db.execute('SELECT state,receipt FROM segments WHERE stream=? AND ordinal=?',
                                   (row['stream'],row['ordinal'])).fetchone()
            if current['state']=='reclaimed': continue
            if current['state']!='acknowledged': raise ValueError('retention state changed')
            receipt=archive.verify(descriptor)
            if _canonical(receipt).decode()!=current['receipt']: raise ValueError('archive receipt changed')
            if os.path.lexists(path):
                _verify_payload(path,descriptor,store.uid)
                path.unlink();_sync(path.parent)
            with store.connection() as db:
                db.execute("UPDATE segments SET state='reclaimed' WHERE stream=? AND ordinal=? AND state='acknowledged'",
                           (row['stream'],row['ordinal']))
            results.append({'status':'reclaimed','stream_id':row['stream'],'ordinal':row['ordinal']})
    return results


def publish_stream_terminal(store: SegmentStore, archive: FilesystemArchive, stream: str, *,
                            cancelled: Callable[[], bool] | None = None) -> str:
    if not _pin(stream): raise ValueError('invalid stream identity')
    try: payload=_read(store.root/'streams'/stream/'terminal.json',store.uid)
    except OSError as error: raise ValueError('stream terminal is absent; recording remains unfinished') from error
    terminal=_terminal(json.loads(payload))
    rows=store.segments(stream)
    if (terminal['stream_id']!=stream or terminal['segment_count']!=len(rows)
            or any(row['state'] not in ('acknowledged','reclaimed') for row in rows)):
        raise ValueError('stream terminal requires all segment acknowledgements')
    count=0
    for ordinal,row in enumerate(rows):
        descriptor=row['descriptor']
        if (row['ordinal']!=ordinal or descriptor['first_record']!=count
                or _hash(_canonical(descriptor))!=terminal['segments'][ordinal]['descriptor_sha256']):
            raise ValueError('terminal descriptor or record range disagrees')
        count+=descriptor['record_count']
    if count!=terminal['record_count']: raise ValueError('terminal record total disagrees')
    target=archive.root/'streams'/stream;_private(target,archive.uid)
    publish_archive_metadata(target/'context.json',_canonical(terminal['source_context']),trusted_uid=archive.uid)
    context_payload=_read(store.root/'streams'/stream/'source-context.bin',store.uid,MAX_RECORD)
    if _hash(context_payload)!=terminal['source_context']['source_context_sha256']:
        raise ValueError('stream native context changed')
    publish_archive_metadata(target/'source-context.bin',context_payload,trusted_uid=archive.uid)
    for row in rows:
        if cancelled is not None and cancelled():
            raise InterruptedError('archive terminal verification cancelled')
        archive.verify(row['descriptor'])
    if cancelled is not None and cancelled():
        raise InterruptedError('archive terminal verification cancelled')
    publish_archive_metadata(target/'terminal.json',payload,trusted_uid=archive.uid)
    return _hash(payload)


def _records(path: Path, descriptor: dict, uid: int) -> Iterator[bytes]:
    _verify_payload(path,descriptor,uid)
    fd=_open(path,uid)
    try:
        before=os.fstat(fd);digest=hashlib.sha256()
        with os.fdopen(os.dup(fd),'rb') as stream:
            for _ in range(descriptor['record_count']):
                header=stream.read(8)
                if len(header)!=8: raise ValueError('partial segment frame')
                length=struct.unpack('!Q',header)[0]
                if not 1<=length<=MAX_RECORD: raise ValueError('invalid segment record length')
                record=stream.read(length)
                if len(record)!=length: raise ValueError('partial segment record')
                digest.update(header);digest.update(record)
                yield record
            if stream.read(1): raise ValueError('unaccounted segment tail')
        if (_identity(before)!=_identity(os.fstat(fd))
                or digest.hexdigest()!=descriptor['payload_sha256']):
            raise ValueError('segment changed during replay')
    finally: os.close(fd)


def iter_archive_records(archive: FilesystemArchive, stream: str, *,
                         expected_terminal_sha256: str) -> Iterator[bytes]:
    """Replay one ordered source; exhaust the iterator before publishing results."""
    if not _pin(stream) or not _pin(expected_terminal_sha256): raise ValueError('invalid replay pins')
    root=archive.root/'streams'/stream
    payload=_read(root/'terminal.json',archive.uid);terminal=_terminal(json.loads(payload))
    if _hash(payload)!=expected_terminal_sha256 or terminal['stream_id']!=stream:
        raise ValueError('archive stream terminal disagrees')
    if _read(root/'context.json',archive.uid)!=_canonical(terminal['source_context']):
        raise ValueError('archive stream context disagrees')
    if _hash(_read(root/'source-context.bin',archive.uid,MAX_RECORD))!=terminal['source_context']['source_context_sha256']:
        raise ValueError('archive native context bytes disagree')
    count=0
    for ordinal,reference in enumerate(terminal['segments']):
        if reference['ordinal']!=ordinal: raise ValueError('segment gap or order disagreement')
        directory=root/f'{ordinal:020d}'
        raw=_read(directory/'commit.json',archive.uid)
        descriptor=_descriptor(json.loads(raw))
        if (_hash(raw)!=reference['descriptor_sha256'] or descriptor['stream_id']!=stream
                or descriptor['ordinal']!=ordinal or descriptor['first_record']!=count):
            raise ValueError('segment identity or record range disagrees')
        archive.verify(descriptor)
        for record in _records(directory/'payload',descriptor,archive.uid):
            count+=1;yield record
    if count!=terminal['record_count']: raise ValueError('stream record total disagrees')
