"""Trusted pre-execution gateway registrations and explicit interrupted attempts.

This inventories registered gateway attempts. It does not prove that a controller
made no scheduler calls through another path.
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
import stat
import uuid
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Callable, Iterator

from .controller_capture import ControllerCaptureStore, ControllerProcessObservation, _canonical, _subject
from .controller_capture_linux import observe_controller_process
from .controller_capture_launcher_linux import decode_controller_launch_plan, _controller_scope_populated
from .controller_process_capture import verify_controller_process_capture, _manifest
from .controller_process_projection import _digest
from .controller_scheduler_operation_linux import (
    verify_controller_scheduler_operation_package, _normalizer_payload, _request_from_completion,
    _read_regular, _FILES as GATEWAY_FILES,
)
from .controller_scheduler_inventory_client import LocalInventoryClient, REQUEST, RESPONSE
from .host_clock import HostClockSource, read_host_clock_ns
from .production_native_run_registry import encode_production_native_run_plan
from .storage.json_controller_scheduler_operation import decode_controller_scheduler_operation, encode_controller_scheduler_operation

DEFAULT_ROOT = Path('/var/lib/ambit/controller-scheduler-inventory')


def _clock() -> int:
    return read_host_clock_ns(HostClockSource.BOOTTIME)


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def initialize_inventory(*, store: ControllerCaptureStore, launch_plan: Path, launch_plan_sha256: str,
        inventory_root: Path, normalizer_path: Path, clock: Callable[[], int] = _clock,
        observer: Callable[[int], ControllerProcessObservation] | None = None) -> None:
    _digest(launch_plan_sha256)
    if any(not path.is_absolute() or '..' in path.parts for path in (launch_plan, normalizer_path, inventory_root)):
        raise ValueError('scheduler inventory paths must be absolute and canonical')
    payload = store._read(launch_plan)
    launch = decode_controller_launch_plan(payload)
    if launch['schema_version'] != 'ambit.controller-launch-plan/v0.6':
        raise ValueError('live scheduler inventory requires a v0.6 launch plan')
    if store._root(launch['run_id']).exists() or store._root(launch['run_id']).is_symlink():
        raise ValueError('scheduler inventory must be initialized before enrollment')
    if _sha(payload) != launch_plan_sha256:
        raise ValueError('scheduler inventory launch digest disagrees')
    _digest(store.runtime_sha256)
    store._directory(inventory_root.parent)
    normalizer = _normalizer_payload(normalizer_path)
    host = observe_controller_process(pid=os.getpid()) if observer is None else observer(os.getpid())
    frozen = store.registry.load(launch['run_id'])
    root = inventory_root
    root.mkdir(mode=0o700)
    header = {'schema_version': 'ambit.controller-scheduler-inventory-input/v0.1', 'run_id': frozen.run_id,
        'task_id': frozen.task_id, 'plan_sha256': _sha(encode_production_native_run_plan(frozen)),
        'launch_plan': str(launch_plan), 'launch_plan_sha256': launch_plan_sha256,
        'normalizer_path': str(normalizer_path), 'normalizer_sha256': _sha(normalizer),
        'runtime_sha256': store.runtime_sha256, 'initialized_boottime_ns': clock(),
        'source_host': host.source_host, 'boot_id': host.boot_id}
    store._write(root / 'header.json', _canonical(header))
    store._write(root / 'head.json', _canonical({'attempt_count': 0, 'begin_chain_sha256': _sha(_canonical(header))}), mode=0o600)
    store._write(root / 'lock', b'', mode=0o600)
    store._sync_directories(root, root.parent)


@contextmanager
def _lock(store: ControllerCaptureStore, root: Path) -> Iterator[None]:
    store._directory(root)
    fd = os.open(root / 'lock', os.O_RDWR | os.O_NOFOLLOW)
    try:
        metadata = os.fstat(fd)
        if (not stat.S_ISREG(metadata.st_mode) or metadata.st_uid != store.trusted_uid
                or stat.S_IMODE(metadata.st_mode) != 0o600 or metadata.st_nlink != 1 or metadata.st_size != 0):
            raise ValueError('scheduler inventory lock is unsafe')
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def _header(store: ControllerCaptureStore, root: Path) -> tuple[dict, dict, object]:
    store._directory(root)
    raw = store._read(root / 'header.json')
    header = json.loads(raw)
    expected_fields = {'schema_version', 'run_id', 'task_id', 'plan_sha256', 'launch_plan', 'launch_plan_sha256',
                       'normalizer_path', 'normalizer_sha256', 'runtime_sha256', 'initialized_boottime_ns', 'source_host', 'boot_id'}
    if (not isinstance(header, dict) or set(header) != expected_fields or raw != _canonical(header)
            or header['schema_version'] != 'ambit.controller-scheduler-inventory-input/v0.1'
            or header['runtime_sha256'] != store.runtime_sha256
            or type(header['initialized_boottime_ns']) is not int or header['initialized_boottime_ns'] < 0):
        raise ValueError('scheduler inventory header disagrees')
    payload = store._read(Path(header['launch_plan']))
    launch = decode_controller_launch_plan(payload)
    plan = store.registry.load(header['run_id'])
    with store._lock:
        state, _ = store._load(header['run_id'])
    if (launch['schema_version'] != 'ambit.controller-launch-plan/v0.6'
            or launch['run_id'] != header['run_id'] or _sha(payload) != header['launch_plan_sha256']
            or state.enrollment['launch_plan_sha256'] != header['launch_plan_sha256']
            or plan.task_id != header['task_id'] or _sha(encode_production_native_run_plan(plan)) != header['plan_sha256']
            or not header['initialized_boottime_ns'] <= state.enrollment['observed_monotonic_ns']
            or header['source_host'] != state.subject.source_host or header['boot_id'] != state.subject.boot_id
            or _sha(_normalizer_payload(Path(header['normalizer_path']))) != header['normalizer_sha256']):
        raise ValueError('scheduler inventory frozen controls disagree')
    return header, launch, state


def _gateway_matches(actor: ControllerProcessObservation, gateway: ControllerProcessObservation) -> None:
    parent = int(gateway.proc_stat.rsplit(b')', 1)[1].split()[1])
    if (parent != actor.pid or gateway.pid == actor.pid or gateway.uid != actor.uid
            or gateway.source_host != actor.source_host or gateway.boot_id != actor.boot_id
            or gateway.cgroup_id != actor.cgroup_id or gateway.proc_cgroup != actor.proc_cgroup):
        raise ValueError('scheduler inventory gateway is outside the enrolled controller lifetime')


def replay_open_inventory(*, store: ControllerCaptureStore, root: Path, _verify_sources: bool = True) -> list[dict]:
    header, _launch, state = _header(store, root)
    head_raw = store._read(root / 'head.json', journal=True)
    head = json.loads(head_raw)
    if (set(head) != {'attempt_count', 'begin_chain_sha256'} or _canonical(head) != head_raw
            or type(head['attempt_count']) is not int or head['attempt_count'] < 0):
        raise ValueError('scheduler inventory head is invalid')
    names = {p.name for p in root.iterdir()} - {'header.json', 'head.json', 'lock', 'summary.json', 'closure.json', 'SHA256SUMS'}
    if names != {'attempt-%06d' % i for i in range(1, len(names) + 1)}:
        raise ValueError('scheduler inventory attempt coverage has a gap or unknown member')
    if len(names) != head['attempt_count']:
        raise ValueError('scheduler inventory registered attempt was omitted')
    entries, seen_ids, previous = [], set(), state.enrollment['observed_monotonic_ns']
    chain = _sha(store._read(root / 'header.json'))
    for sequence in range(1, len(names) + 1):
        directory = root / ('attempt-%06d' % sequence)
        store._directory(directory)
        if {p.name for p in directory.iterdir()} not in ({'begin.json'}, {'begin.json', 'gateway'}, {'begin.json', 'complete.json', 'gateway'}):
            raise ValueError('scheduler inventory attempt inventory disagrees')
        raw = store._read(directory / 'begin.json')
        begin = json.loads(raw)
        if (set(begin) != {'sequence', 'request', 'destination', 'gateway', 'parent', 'observed_boottime_ns', 'previous_begin_sha256'}
                or raw != _canonical(begin) or type(begin['sequence']) is not int or begin['sequence'] != sequence
                or begin['previous_begin_sha256'] != chain
                or type(begin['observed_boottime_ns']) is not int or begin['observed_boottime_ns'] < previous):
            raise ValueError('scheduler inventory begin record disagrees')
        request = decode_controller_scheduler_operation(_canonical(begin['request']))
        parent, gateway = _subject(begin['parent']), _subject(begin['gateway'])
        _gateway_matches(parent, gateway)
        if (parent.identity_key != state.subject.identity_key or request.run_id != header['run_id']
                or request.schema_version != 'ambit.controller-scheduler-operation/v0.2'
                or request.source_sequence != sequence or request.operation_id in seen_ids
                or request.controller_pid != parent.pid or request.controller_process_start_ticks != parent.process_start_ticks
                or request.gateway_pid != gateway.pid or request.gateway_process_start_ticks != gateway.process_start_ticks
                or request.source_host != gateway.source_host or request.boot_id != gateway.boot_id
                or request.finished_monotonic_ns is not None or request.started_monotonic_ns > begin['observed_boottime_ns']
                or not isinstance(begin['destination'], str) or '\0' in begin['destination'] or not Path(begin['destination']).is_absolute()
                or '..' in Path(begin['destination']).parts):
            raise ValueError('scheduler inventory request or kernel identity disagrees')
        completion = None
        if (directory / 'complete.json').exists():
            payload = store._read(directory / 'complete.json')
            completion = json.loads(payload)
            if (set(completion) != {'sequence', 'manifest_sha256', 'gateway', 'parent', 'observed_boottime_ns'}
                    or payload != _canonical(completion) or type(completion['sequence']) is not int
                    or completion['sequence'] != sequence or type(completion['observed_boottime_ns']) is not int
                    or completion['observed_boottime_ns'] < begin['observed_boottime_ns']
                    or _subject(completion['gateway']).identity_key != gateway.identity_key
                    or _subject(completion['parent']).identity_key != parent.identity_key
                    or _subject(completion['gateway']).executable_sha256 != gateway.executable_sha256
                    or _subject(completion['parent']).executable_sha256 != parent.executable_sha256):
                raise ValueError('scheduler inventory completion identity disagrees')
            if _verify_sources:
                _verify_completion(header, begin, completion, directory / 'gateway')
        entries.append({'sequence': sequence, 'request': begin['request'], 'begin': begin, 'completion': completion})
        seen_ids.add(request.operation_id)
        previous = begin['observed_boottime_ns']
        chain = _sha(raw)
    if chain != head['begin_chain_sha256']:
        raise ValueError('scheduler inventory begin chain disagrees')
    return entries


def _verify_completion(header: dict, begin: dict, completion: dict, directory: Path | None = None) -> None:
    _digest(completion['manifest_sha256'])
    result = verify_controller_scheduler_operation_package(Path(begin['destination']) if directory is None else directory,
        normalizer_path=Path(header['normalizer_path']))
    if (result.manifest_sha256 != completion['manifest_sha256']
            or json.loads(encode_controller_scheduler_operation(_request_from_completion(result.observation))) != begin['request']
            or result.observation.finished_monotonic_ns < begin['observed_boottime_ns']
            or result.observation.finished_monotonic_ns > completion['observed_boottime_ns']):
        raise ValueError('scheduler inventory completion package disagrees')


def handle_inventory_request(*, store: ControllerCaptureStore, root: Path, peer_pid: int, peer_uid: int,
        payload: bytes, observer: Callable[[int], ControllerProcessObservation] | None = None,
        clock: Callable[[], int] = _clock) -> bytes:
    value = json.loads(payload)
    if (len(payload) > 65536 or not isinstance(value, dict) or _canonical(value) != payload
            or value.get('schema_version') != REQUEST or value.get('action') not in {'begin', 'complete'}):
        raise ValueError('scheduler inventory request is invalid')
    with _lock(store, root):
        if (root / 'SHA256SUMS').exists() or (root / 'closure.json').exists():
            raise ValueError('scheduler inventory is closed')
        header, _launch, state = _header(store, root)
        observe = (lambda pid: observe_controller_process(pid=pid)) if observer is None else observer
        gateway, actor = observe(peer_pid), observe(state.subject.pid)
        _gateway_matches(actor, gateway)
        if (value.get('run_id') != header['run_id'] or peer_uid != actor.uid or gateway.pid != peer_pid
                or actor.identity_key != state.subject.identity_key):
            raise ValueError('scheduler inventory peer identity disagrees')
        # Existing snapshots are private immutable receiver outputs. Avoid reading
        # all prior raw command output for each append; sealing/offline replay
        # always verifies every snapshot independently.
        entries = replay_open_inventory(store=store, root=root, _verify_sources=False)
        if value['action'] == 'begin':
            if set(value) != {'schema_version', 'run_id', 'action', 'request', 'destination'}:
                raise ValueError('scheduler inventory begin fields disagree')
            request = decode_controller_scheduler_operation(_canonical(value['request']))
            if any(item['request']['operation_id'] == request.operation_id for item in entries):
                raise ValueError('scheduler operation is already registered')
            sequence = len(entries) + 1
            request = replace(request, source_sequence=sequence)
            begin = {'sequence': sequence, 'request': json.loads(encode_controller_scheduler_operation(request)),
                     'destination': value['destination'], 'gateway': gateway.document(), 'parent': actor.document(),
                     'observed_boottime_ns': clock(),
                     'previous_begin_sha256': json.loads(store._read(root / 'head.json', journal=True))['begin_chain_sha256']}
            # Validate the new record's identity and path before durable publication.
            if (request.run_id != header['run_id'] or request.controller_pid != actor.pid
                    or request.schema_version != 'ambit.controller-scheduler-operation/v0.2'
                    or request.controller_process_start_ticks != actor.process_start_ticks
                    or request.gateway_pid != gateway.pid or request.gateway_process_start_ticks != gateway.process_start_ticks
                    or request.boot_id != gateway.boot_id or request.source_host != gateway.source_host
                    or request.finished_monotonic_ns is not None
                    or type(begin['observed_boottime_ns']) is not int
                    or not state.enrollment['observed_monotonic_ns'] <= request.started_monotonic_ns <= begin['observed_boottime_ns']
                    or not isinstance(value['destination'], str) or '\0' in value['destination']
                    or not Path(value['destination']).is_absolute() or '..' in Path(value['destination']).parts):
                raise ValueError('scheduler inventory begin identity or path disagrees')
            directory = root / ('attempt-%06d' % sequence)
            directory.mkdir(mode=0o700)
            store._write(directory / 'begin.json', _canonical(begin))
            store._sync_directories(directory, root)
            next_head = _canonical({'attempt_count': sequence, 'begin_chain_sha256': _sha(_canonical(begin))})
            temporary = root / ('.head-' + uuid.uuid4().hex)
            store._write(temporary, next_head, mode=0o600)
            os.replace(temporary, root / 'head.json')
        else:
            if set(value) != {'schema_version', 'run_id', 'action', 'sequence', 'manifest_sha256'}:
                raise ValueError('scheduler inventory completion fields disagree')
            sequence = value['sequence']
            if type(sequence) is not int or not 1 <= sequence <= len(entries):
                raise ValueError('scheduler inventory completion was not registered')
            entry = entries[sequence - 1]
            if _subject(entry['begin']['gateway']).identity_key != gateway.identity_key:
                raise ValueError('scheduler inventory completion gateway lifetime disagrees')
            if (_subject(entry['begin']['gateway']).executable_sha256 != gateway.executable_sha256
                    or _subject(entry['begin']['parent']).executable_sha256 != actor.executable_sha256):
                raise ValueError('scheduler inventory completion executable changed')
            completion = {'sequence': sequence, 'manifest_sha256': value['manifest_sha256'],
                          'gateway': gateway.document(), 'parent': actor.document(), 'observed_boottime_ns': clock()}
            directory = root / ('attempt-%06d' % sequence)
            _verify_completion(header, entry['begin'], completion,
                None if entry['completion'] is None else directory / 'gateway')
            if entry['completion'] is None:
                snapshot = directory / 'gateway'
                snapshot.mkdir(mode=0o700)
                source = Path(entry['begin']['destination'])
                for name in sorted(GATEWAY_FILES - {'SHA256SUMS'}):
                    store._write(snapshot / name, _read_regular(source / name, 'gateway custody ' + name,
                        allow_empty=name in {'stdout.raw', 'stderr.raw'}))
                store._write(snapshot / 'SHA256SUMS', _read_regular(source / 'SHA256SUMS', 'gateway custody manifest'))
                _verify_completion(header, entry['begin'], completion, snapshot)
                store._sync_directories(snapshot, directory)
                store._write(directory / 'complete.json', _canonical(completion))
            elif entry['completion']['manifest_sha256'] != completion['manifest_sha256']:
                raise ValueError('scheduler inventory completion cannot be replaced')
        replay_open_inventory(store=store, root=root, _verify_sources=False)
        store._sync_directories(directory, root)
        return _canonical({'schema_version': RESPONSE, 'run_id': header['run_id'], 'action': value['action'],
                           'sequence': sequence, 'verification': 'pass'})


def _process_source(store: ControllerCaptureStore, root: Path, process_capture: Path, digest: str) -> tuple[dict, dict, list]:
    header, _launch, state = _header(store, root)
    process = verify_controller_process_capture(store=store, directory=process_capture, expected_manifest_sha256=digest)
    binding = json.loads(store._read(process_capture / 'binding.json'))
    if (process['process_channel_clean'] is not True or process['run_id'] != header['run_id']
            or process['task_id'] != header['task_id'] or process['controller_process_identity'] != state.subject.process_identity
            or process['source_host'] != header['source_host'] or process['clock_domain_id'] != 'linux-boottime:' + header['boot_id']
            or binding['launch_plan_sha256'] != header['launch_plan_sha256']):
        raise ValueError('scheduler inventory process source disagrees')
    entries = replay_open_inventory(store=store, root=root)
    finish = process['controller_finished_boottime_ns']
    if any(entry['begin']['observed_boottime_ns'] > finish
           or (entry['completion'] is not None and entry['completion']['observed_boottime_ns'] > finish) for entry in entries):
        raise ValueError('scheduler inventory event exceeds controller lifetime')
    return header, process, entries


def _report(header: dict, process: dict, entries: list, closure: dict) -> dict:
    completed = sum(entry['completion'] is not None for entry in entries)
    if (set(closure) != {'schema_version', 'process_capture', 'process_manifest_sha256', 'closed_boottime_ns',
                         'source_host', 'boot_id', 'target_cgroup_id', 'cgroup_populated'}
            or closure['schema_version'] != 'ambit.controller-scheduler-inventory-closure/v0.1'
            or closure['source_host'] != header['source_host'] or closure['boot_id'] != header['boot_id']
            or closure['cgroup_populated'] is not False or type(closure['target_cgroup_id']) is not int
            or type(closure['closed_boottime_ns']) is not int
            or closure['closed_boottime_ns'] < process['controller_finished_boottime_ns']):
        raise ValueError('scheduler inventory closure disagrees')
    return {'schema_version': 'ambit.controller-scheduler-inventory/v0.1', 'run_id': header['run_id'],
        'task_id': header['task_id'], 'scope': 'registered-gateway-attempts',
        'process_capture_manifest_sha256': closure['process_manifest_sha256'],
        'registered_attempt_count': len(entries), 'completed_attempt_count': completed,
        'pending_attempt_count': len(entries) - completed, 'registered_inventory_closed': True,
        'all_scheduler_access_covered': False, 'not_applicable_established': False,
        'attempts': [{'sequence': entry['sequence'], 'operation_id': entry['request']['operation_id'],
                      'request_sha256': _sha(encode_controller_scheduler_operation(
                          decode_controller_scheduler_operation(_canonical(entry['request'])))),
                      'destination': entry['begin']['destination'],
                      'state': 'completed' if entry['completion'] is not None else 'interrupted-or-uncompleted',
                      'gateway_manifest_sha256': None if entry['completion'] is None else entry['completion']['manifest_sha256']}
                     for entry in entries], 'full_workflow_qualified': False, 'verification': 'pass'}


def seal_inventory(*, store: ControllerCaptureStore, root: Path, process_capture: Path,
        process_manifest_sha256: str, clock: Callable[[], int] = _clock,
        scope_empty: Callable[[Path, int], bool] | None = None) -> dict:
    """Close registrations after observed controller completion and an empty owned scope."""
    with _lock(store, root):
        if any((root / name).exists() for name in ('closure.json', 'summary.json', 'SHA256SUMS')):
            raise ValueError('scheduler inventory is already closing or sealed')
        header, process, entries = _process_source(store, root, process_capture, process_manifest_sha256)
        state, _ = store._load(header['run_id'])
        launch = decode_controller_launch_plan(store._read(Path(header['launch_plan'])))
        cgroup = Path(launch['cgroup_directory'])
        if scope_empty is None:
            before = cgroup.lstat()
            if (not stat.S_ISDIR(before.st_mode) or before.st_uid != store.trusted_uid
                    or before.st_ino != state.subject.cgroup_id or _controller_scope_populated(cgroup)
                    or cgroup.lstat().st_ino != before.st_ino):
                raise ValueError('scheduler inventory controller scope is not empty or changed')
        elif scope_empty(cgroup, state.subject.cgroup_id) is not True:
            raise ValueError('scheduler inventory controller scope is not empty')
        closure = {'schema_version': 'ambit.controller-scheduler-inventory-closure/v0.1',
            'process_capture': str(process_capture), 'process_manifest_sha256': process_manifest_sha256,
            'closed_boottime_ns': clock(), 'source_host': header['source_host'], 'boot_id': header['boot_id'],
            'target_cgroup_id': state.subject.cgroup_id, 'cgroup_populated': False}
        report = _report(header, process, entries, closure)
        store._write(root / 'closure.json', _canonical(closure))
        (root / 'head.json').chmod(0o400)
        store._write(root / 'summary.json', _canonical(report))
        marker = _manifest(root, store.trusted_uid)
        store._write(root / 'SHA256SUMS', marker)
        store._sync_directories(root, root.parent)
        return {**report, 'manifest_sha256': _sha(marker)}


def verify_inventory(*, store: ControllerCaptureStore, root: Path, expected_manifest_sha256: str) -> dict:
    _digest(expected_manifest_sha256)
    store._directory(root)
    marker = store._read(root / 'SHA256SUMS')
    if _sha(marker) != expected_manifest_sha256 or marker != _manifest(root, store.trusted_uid):
        raise ValueError('scheduler inventory manifest disagrees')
    closure_payload = store._read(root / 'closure.json')
    closure = json.loads(closure_payload)
    if closure_payload != _canonical(closure):
        raise ValueError('scheduler inventory closure is not canonical')
    header, process, entries = _process_source(store, root, Path(closure['process_capture']), closure['process_manifest_sha256'])
    state, _ = store._load(header['run_id'])
    if closure['target_cgroup_id'] != state.subject.cgroup_id:
        raise ValueError('scheduler inventory closure cgroup identity disagrees')
    report = _report(header, process, entries, closure)
    if store._read(root / 'summary.json') != _canonical(report) or marker != _manifest(root, store.trusted_uid):
        raise ValueError('scheduler inventory semantic replay disagrees')
    return {**report, 'manifest_sha256': expected_manifest_sha256}
