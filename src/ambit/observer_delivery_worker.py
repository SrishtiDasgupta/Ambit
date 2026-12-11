"""Independent observer delivery process; never owns a workload or collector.

Run multiple separately supervised worker processes against one local ledger
for bounded concurrency. Each iteration handles at most one delivery, one
retention candidate and one stream terminal. Failed archive objects do not
starve other retention/terminal candidates. Native filesystem admission and
deployment supervision are separate requirements.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import stat
import sys
import threading
import time

from .observer_segment_storage import (
    FilesystemArchive, SegmentStore, deliver_once, publish_stream_terminal,
    reclaim_acknowledged, _same,
)
from .observer_storage_io import read_bytes, write_new
from .slurm_observer_service import _canonical, _directory


READY = b'ambit-observer-delivery-ready-v0.1\n'


class _SignalStop:
    def __init__(self) -> None:
        self.requested = False

    def request(self, _signum: int, _frame: object) -> None:
        # A Python signal handler can interrupt its own main thread while it
        # holds a lock. Request shutdown without acquiring any lock here.
        self.requested = True

    def is_set(self) -> bool:
        return self.requested

    def wait(self, seconds: float) -> None:
        deadline = time.monotonic() + seconds
        while not self.requested:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            time.sleep(min(remaining, .05))


def bind_delivery_destination(store: SegmentStore, archive: FilesystemArchive) -> None:
    """Pin one declared destination namespace for this local delivery ledger.

    Prevent overlapping sessions/workers from splitting a stream between
    different configured roots. This administrative binding does not prove
    filesystem identity or qualify a backend; migration needs a separate plan.
    """
    if (store.uid != archive.uid or store.root == archive.root or store.root in archive.root.parents
            or archive.root in store.root.parents):
        raise ValueError('local spool and archive must have separate owned directory trees')
    _same(store.root / 'delivery-destination.json', _canonical(dict(
        schema_version='ambit.observer-delivery-destination/v0.1', archive_root=str(archive.root),
        measurement_complete=False)), store.uid)


class DeliveryWorker:
    """A restartable transfer loop, separate from all record ingestion owners."""

    def __init__(self, store: SegmentStore, archive: FilesystemArchive, *,
                 lease_seconds: float = 60, new_streams_after: int | None = None) -> None:
        if (type(lease_seconds) not in (int, float) or not math.isfinite(lease_seconds)
                or not 0 < lease_seconds <= 3600 or store.uid != archive.uid):
            raise ValueError('invalid delivery worker lease or owner')
        if new_streams_after is not None and (type(new_streams_after) is not int
                or not 0 <= new_streams_after < 2**63):
            raise ValueError('invalid stream queue boundary')
        if (store.root == archive.root or store.root in archive.root.parents
                or archive.root in store.root.parents):
            raise ValueError('local spool and archive must have separate directory trees')
        bind_delivery_destination(store, archive)
        self.store, self.archive = store, archive
        self.lease_seconds = lease_seconds
        self.retention_cursor = 0
        self.terminal_cursor = 0
        self.new_streams_after = new_streams_after
        self.current_terminal_cursor = new_streams_after or 0
        self.error_count = 0
        self.cycles = 0
        self.acknowledgements = 0
        self.reclaimed = 0
        self.last_error = None

    def _candidate(self, table: str, cursor: int, *, state: str | None = None, floor: int = 0) -> dict | None:
        # Table names are internal constants, never operator/configuration text.
        if table not in ('segments', 'streams'):
            raise ValueError('invalid internal queue table')
        restriction = ' AND state=?' if state else ''
        with self.store.connection() as db:
            for position in (cursor, floor):
                args = (position, state) if state else (position,)
                row = db.execute(f'SELECT rowid AS position,* FROM {table} '
                    f'WHERE rowid>?{restriction} ORDER BY rowid LIMIT 1', args).fetchone()
                if row is not None:
                    return dict(row)
        return None

    def _publish_terminal(self, stream: str, *, stop: threading.Event | _SignalStop | None = None) -> str:
        directory = self.store.root / 'streams' / stream
        if not os.path.lexists(directory / 'terminal.json'):
            return 'source-open-or-unfinished'
        lock = os.open(directory / 'terminal-delivery.lock',
                       os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
        try:
            info = os.fstat(lock)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != self.store.uid
                    or info.st_nlink != 1 or info.st_mode & 0o022):
                raise ValueError('unsafe terminal delivery lock')
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return 'publisher-busy'
            return self._publish_owned_terminal(stream, directory, stop)
        finally:
            os.close(lock)

    def _publish_owned_terminal(self, stream: str, directory: Path, stop: threading.Event | _SignalStop | None) -> str:
        marker = directory / 'archive-terminal-receipt.json'
        payload = read_bytes(directory / 'terminal.json', self.store.uid)
        pin = hashlib.sha256(payload).hexdigest()
        expected = dict(schema_version='ambit.observer-archive-terminal-receipt/v0.1',
            stream_id=stream, archive_root=str(self.archive.root), terminal_sha256=pin,
            measurement_complete=False)
        if os.path.lexists(marker):
            if read_bytes(marker, self.store.uid) != _canonical(expected):
                raise ValueError('local terminal delivery receipt disagrees')
            return 'previously-published'
        rows = self.store.segments(stream)
        if any(row['state'] not in ('acknowledged', 'reclaimed') for row in rows):
            return 'awaiting-segments'
        try:
            published = publish_stream_terminal(self.store, self.archive, stream,
                                                cancelled=stop.is_set if stop is not None else None)
        except InterruptedError:
            if stop is None or not stop.is_set():
                raise
            return 'shutdown-interrupted'
        if published != pin:
            raise ValueError('published terminal pin disagrees')
        _same(marker, _canonical(expected), self.store.uid)
        return 'published'

    def _error(self, phase: str, error: Exception) -> dict:
        self.error_count += 1
        self.last_error = dict(phase=phase, error_type=type(error).__name__, detail=str(error)[:512])
        return dict(status='failed-retained-for-retry', **self.last_error)

    def step(self, *, now: float | None = None, stop: threading.Event | _SignalStop | None = None) -> dict:
        """Perform bounded queue work; all archive I/O stays in this process."""
        result = dict(measurement_complete=False)
        self.cycles += 1
        try:
            result['delivery'] = deliver_once(self.store, self.archive,
                now=now, lease_seconds=self.lease_seconds)
            self.acknowledgements += result['delivery']['status'] == 'acknowledged'
            if result['delivery']['status'] == 'retry-pending':
                self.error_count += 1
                self.last_error = dict(phase='delivery', error_type=result['delivery']['error_type'],
                    detail=result['delivery']['error_detail'], errno=result['delivery']['error_errno'])
        except Exception as error:
            result['delivery'] = self._error('delivery', error)
        if stop is not None and stop.is_set():
            return result
        try:
            candidate = self._candidate('segments', self.retention_cursor, state='acknowledged')
            if candidate is None:
                result['retention'] = dict(status='idle')
            else:
                self.retention_cursor = candidate['position']
                removed = reclaim_acknowledged(self.store, self.archive,
                    segment=(candidate['stream'], candidate['ordinal']))
                self.reclaimed += len(removed)
                result['retention'] = dict(status='reclaimed' if removed else 'already-reclaimed')
        except Exception as error:
            result['retention'] = self._error('retention', error)
        if stop is not None and stop.is_set():
            return result
        try:
            # Give recent streams a bounded turn even with years of archived
            # terminals. The original queue still advances on alternate turns.
            candidate = None
            if self.new_streams_after is not None and self.cycles % 2:
                candidate = self._candidate('streams', self.current_terminal_cursor, floor=self.new_streams_after)
                if candidate is not None:
                    self.current_terminal_cursor = candidate['position']
            if candidate is None:
                candidate = self._candidate('streams', self.terminal_cursor)
                if candidate is not None:
                    self.terminal_cursor = candidate['position']
            if candidate is None:
                result['terminal'] = dict(status='idle')
            else:
                result['terminal'] = dict(status=self._publish_terminal(candidate['id'], stop=stop))
        except Exception as error:
            result['terminal'] = self._error('terminal', error)
        return result

    def run(self, stop: threading.Event | _SignalStop, *, poll_seconds: float = 0.25) -> dict:
        """Stop only this worker on request; pending transfers survive in SQLite.

        A filesystem syscall may block independently of this event. Production
        supervision must bound shutdown of these owned worker processes, not
        attempt to kill Python threads or signal any workload.
        """
        if (type(poll_seconds) not in (int, float) or not math.isfinite(poll_seconds)
                or not 0.001 <= poll_seconds <= 60):
            raise ValueError('invalid delivery worker polling interval')
        while not stop.is_set():
            result = self.step(stop=stop)
            if result['delivery']['status'] != 'acknowledged':
                stop.wait(poll_seconds)
        return dict(schema_version='ambit.observer-delivery-worker-report/v0.1',
            status='requested-stop', shutdown_acknowledged=True, cycles=self.cycles, acknowledgements=self.acknowledgements,
            reclaimed=self.reclaimed, error_count=self.error_count, last_error=self.last_error,
            backlog=self.store.status(), measurement_complete=False)


def _configuration(payload: bytes) -> dict:
    value = json.loads(payload)
    keys = {'schema_version', 'spool', 'archive', 'lease_seconds', 'poll_seconds'}
    if (not isinstance(value, dict) or set(value) != keys or _canonical(value) != payload
            or value['schema_version'] != 'ambit.observer-delivery-configuration/v0.1'):
        raise ValueError('invalid delivery configuration')
    for field in ('spool', 'archive'):
        path = value[field]
        if (not isinstance(path, str) or not path.startswith('/') or path == '/'
                or str(Path(path)) != path or '..' in Path(path).parts or '\0' in path):
            raise ValueError('invalid delivery directory')
    for field, lower, upper in (('lease_seconds', 0.001, 3600), ('poll_seconds', 0.001, 60)):
        setting = value[field]
        if type(setting) not in (int, float) or not math.isfinite(setting) or not lower <= setting <= upper:
            raise ValueError('invalid delivery timing')
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog='ambit-observer-delivery-worker')
    parser.add_argument('--configuration', type=Path, required=True)
    parser.add_argument('--configuration-sha256', required=True)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--trusted-uid', type=int, default=0)
    parser.add_argument('--ready-fd', type=int)
    parser.add_argument('--new-streams-after', type=int)
    args = parser.parse_args(argv)
    try:
        if args.trusted_uid != os.geteuid():
            raise ValueError('delivery worker owner disagrees')
        if args.ready_fd is not None:
            if args.ready_fd < 3:
                raise ValueError('invalid delivery readiness descriptor')
            info=os.fstat(args.ready_fd)
            flags=fcntl.fcntl(args.ready_fd,fcntl.F_GETFL)
            if (not stat.S_ISFIFO(info.st_mode) or info.st_uid!=args.trusted_uid
                    or flags & os.O_ACCMODE != os.O_WRONLY or flags & os.O_NONBLOCK):
                raise ValueError('invalid owned delivery readiness pipe')
        parent = _directory(args.report.parent, args.trusted_uid)
        os.close(parent)
        if os.path.lexists(args.report):
            raise ValueError('refusing existing worker report')
        payload = read_bytes(args.configuration, args.trusted_uid)
        if hashlib.sha256(payload).hexdigest() != args.configuration_sha256:
            raise ValueError('delivery configuration pin disagrees')
        config = _configuration(payload)
        stop = _SignalStop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, stop.request)
        store = SegmentStore(Path(config['spool']), trusted_uid=args.trusted_uid)
        archive = FilesystemArchive(Path(config['archive']), trusted_uid=args.trusted_uid)
        recovery = store.recover()
        worker = DeliveryWorker(store, archive, lease_seconds=config['lease_seconds'],
                                new_streams_after=args.new_streams_after)
        if args.ready_fd is not None:
            if os.write(args.ready_fd,READY)!=len(READY):
                raise OSError('short delivery readiness response')
            os.close(args.ready_fd)
            args.ready_fd=None
        report = worker.run(stop, poll_seconds=config['poll_seconds'])
        report['recovery'] = recovery
        write_new(args.report, _canonical(report))
        return 0
    except Exception as error:
        print(f'ambit-observer-delivery-worker: {type(error).__name__}: {error}', file=sys.stderr)
        return 65
    finally:
        if args.ready_fd is not None and args.ready_fd>=3:
            try:os.close(args.ready_fd)
            except OSError:pass


if __name__ == '__main__':
    raise SystemExit(main())
