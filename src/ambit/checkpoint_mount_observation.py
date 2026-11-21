"""Read-only worker directory observations for fixed-layout checkpoint controls."""
from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
import base64
import errno
import hashlib
import os
from pathlib import Path
from queue import Empty, SimpleQueue
import re
import stat
import sys
import threading
import time

from .filesystem_sensor_abi import (
    FILESYSTEM_SENSOR_RECORD_BYTES_V01, FilesystemOpenRawRecord, decode_filesystem_open_record,
)
from .production_runtime_subject_linux import (
    ProductionRuntimeSubjectLinuxError, _cgroup_membership, _process_start_ticks, _stable_read,
)


SCHEMA = 'ambit.checkpoint-mount-observations/v0.1'
ARTIFACT = 'checkpoint-mounts.json'
_MAX_SAMPLES = 16
_MAX_DELAY_NS = 250_000_000
_DIRECTORY_COMPONENT = re.compile(r'[A-Za-z0-9._-]+')


def decode_policy(value: object) -> dict[str, str]:
    """Admit a single literal absolute path and its independently selected source."""
    if not isinstance(value, dict) or set(value) != {'path', 'approved_directory'}:
        raise ValueError('invalid checkpoint mount policy')
    for key, path in value.items():
        parts = path.split('/')[1:] if isinstance(path, str) and path.startswith('/') else []
        if (not parts or len(path) > 255 or (key == 'path' and len(parts) < 2)
                or any(part in {'.', '..'} or not _DIRECTORY_COMPONENT.fullmatch(part) for part in parts)):
            raise ValueError('invalid checkpoint mount path')
    return dict(value)


def select_failed_open(raw: bytes, path: bytes) -> FilesystemOpenRawRecord | None:
    if path not in raw:
        return None
    event = decode_filesystem_open_record(raw)
    if event.input_path == path and not event.input_path_truncated and event.result_errno == errno.ENOENT:
        return event
    return None


def _event_identity(event: FilesystemOpenRawRecord) -> dict[str, int]:
    return dict(pid=event.pid, tgid=event.tgid, cgroup_id=event.cgroup_id,
                entry_boottime_ns=event.entry_boot_ns, exit_boottime_ns=event.exit_boot_ns)


def diagnose(directory: list[int], approved: list[int], visible_present: bool, approved_present: bool) -> str:
    if not visible_present and directory == approved and not approved_present:
        return 'missing-from-approved-directory'
    if not visible_present and directory != approved and approved_present:
        return 'different-directory-approved-file-present'
    return 'unresolved'


@contextmanager
def _directory_beneath(root_fd: int, parts: tuple[str, ...]) -> Iterator[int]:
    """Walk a declared path without following user-controlled links."""
    descriptor = os.dup(root_fd)
    try:
        for name in parts:
            child = os.open(name, os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                            dir_fd=descriptor)
            os.close(descriptor)
            descriptor = child
        yield descriptor
    finally:
        os.close(descriptor)


def _directory_identity(descriptor: int) -> list[int]:
    info = os.fstat(descriptor)
    return [info.st_dev, info.st_ino]


def _file_present(descriptor: int, name: str) -> bool:
    try:
        info = os.stat(name, dir_fd=descriptor, follow_symlinks=False)
    except FileNotFoundError:
        return False
    if not stat.S_ISREG(info.st_mode):
        raise ValueError('checkpoint entry is not a regular file')
    return True


def _mount_id(descriptor: int) -> int:
    info = _stable_read(Path(f'/proc/self/fdinfo/{descriptor}'), 'checkpoint directory fdinfo')
    rows = re.findall(rb'(?m)^mnt_id:\s*([1-9][0-9]*)$', info)
    if len(rows) != 1:
        raise ValueError('checkpoint directory mount ID is unavailable')
    return int(rows[0])


def _mount_row(process: Path, mount_id: int, directory: list[int]) -> bytes:
    table = _stable_read(process / 'mountinfo', 'worker mount table')
    prefix = f'{mount_id} '.encode()
    rows = [row for row in table.splitlines() if row.startswith(prefix)]
    device = f'{os.major(directory[0])}:{os.minor(directory[0])}'.encode()
    if len(rows) != 1 or rows[0].split(b' ', 3)[2:3] != [device] or len(rows[0]) > 4096:
        raise ValueError('checkpoint mount row does not match the observed directory')
    return rows[0]


def _observe(event: FilesystemOpenRawRecord, policy: dict[str, str], context: dict) -> dict:
    if sys.platform != 'linux' or os.geteuid() != 0 or event.pid != event.tgid:
        raise ValueError('checkpoint observation requires a live Linux process leader')
    clock = lambda: time.clock_gettime_ns(time.CLOCK_BOOTTIME)
    started = clock()
    if not 0 <= started - event.exit_boot_ns <= _MAX_DELAY_NS:
        raise ValueError('checkpoint observation is outside the sampling window')
    if (os.uname().nodename != context['source_host']
            or Path('/proc/sys/kernel/random/boot_id').read_text().strip() != context['boot_id']):
        raise ValueError('checkpoint observer host or boot disagrees')

    flags = os.O_PATH | os.O_DIRECTORY | os.O_CLOEXEC
    with ExitStack() as descriptors:
        process_fd = os.open(f'/proc/{event.pid}', flags | os.O_NOFOLLOW)
        descriptors.callback(os.close, process_fd)
        process = Path(f'/proc/self/fd/{process_fd}')
        namespace_fd = os.open(process / 'ns/mnt', os.O_RDONLY | os.O_CLOEXEC)
        descriptors.callback(os.close, namespace_fd)

        def subject():
            start = _process_start_ticks(_stable_read(process / 'stat', 'worker stat'), event.pid)
            membership = _cgroup_membership(_stable_read(process / 'cgroup', 'worker cgroup'))
            cgroup = Path('/sys/fs/cgroup', membership.lstrip('/')).stat().st_ino
            return start, cgroup, (process / 'ns/mnt').stat().st_ino

        before = subject()
        start_ticks, cgroup, namespace = before
        # Require that even the end of the process's start tick predates the open.
        # This rejects a replacement born in the same tick as the failed access.
        if (namespace != os.fstat(namespace_fd).st_ino or cgroup != event.cgroup_id
                or (start_ticks + 1) * 1_000_000_000
                > event.entry_boot_ns * os.sysconf('SC_CLK_TCK')):
            raise ValueError('live process cannot be bound to the failed open')
        worker_parts = Path(policy['path']).parts[1:]
        approved_parts = Path(policy['approved_directory']).parts[1:]
        name = worker_parts[-1]
        worker_root = os.open(process / 'root', flags)
        descriptors.callback(os.close, worker_root)
        host_root = os.open('/', flags)
        descriptors.callback(os.close, host_root)
        visible = descriptors.enter_context(_directory_beneath(worker_root, worker_parts[:-1]))
        approved = descriptors.enter_context(_directory_beneath(host_root, approved_parts))
        directory = _directory_identity(visible)
        approved_directory = _directory_identity(approved)
        mount_id = _mount_id(visible)
        mount_row = _mount_row(process, mount_id, directory)
        visible_present = _file_present(visible, name)
        approved_present = _file_present(approved, name)

        # Reopen both paths to detect replacement while sampling.
        visible_after = descriptors.enter_context(_directory_beneath(worker_root, worker_parts[:-1]))
        approved_after = descriptors.enter_context(_directory_beneath(host_root, approved_parts))
        if (directory != _directory_identity(visible_after)
                or approved_directory != _directory_identity(approved_after)
                or mount_id != _mount_id(visible_after)
                or mount_row != _mount_row(process, mount_id, directory)
                or visible_present != _file_present(visible_after, name)
                or approved_present != _file_present(approved_after, name)):
            raise ValueError('checkpoint directory changed during observation')
        if before != subject() or _directory_identity(worker_root) != _root_identity(process):
            raise ValueError('worker context changed during observation')

    finished = clock()
    if finished - event.exit_boot_ns > _MAX_DELAY_NS:
        raise ValueError('checkpoint observation finished outside the sampling window')
    return dict(status='sampled', process_start_ticks=start_ticks, mount_namespace_inode=namespace,
        observed_mount_id=mount_id, mount_row_base64=base64.b64encode(mount_row).decode(),
        visible_directory=directory, approved_directory=approved_directory,
        visible_file_present=visible_present, approved_file_present=approved_present,
        started_boottime_ns=started, finished_boottime_ns=finished,
        diagnosis=diagnose(directory, approved_directory, visible_present, approved_present))


def _root_identity(process: Path) -> list[int]:
    info = (process / 'root').stat()
    return [info.st_dev, info.st_ino]


class CheckpointMountRecorder:
    """Sample a bounded number of exact failures outside the raw recording loop."""

    def __init__(self, policy: dict[str, str], context: dict,
                 *, observe: Callable[[FilesystemOpenRawRecord, dict, dict], dict] = _observe):
        self.policy = decode_policy(policy)
        self.context = context
        self.path = self.policy['path'].encode('ascii')
        self.matched = 0
        self.planned: dict[int, dict] = {}
        self._pending: SimpleQueue = SimpleQueue()
        self._results: SimpleQueue = SimpleQueue()
        self._worker = threading.Thread(target=self._sample, args=(observe,), daemon=True)
        self._worker.start()

    def ingest(self, block: bytes, first_ordinal: int) -> None:
        width = FILESYSTEM_SENSOR_RECORD_BYTES_V01
        for index in range(0, len(block), width):
            raw = block[index:index + width]
            event = select_failed_open(raw, self.path)
            if event is None:
                continue
            self.matched += 1
            if len(self.planned) < _MAX_SAMPLES:
                ordinal = first_ordinal + index // width
                self.planned[ordinal] = dict(ordinal=ordinal, event_sha256=hashlib.sha256(raw).hexdigest(),
                                             event=_event_identity(event))
                self._pending.put((ordinal, event))

    def _sample(self, observe: Callable[[FilesystemOpenRawRecord, dict, dict], dict]) -> None:
        while (item := self._pending.get()) is not None:
            ordinal, event = item
            try:
                result = observe(event, self.policy, self.context)
            except (OSError, ValueError, ProductionRuntimeSubjectLinuxError):
                result = dict(status='unavailable', reason='worker-or-directory-unavailable')
            self._results.put((ordinal, result))

    def finish(self, stream_id: str) -> dict:
        self._pending.put(None)
        self._worker.join(_MAX_DELAY_NS / 1_000_000_000)
        results = {}
        while True:
            try:
                ordinal, result = self._results.get_nowait()
            except Empty:
                break
            results[ordinal] = result
        return dict(schema_version=SCHEMA, source_context=self.context, stream_id=stream_id,
            policy=self.policy, matched=self.matched, omitted=self.matched - len(self.planned),
            observations=[dict(entry, **results.get(ordinal, dict(status='unavailable', reason='sampling-deadline')))
                for ordinal, entry in self.planned.items()], scope='post-attempt-sample-for-fixed-mount-controls')


def verify_report(report: dict, policy: dict[str, str], context: dict, stream_id: str) -> None:
    keys = {'schema_version', 'source_context', 'stream_id', 'policy', 'matched', 'omitted',
            'observations', 'scope'}
    if (set(report) != keys or report['schema_version'] != SCHEMA
            or report['scope'] != 'post-attempt-sample-for-fixed-mount-controls'
            or report['policy'] != policy or report['source_context'] != context or report['stream_id'] != stream_id
            or type(report['matched']) is not int or report['matched'] < 0
            or not isinstance(report['observations'], list)
            or len(report['observations']) != min(report['matched'], _MAX_SAMPLES)
            or type(report['omitted']) is not int
            or report['omitted'] != report['matched'] - len(report['observations'])):
        raise ValueError('invalid checkpoint mount report')


def verify_observation_source(observation: dict, raw: bytes, policy: dict[str, str]) -> None:
    event = select_failed_open(raw, policy['path'].encode('ascii'))
    if (event is None or observation.get('event_sha256') != hashlib.sha256(raw).hexdigest()
            or observation.get('event') != _event_identity(event)):
        raise ValueError('checkpoint mount observation source disagrees')
    base = {'ordinal', 'event_sha256', 'event', 'status'}
    if observation.get('status') == 'unavailable':
        if (set(observation) != base | {'reason'}
                or observation['reason'] not in {'worker-or-directory-unavailable', 'sampling-deadline'}):
            raise ValueError('checkpoint mount observation semantics disagree')
        return

    numbers = ('process_start_ticks', 'mount_namespace_inode', 'observed_mount_id',
               'started_boottime_ns', 'finished_boottime_ns')
    directories = ('visible_directory', 'approved_directory')
    presence = ('visible_file_present', 'approved_file_present')
    if (observation.get('status') != 'sampled' or event.pid != event.tgid
            or set(observation) != base | set(numbers + directories + presence) | {'mount_row_base64', 'diagnosis'}
            or any(type(observation[key]) is not int or observation[key] < 1 for key in numbers)
            or any(type(observation[key]) is not bool for key in presence)
            or any(not isinstance(observation[key], list) or len(observation[key]) != 2
                   or any(type(value) is not int or value < 0 for value in observation[key])
                   or observation[key][1] == 0 for key in directories)
            or not event.exit_boot_ns <= observation['started_boottime_ns'] <= observation['finished_boottime_ns']
            <= event.exit_boot_ns + _MAX_DELAY_NS
            or observation['diagnosis'] != diagnose(observation['visible_directory'],
                observation['approved_directory'], observation['visible_file_present'],
                observation['approved_file_present'])):
        raise ValueError('checkpoint mount observation semantics disagree')
    row = base64.b64decode(observation['mount_row_base64'], validate=True)
    if len(row) > 4096 or not row.startswith(f"{observation['observed_mount_id']} ".encode()):
        raise ValueError('checkpoint observation mount row disagrees')
