"""Observer-owned local notice collection; never a workload lifecycle owner.

This service records callback notices only. Kernel collector arming and complete
workflow attribution are separate integration obligations, not implied by ready.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import selectors
import signal
import socket
import stat
import sys
import time
from typing import Callable

from .slurm_observer_notice import receive_slurm_observer_notice, SlurmObserverNoticeError


class ObserverNoticeStorageError(RuntimeError):
    """Evidence storage is unavailable; this is not a workload failure."""


def _canonical(value: dict[str, object]) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False) + '\n').encode()


def _directory(path: Path, trusted_uid: int) -> int:
    if not path.is_absolute() or '..' in path.parts:
        raise ObserverNoticeStorageError('directory path is invalid')
    descriptor = os.open('/', os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for part in path.parts[1:]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                            dir_fd=descriptor)
            os.close(descriptor)
            descriptor = child
            info = os.fstat(descriptor)
            # Root-owned sticky temporary parents are safe for owned private
            # children; never follow aliases or accept other writable parents.
            if (info.st_uid not in (0, trusted_uid) or
                (info.st_mode & 0o022 and not (info.st_uid == 0 and info.st_mode & stat.S_ISVTX))):
                raise ObserverNoticeStorageError('directory ancestry is unsafe')
        return descriptor
    except BaseException:
        os.close(descriptor)
        raise


def _identity(info):
    return (info.st_dev, info.st_ino, info.st_uid, info.st_mode, info.st_nlink,
            info.st_size, info.st_mtime_ns, info.st_ctime_ns)


class ObserverNoticeJournal:
    """Exclusive private session with bounded append and immutable publication."""

    def __init__(self, destination: Path, *, maximum_bytes: int, trusted_uid: int = 0):
        if (type(maximum_bytes) is not int or not 1 <= maximum_bytes <= 1073741824
                or type(trusted_uid) is not int or trusted_uid != os.geteuid()):
            raise ObserverNoticeStorageError('journal ownership or budget is invalid')
        parent = _directory(destination.parent, trusted_uid)
        self._directory = -1
        self._raw = -1
        try:
            os.mkdir(destination.name, 0o700, dir_fd=parent)
            self._directory = os.open(destination.name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                                      dir_fd=parent)
            self._raw = os.open('notices.jsonl.partial', os.O_WRONLY | os.O_CREAT | os.O_EXCL |
                                os.O_APPEND | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600,
                                dir_fd=self._directory)
            os.fchmod(self._raw, 0o600)
            self._last_identity = _identity(os.fstat(self._raw))
        except BaseException:
            self.close()
            raise
        finally:
            os.close(parent)
        self.maximum_bytes = maximum_bytes
        self.trusted_uid = trusted_uid
        self.records_retained = 0
        self.bytes_retained = 0

    def _check_raw(self) -> None:
        if self._raw < 0:
            raise ObserverNoticeStorageError('journal is closed')
        actual = os.fstat(self._raw)
        named = os.stat('notices.jsonl.partial', dir_fd=self._directory, follow_symlinks=False)
        if (_identity(actual) != self._last_identity or _identity(named) != self._last_identity
                or actual.st_uid != self.trusted_uid or actual.st_nlink != 1
                or stat.S_IMODE(actual.st_mode) != 0o600 or not stat.S_ISREG(actual.st_mode)):
            raise ObserverNoticeStorageError('journal changed outside the observer')

    def retain(self, record: dict[str, object]) -> None:
        payload = _canonical(record)
        self._check_raw()
        if self.bytes_retained + len(payload) > self.maximum_bytes:
            raise ObserverNoticeStorageError('journal byte budget exhausted')
        remaining = memoryview(payload)
        while remaining:
            written = os.write(self._raw, remaining)
            if written < 1:
                raise ObserverNoticeStorageError('short evidence write')
            remaining = remaining[written:]
        os.fsync(self._raw)
        self._last_identity = _identity(os.fstat(self._raw))
        self.bytes_retained += len(payload)
        self.records_retained += 1

    def _write_once(self, name: str, payload: bytes) -> None:
        descriptor = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW |
                             os.O_CLOEXEC, 0o400, dir_fd=self._directory)
        try:
            os.fchmod(descriptor, 0o400)
            remaining = memoryview(payload)
            while remaining:
                written = os.write(descriptor, remaining)
                if written < 1:
                    raise ObserverNoticeStorageError('short terminal write')
                remaining = remaining[written:]
            os.fsync(descriptor)
        finally:
            os.close(descriptor)

    def _digest(self, name: str) -> str:
        descriptor = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC,
                             dir_fd=self._directory)
        try:
            before = os.fstat(descriptor)
            if (not stat.S_ISREG(before.st_mode) or before.st_uid != self.trusted_uid
                    or before.st_nlink != 1 or stat.S_IMODE(before.st_mode) != 0o400):
                raise ObserverNoticeStorageError('publication source is unsafe')
            digest = hashlib.sha256()
            while True:
                block = os.read(descriptor, 1048576)
                if not block:
                    break
                digest.update(block)
            if _identity(before) != _identity(os.fstat(descriptor)):
                raise ObserverNoticeStorageError('publication source changed')
            return digest.hexdigest()
        finally:
            os.close(descriptor)

    def finish(self, terminal: dict[str, object], *, healthy: bool) -> dict[str, object]:
        self._check_raw()
        os.fsync(self._raw)
        os.fchmod(self._raw, 0o400)
        descriptor = self._raw
        self._raw = -1
        os.close(descriptor)
        name = 'notices.jsonl.partial'
        if healthy:
            # link is an atomic no-overwrite publication, followed by removal
            # of our own temporary name. A crash here remains visibly partial.
            os.link(name, 'notices.jsonl', src_dir_fd=self._directory,
                    dst_dir_fd=self._directory, follow_symlinks=False)
            os.unlink(name, dir_fd=self._directory)
            name = 'notices.jsonl'
        value = dict(terminal)
        value.update(schema_version='ambit.slurm-observer-service-terminal/v0.1',
            records_retained=self.records_retained, bytes_retained=self.bytes_retained,
            maximum_bytes=self.maximum_bytes, raw_journal=name, raw_journal_finalized=healthy,
            scope='local-callback-notices-only', measurement_complete=False,
            delivery_completeness='not-established', source_implementation_identity='requires-pinned-build-receipt')
        self._write_once('terminal.json', _canonical(value))
        manifest = ''.join(self._digest(item) + '  ' + item + '\n'
                           for item in (name, 'terminal.json'))
        self._write_once('SHA256SUMS', manifest.encode())
        os.fsync(self._directory)
        self.close()
        return value

    def close(self) -> None:
        try:
            if self._raw >= 0:
                descriptor = self._raw
                self._raw = -1
                try:
                    os.fchmod(descriptor, 0o400)
                finally:
                    os.close(descriptor)
        finally:
            if self._directory >= 0:
                descriptor = self._directory
                self._directory = -1
                os.close(descriptor)


def run_slurm_observer_service(
    endpoint: Path, destination: Path, *, maximum_bytes: int = 67108864,
    trusted_uid: int = 0, maximum_seconds: float | None = None,
    observed_job_id: int | None = None,
    stop_requested: Callable[[], bool] = lambda: False,
    on_ready: Callable[[], None] = lambda: None,
) -> dict[str, object]:
    """Own the receiver and its evidence only; no workload callbacks or signals."""
    if (not hasattr(socket, 'SO_PASSCRED') or not hasattr(socket, 'SCM_CREDENTIALS')
            or trusted_uid != os.geteuid() or not endpoint.is_absolute()
            or '..' in endpoint.parts or len(os.fsencode(endpoint)) >= 108
            or (observed_job_id is not None and
                (type(observed_job_id) is not int or not 0 <= observed_job_id < 2**32))
            or (maximum_seconds is not None and
                (isinstance(maximum_seconds, bool) or not isinstance(maximum_seconds, (int, float))
                 or not 0 < maximum_seconds <= 86400))):
        raise SlurmObserverNoticeError('unsupported observer service setup')
    parent = _directory(endpoint.parent, trusted_uid)
    try:
        info = os.fstat(parent)
        if info.st_uid != trusted_uid or stat.S_IMODE(info.st_mode) != 0o700:
            raise SlurmObserverNoticeError('observer socket parent must be owned and private')
        try:
            os.stat(endpoint.name, dir_fd=parent, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise SlurmObserverNoticeError('refusing an existing observer socket path')
    finally:
        os.close(parent)
    journal = ObserverNoticeJournal(destination, maximum_bytes=maximum_bytes, trusted_uid=trusted_uid)
    receiver = None
    selector = None
    socket_identity = None
    healthy = False
    terminal: dict[str, object] = {'stop_reason': 'setup-failed', 'counts': {}}
    counts: dict[str, int] = {}
    start = time.monotonic()
    try:
        receiver = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        selector = selectors.DefaultSelector()
        receiver.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
        receiver.setblocking(False)
        receiver.bind(str(endpoint))
        os.chmod(endpoint, 0o600)
        socket_identity = (endpoint.stat().st_dev, endpoint.stat().st_ino)
        selector.register(receiver, selectors.EVENT_READ)
        on_ready()
        healthy = True
        terminal['stop_reason'] = 'requested'
        while not stop_requested():
            if maximum_seconds is not None and time.monotonic() - start >= maximum_seconds:
                terminal['stop_reason'] = 'observer-duration-limit'
                break
            if not selector.select(0.1):
                continue
            for _ in range(64):
                receipt = receive_slurm_observer_notice(receiver, journal.retain,
                                                        trusted_peer_uid=trusted_uid,
                                                        observed_job_id=observed_job_id)
                if receipt.disposition == 'no-data':
                    break
                counts[receipt.disposition] = counts.get(receipt.disposition, 0) + 1
                if receipt.disposition in ('storage-failed', 'receive-failed', 'context-failed'):
                    healthy = False
                    terminal['stop_reason'] = receipt.disposition
                    terminal['last_error'] = asdict(receipt)
                    break
            if not healthy:
                break
    except BaseException as error:
        terminal['stop_reason'] = 'observer-error' if healthy else 'setup-failed'
        terminal['error_type'] = type(error).__name__[:128]
        healthy = False
        raise
    finally:
        if selector is not None:
            selector.close()
        if receiver is not None:
            receiver.close()
        try:
            actual = endpoint.lstat()
            if socket_identity == (actual.st_dev, actual.st_ino) and stat.S_ISSOCK(actual.st_mode):
                endpoint.unlink()
        except FileNotFoundError:
            pass
        terminal['counts'] = counts
        try:
            terminal = journal.finish(terminal, healthy=healthy)
        finally:
            journal.close()
    return terminal


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog='ambit-slurm-observer-v01')
    parser.add_argument('--socket', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--maximum-bytes', type=int, default=67108864)
    parser.add_argument('--maximum-seconds', type=float)
    parser.add_argument('--observed-job-id', type=int)
    arguments = parser.parse_args(argv)
    stopped = False

    def stop(_signal, _frame):
        nonlocal stopped
        stopped = True

    if os.geteuid() != 0:
        print('ambit-slurm-observer-v01: root observer identity required', file=sys.stderr)
        return 65
    for selected_signal in (signal.SIGTERM, signal.SIGINT):
        signal.signal(selected_signal, stop)
    try:
        terminal = run_slurm_observer_service(arguments.socket, arguments.output,
            maximum_bytes=arguments.maximum_bytes, maximum_seconds=arguments.maximum_seconds,
            observed_job_id=arguments.observed_job_id,
            stop_requested=lambda: stopped,
            on_ready=lambda: print(json.dumps({'status': 'receiver-ready', 'scope': 'notices-only'}), flush=True))
    except (OSError, ValueError, ObserverNoticeStorageError) as error:
        print('ambit-slurm-observer-v01: ' + type(error).__name__, file=sys.stderr)
        return 65
    print(json.dumps(terminal, sort_keys=True))
    return 0 if terminal['raw_journal_finalized'] else 65


if __name__ == '__main__':
    raise SystemExit(main())
