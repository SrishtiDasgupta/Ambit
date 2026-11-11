"""Lifetime-pinned native collector death injection and retained-prefix replay."""
from __future__ import annotations

import json
import signal
import stat
import subprocess
import time
from pathlib import Path

from . import controller_capture_qualification as base
from .controller_capture import ControllerCaptureStore, _canonical, _subject
from .controller_capture_fault_controls import PinnedProcess, clock, validate_collector
from .controller_capture_launcher_linux import _controller_scope_populated
from .controller_network_capture import _sources, _configuration
from .network_dynamic_runtime import ROLES, _context_matches
from .storage.jsonl_network_sensor_records import decode_network_sensor_record

EXIT_CASES = {'dns-exit': 'dns', 'shutdown-exit': 'socket-connect-shutdown',
              'transfer-exit': 'socket-lifecycle-transfer'}
_FIELDS = {'schema_version', 'run_id', 'role', 'receiver_pid', 'subjects', 'worker',
           'signal', 'pidfd_signalling', 'signal_boottime_ns', 'completed_boottime_ns',
           'collector_exits', 'worker_exited', 'cgroup_populated_after', 'receiver_alive', 'launch_disposition'}


def validate_exit_proof(proof: dict, *, run_id: str, role: str) -> None:
    if (not isinstance(proof, dict) or set(proof) != _FIELDS or proof['schema_version'] != 'ambit.controller-network-collector-exit/v0.1'
            or proof['run_id'] != run_id or proof['role'] != role or role not in ROLES
            or type(proof['receiver_pid']) is not int or proof['receiver_pid'] <= 0
            or proof['pidfd_signalling'] is not True or type(proof['signal']) is not int or proof['signal'] != 9
            or proof['worker_exited'] is not True or proof['receiver_alive'] is not True
            or proof['cgroup_populated_after'] is not False or proof['launch_disposition'] != 'launch-failed'
            or not isinstance(proof['subjects'], dict) or not isinstance(proof['collector_exits'], dict)
            or set(proof['subjects']) != set(ROLES) or set(proof['collector_exits']) != set(ROLES)
            or any(value is not True for value in proof['collector_exits'].values())
            or any(type(proof[k]) is not int or proof[k] < 0 for k in ('signal_boottime_ns', 'completed_boottime_ns'))
            or not 0 <= proof['completed_boottime_ns'] - proof['signal_boottime_ns'] <= 60_000_000_000):
        raise ValueError('network collector exit proof is incomplete or disagrees')


def _scope_population(cgroup: Path, expected_id: int) -> bool:
    before = cgroup.lstat()
    if (not stat.S_ISDIR(before.st_mode) or before.st_uid != 0 or before.st_ino != expected_id
            or before.st_mode & (stat.S_IWGRP | stat.S_IWOTH)):
        raise ValueError('collector exit cgroup identity changed')
    populated = _controller_scope_populated(cgroup)
    after = cgroup.lstat()
    if (before.st_dev, before.st_ino, before.st_mode, before.st_uid) != (after.st_dev, after.st_ino, after.st_mode, after.st_uid):
        raise ValueError('collector exit cgroup identity changed')
    return populated


def inject_exit(configuration: dict, store: ControllerCaptureStore, directory: Path,
                receiver: subprocess.Popen, run_id: str, role: str) -> None:
    if role not in ROLES:
        raise ValueError('unsupported collector exit target')
    root = directory / 'launch/network-capture'
    state, records = store._load(run_id)
    launch, launch_sha, profile, _ = _sources(store, root)
    cgroup = Path(launch['cgroup_directory'])
    config = _configuration(profile, run_id=run_id, cluster=store.registry.load(run_id).cluster_name,
        launch_sha=launch_sha, cgroup=cgroup, cgroup_id=state.subject.cgroup_id)
    if (launch['run_id'] != run_id or len(records) != 1
            or store._read(root / 'native/configuration.json') != _canonical(config)
            or not _scope_population(cgroup, state.subject.cgroup_id)):
        raise ValueError('collector exit scope or waiting worker disagrees')
    handles = {}
    worker = None
    try:
        for name in ROLES:
            context = decode_network_sensor_record(store._read(root / 'native' / name / 'context.jsonl'))
            _context_matches(context, config, name, state.enrollment['observed_monotonic_ns'])
            if context.boot_id != state.subject.boot_id or context.node_name != state.subject.source_host:
                raise ValueError('collector exit context host or boot disagrees')
            handle = PinnedProcess.open(context.collector_pid)
            handles[name] = handle
            validate_collector(handle.subject, collector_pid=context.collector_pid,
                collector_sha256=profile['producers'][name]['collector_sha256'], receiver_pid=receiver.pid,
                boot_id=state.subject.boot_id, source_host=state.subject.source_host)
        worker = PinnedProcess.open(state.subject.pid)
        if (worker.subject.identity_key != state.subject.identity_key
                or worker.subject.executable_sha256 != state.subject.executable_sha256
                or len({handle.subject.identity_key for handle in handles.values()}) != len(ROLES)):
            raise ValueError('network fault worker lifetime changed')
        started = clock()
        handles[role].send(signal.SIGKILL)
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            status = base._client(configuration, 'src.ambit.controller_launch_cli',
                ['status', run_id, '--socket', str(base._socket(configuration))])
            if time.monotonic() >= deadline:
                raise TimeoutError('collector death was not detected within the bounded interval')
            if status['disposition'] == 'launch-failed':
                break
            if status['disposition'] != 'running':
                raise ValueError('collector death did not fail the launch')
            time.sleep(0.1)
        else:
            raise TimeoutError('collector death was not detected within the bounded interval')
        proof = dict(schema_version='ambit.controller-network-collector-exit/v0.1', run_id=run_id,
            role=role, receiver_pid=receiver.pid, subjects={name: h.subject.document() for name, h in handles.items()},
            worker=worker.subject.document(), signal=9, pidfd_signalling=True, signal_boottime_ns=started,
            collector_exits={name: h.exited() for name, h in handles.items()},
            worker_exited=worker.exited(), cgroup_populated_after=_scope_population(cgroup, state.subject.cgroup_id),
            receiver_alive=receiver.poll() is None, launch_disposition=status['disposition'],
            completed_boottime_ns=clock())
        validate_exit_proof(proof, run_id=run_id, role=role)
        store._write(directory / 'collector-exit.json', _canonical(proof))
    finally:
        if worker is not None:
            worker.close()
        for handle in handles.values():
            handle.close()


def verify_exit(store: ControllerCaptureStore, directory: Path, run_id: str, role: str) -> dict:
    from .controller_capture_fault_qualification import _failure_native
    state, records = store._load(run_id)
    payload = store._read(directory / 'collector-exit.json')
    proof = json.loads(payload)
    validate_exit_proof(proof, run_id=run_id, role=role)
    if payload != _canonical(proof):
        raise ValueError('collector exit proof is not canonical')
    worker = _subject(proof['worker'])
    if (worker.identity_key != state.subject.identity_key
            or worker.executable_sha256 != state.subject.executable_sha256 or len(records) != 1
            or not state.enrollment['observed_monotonic_ns'] <= records[0]['observed_monotonic_ns']
            <= proof['signal_boottime_ns']):
        raise ValueError('collector exit worker enrollment or phase disagrees')
    output = directory / 'launch'
    root = output / 'network-capture'
    launch, launch_sha, profile, _ = _sources(store, root)
    config = _configuration(profile, run_id=run_id, cluster=store.registry.load(run_id).cluster_name,
        launch_sha=launch_sha, cgroup=Path(launch['cgroup_directory']), cgroup_id=state.subject.cgroup_id)
    if launch['run_id'] != run_id or store._read(root / 'native/configuration.json') != _canonical(config):
        raise ValueError('collector exit native configuration disagrees')
    for boundary in (output, root, root / 'native'):
        if any((boundary / name).exists() for name in ('SHA256SUMS', 'summary.json', 'launch-result.json')):
            raise ValueError('collector exit published a successful capture')
    if json.loads(store._read(root / 'native/failure.json')) != {
            'run_id': run_id, 'reason': 'controller launch interrupted before network evidence finalization'}:
        raise ValueError('collector exit lacks native abort evidence')
    if {item.name for item in root.iterdir()} != {'launch-source.json', 'profile.json', 'native'}:
        raise ValueError('collector exit adapter inventory disagrees')
    if {item.name for item in (root / 'native').iterdir()} != {'configuration.json', 'failure.json', *ROLES}:
        raise ValueError('collector exit native inventory disagrees')
    identities = set()
    for name in ROLES:
        native = root / 'native' / name
        context = decode_network_sensor_record(store._read(native / 'context.jsonl'))
        _context_matches(context, config, name, state.enrollment['observed_monotonic_ns'])
        subject = _subject(proof['subjects'][name])
        validate_collector(subject, collector_pid=context.collector_pid,
            collector_sha256=config['producers'][name]['collector_sha256'], receiver_pid=proof['receiver_pid'],
            boot_id=state.subject.boot_id, source_host=state.subject.source_host)
        identities.add(subject.identity_key)
        if (context.boot_id != state.subject.boot_id or context.node_name != state.subject.source_host
                or context.target_cgroup_id != state.subject.cgroup_id
                or context.target_cgroup_path != config['target_cgroup']
                or context.sensor_binary_sha256 != config['producers'][name]['collector_sha256']
                or context.started_boot_ns > proof['signal_boottime_ns']):
            raise ValueError('collector exit context disagrees with frozen scope')
        # SIGKILL can leave no terminal. That absence is retained, never repaired.
        names = {item.name for item in native.iterdir()}
        required = {'context.jsonl', 'events.raw', 'collector.stderr'}
        if not required <= names or names - required - {'terminal.json'}:
            raise ValueError('collector exit producer inventory disagrees')
        for filename in names:
            base._file(native / filename)
    if len(identities) != len(ROLES):
        raise ValueError('collector exit producer identities are duplicated')
    for channel in ('process', 'filesystem', 'executable'):
        _failure_native(store, output / (channel + '-capture'), run_id, channel)
    return dict(case=next(case for case, target in EXIT_CASES.items() if target == role),
        run_id=run_id, role=role, network_collector_exit_qualified=True, owned_collectors_exited=3,
        worker_exited=True, receiver_alive=True, cgroup_populated_after=False,
        successful_launch_published=False, raw_failure_prefixes_retained=True,
        scientific_measurement=False, full_workflow_qualified=False)
