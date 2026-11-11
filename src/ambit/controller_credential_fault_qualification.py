"""Qualification of unsafe credential input rejection, not arbitrary reader faults.

Only an unsealed capture-local policy's mode is changed. No bytes, sealed
snapshots, policy authority, or terminal counters are rewritten.
"""
from __future__ import annotations

import json
import os
import signal
import socket
import stat
import subprocess
import time
from pathlib import Path
from typing import Callable

from . import controller_capture_qualification as base
from .controller_capture import ControllerCaptureStore, _canonical, _subject
from .controller_capture_transport import ControllerCaptureClient, peer_identity, receive_line
from .controller_capture_fault_controls import PinnedProcess, clock, validate_collector
from .controller_credential_lifecycle import _cell
from .controller_network_collector_exit import _scope_population
from .controller_network_capture import _sources, _configuration
from .network_dynamic_runtime import ROLES, _context_matches
from .schemas.state_change_records import WorkflowStageV02
from .storage.jsonl_network_sensor_records import decode_network_sensor_record

CASE = 'credential-policy-unsafe'
REJECTION = {'verification': 'fail', 'reason': 'controller-capture-rejected'}


def second_request(run_id: str) -> dict[str, object]:
    return {'schema_version': 'ambit.controller-capture-request/v0.1', 'action': 'record',
            'run_id': run_id, 'event': {'sequence': 2, 'stage': 'prepare', 'kind': 'end-tool',
                                     'payload_sha256': base._sha(_canonical({'released': True}))}}


def verify_worker_responses(payload: bytes, run_id: str) -> None:
    if payload != _canonical({'request': second_request(run_id), 'responses': [REJECTION, REJECTION]}):
        raise ValueError('credential fault lacks exact initial and retry rejection responses')


def worker(configuration: dict[str, object], ready: Callable[[], None]) -> None:
    """Retain actual root-peer responses and remain alive for launcher containment."""
    # The launcher's normal five-second TERM grace lets the socket exchange finish;
    # the worker then requires the launcher's owned-scope KILL, rather than exiting
    # itself and accidentally making finalization the only failure detector.
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    client = ControllerCaptureClient(run_id=configuration['run_id'], socket_path=Path(configuration['socket']))
    client.propose(stage=WorkflowStageV02.PREPARE, kind='begin-tool', payload=_canonical({'action': 'await-injection'}))
    ready()
    responses = []
    request = second_request(configuration['run_id'])
    for _ in range(2):
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.settimeout(1)
            connection.connect(configuration['socket'])
            if peer_identity(connection)[1] != 0:
                raise ValueError('credential fault response peer is not trusted root')
            connection.sendall(_canonical(request))
            responses.append(json.loads(receive_line(connection)))
    payload = _canonical({'request': request, 'responses': responses})
    verify_worker_responses(payload, configuration['run_id'])
    os.write(1, payload)
    while True:
        signal.pause()


def _identity(metadata: os.stat_result) -> dict[str, int]:
    return {'device': metadata.st_dev, 'inode': metadata.st_ino, 'uid': metadata.st_uid,
            'size': metadata.st_size, 'mode': stat.S_IMODE(metadata.st_mode),
            'mtime_ns': metadata.st_mtime_ns, 'nlink': metadata.st_nlink}


def make_policy_unsafe(store: ControllerCaptureStore, root: Path, launch_sha: str) -> dict[str, object]:
    """Change only the unsealed owned copy, through a checked descriptor."""
    store._directory(root)
    if (root / 'SHA256SUMS').exists() or (root / 'failure.json').exists():
        raise ValueError('credential injection requires an unsealed live lifecycle')
    source = store._read(root / 'launch-plan.json')
    plan = json.loads(source)
    if base._sha(source) != launch_sha or Path(plan['output_directory']) / 'credential-capture' != root:
        raise ValueError('credential injection launch binding disagrees')
    state, records = store._load(plan['run_id'])
    if len(records) != 1 or state.enrollment['launch_plan_sha256'] != launch_sha:
        raise ValueError('credential injection requires one completed boundary')
    first = _cell(store, root, records[0], plan)
    policy = root / 'classification.json'
    payload = store._read(policy)
    if (base._sha(payload) != plan['credential_classification_sha256']
            or store._read(Path(plan['credential_classification'])) != payload):
        raise ValueError('credential injection policy digest disagrees')
    descriptor = os.open(policy, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        metadata = os.fstat(descriptor)
        before = _identity(metadata)
        if (not stat.S_ISREG(metadata.st_mode) or before['uid'] != store.trusted_uid
                or before['nlink'] != 1 or before['mode'] != 0o400
                or os.read(descriptor, len(payload) + 1) != payload):
            raise ValueError('credential injection policy descriptor disagrees')
        started = clock()
        os.fchmod(descriptor, 0o600)
        os.fsync(descriptor)
        after = _identity(os.fstat(descriptor))
        if after != {**before, 'mode': 0o600} or _identity(policy.lstat()) != after:
            raise ValueError('credential injection changed more than the policy mode')
        return {'launch_plan_sha256': launch_sha, 'classification_sha256': base._sha(payload),
                'first_snapshot_manifest_sha256': first['manifest_sha256'],
                'policy_before': before, 'policy_after': after,
                'injection_started_boottime_ns': started, 'injection_finished_boottime_ns': clock()}
    finally:
        os.close(descriptor)


def verify_failed_boundary(store: ControllerCaptureStore, output: Path, run_id: str,
                           proof: dict[str, object]) -> dict[str, object]:
    root = output / 'credential-capture'
    store._directory(root)
    source = store._read(root / 'launch-plan.json')
    plan = json.loads(source)
    state, records = store._load(run_id)
    if (plan['run_id'] != run_id or plan['schema_version'] != 'ambit.controller-launch-plan/v0.6'
            or base._sha(source) != proof['launch_plan_sha256']
            or state.enrollment['launch_plan_sha256'] != proof['launch_plan_sha256']
            or plan['credential_classification_sha256'] != proof['classification_sha256']
            or len(records) != 2 or records[1]['sequence'] != 2):
        raise ValueError('credential fault launch or journal binding disagrees')
    if {p.name for p in root.iterdir()} != {'launch-plan.json', 'classification.json', 'lock', 'failure.json',
                                          'proposal-000001', 'proposal-000002'}:
        raise ValueError('credential failure prefix inventory disagrees')
    if any((output / name).exists() for name in ('SHA256SUMS', 'launch-result.json', 'task-exit.json')):
        raise ValueError('credential fault published a successful or normal-exit launch')
    policy = root / 'classification.json'
    metadata = policy.lstat()
    before, after = proof['policy_before'], proof['policy_after']
    if (not stat.S_ISREG(metadata.st_mode) or before['mode'] != 0o400
            or after != {**before, 'mode': 0o600} or after != _identity(metadata)
            or after['uid'] != store.trusted_uid or after['nlink'] != 1
            or base._sha(store._read(policy, journal=True)) != proof['classification_sha256']
            or base._sha(store._read(Path(plan['credential_classification']))) != proof['classification_sha256']):
        raise ValueError('credential fault retained policy identity or digest disagrees')
    first = _cell(store, root, records[0], plan)
    if (first['manifest_sha256'] != proof['first_snapshot_manifest_sha256']
            or type(proof['injection_started_boottime_ns']) is not int
            or first['finished_boottime_ns'] > proof['injection_started_boottime_ns']):
        raise ValueError('credential fault first snapshot changed')
    if store._read(root / 'failure.json') != _canonical({'failure_code': 'credential-boundary-incomplete', 'sequence': 2}):
        raise ValueError('credential fault failure sequence disagrees')
    failed = root / 'proposal-000002'
    store._directory(failed)
    if ({p.name for p in failed.iterdir()} != {'event.json'}
            or store._read(failed / 'event.json') != _canonical(records[1])):
        raise ValueError('credential fault failed request or false receipt disagrees')
    return {'completed_snapshot_count': 1, 'failed_sequence': 2}


def inject(configuration: dict, store: ControllerCaptureStore, directory: Path,
           public: Path, receiver: subprocess.Popen, run_id: str) -> None:
    root = directory / 'launch/network-capture'
    state, records = store._load(run_id)
    launch, digest, profile, _ = _sources(store, root)
    cgroup = Path(launch['cgroup_directory'])
    config = _configuration(profile, run_id=run_id, cluster=store.registry.load(run_id).cluster_name,
        launch_sha=digest, cgroup=cgroup, cgroup_id=state.subject.cgroup_id)
    if len(records) != 1 or not _scope_population(cgroup, state.subject.cgroup_id):
        raise ValueError('credential fault waiting worker disagrees')
    handles, pinned_worker = {}, None
    try:
        for role in ROLES:
            context = decode_network_sensor_record(store._read(root / 'native' / role / 'context.jsonl'))
            _context_matches(context, config, role, state.enrollment['observed_monotonic_ns'])
            handle = PinnedProcess.open(context.collector_pid)
            handles[role] = handle
            validate_collector(handle.subject, collector_pid=context.collector_pid,
                collector_sha256=profile['producers'][role]['collector_sha256'], receiver_pid=receiver.pid,
                boot_id=state.subject.boot_id, source_host=state.subject.source_host)
        pinned_worker = PinnedProcess.open(state.subject.pid)
        if pinned_worker.subject.identity_key != state.subject.identity_key:
            raise ValueError('credential fault worker lifetime disagrees')
        change = make_policy_unsafe(store, directory / 'launch/credential-capture', digest)
        # Preserve intervention evidence before releasing the measured request.
        store._write(directory / 'credential-injection.json', _canonical(change))
        base._public_write(store, public / 'release', b'release\n')
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            status = base._client(configuration, 'src.ambit.controller_launch_cli',
                ['status', run_id, '--socket', str(base._socket(configuration))])
            if status['disposition'] == 'launch-failed':
                break
            if status['disposition'] != 'running':
                raise ValueError('credential fault did not fail the launch')
            time.sleep(0.1)
        else:
            raise TimeoutError('credential fault containment timed out')
        proof = {'schema_version': 'ambit.controller-credential-policy-fault/v0.1', 'run_id': run_id,
                 'receiver_pid': receiver.pid, 'worker': pinned_worker.subject.document(),
                 'collectors': {role: handle.subject.document() for role, handle in handles.items()},
                 'collector_exits': {role: handle.exited() for role, handle in handles.items()},
                 'worker_exited': pinned_worker.exited(), 'receiver_alive': receiver.poll() is None,
                 'cgroup_populated_after': _scope_population(cgroup, state.subject.cgroup_id),
                 'launch_disposition': status['disposition'], 'completed_boottime_ns': clock()}
        store._write(directory / 'credential-containment.json', _canonical(proof))
    finally:
        if pinned_worker is not None:
            pinned_worker.close()
        for handle in handles.values():
            handle.close()


def verify(store: ControllerCaptureStore, directory: Path, run_id: str) -> dict[str, object]:
    from .controller_capture_fault_qualification import _failure_native
    output = directory / 'launch'
    change_payload = store._read(directory / 'credential-injection.json')
    proof_payload = store._read(directory / 'credential-containment.json')
    change, proof = json.loads(change_payload), json.loads(proof_payload)
    if _canonical(change) != change_payload or _canonical(proof) != proof_payload:
        raise ValueError('credential fault evidence is not canonical')
    if set(change) != {'launch_plan_sha256', 'classification_sha256', 'first_snapshot_manifest_sha256',
                       'policy_before', 'policy_after', 'injection_started_boottime_ns', 'injection_finished_boottime_ns'}:
        raise ValueError('credential injection fields disagree')
    fields = {'schema_version', 'run_id', 'receiver_pid', 'worker', 'collectors', 'collector_exits',
              'worker_exited', 'receiver_alive', 'cgroup_populated_after', 'launch_disposition', 'completed_boottime_ns'}
    if (set(proof) != fields or proof['schema_version'] != 'ambit.controller-credential-policy-fault/v0.1'
            or proof['run_id'] != run_id or type(proof['receiver_pid']) is not int or proof['receiver_pid'] < 1
            or proof['worker_exited'] is not True or proof['receiver_alive'] is not True
            or proof['cgroup_populated_after'] is not False or proof['launch_disposition'] != 'launch-failed'
            or set(proof['collectors']) != set(ROLES) or set(proof['collector_exits']) != set(ROLES)
            or any(value is not True for value in proof['collector_exits'].values())):
        raise ValueError('credential fault containment is incomplete')
    result = verify_failed_boundary(store, output, run_id, change)
    if {p.name for p in output.iterdir()} != {'stdout.raw', 'stderr.raw', 'process-capture',
            'filesystem-capture', 'executable-capture', 'network-capture', 'credential-capture'}:
        raise ValueError('credential fault launch inventory disagrees')
    state, records = store._load(run_id)
    actor = _subject(proof['worker'])
    times = [change['injection_started_boottime_ns'], change['injection_finished_boottime_ns'], proof['completed_boottime_ns']]
    if (actor.identity_key != state.subject.identity_key or actor.executable_sha256 != state.subject.executable_sha256
            or any(type(t) is not int or t < 0 for t in times) or times != sorted(times)
            or times[-1] - times[0] > 65_000_000_000
            or not records[0]['observed_monotonic_ns'] <= times[0] <= times[1] <= records[1]['observed_monotonic_ns'] <= times[-1]):
        raise ValueError('credential fault subject or request ordering disagrees')
    verify_worker_responses(base._file(output / 'stdout.raw', read=True), run_id)
    if base._file(output / 'stderr.raw', read=True):
        raise ValueError('credential fault worker reported an unrelated error')
    for channel in ('process', 'filesystem', 'executable'):
        _failure_native(store, output / (channel + '-capture'), run_id, channel)
    root = output / 'network-capture'
    launch, digest, profile, _ = _sources(store, root)
    config = _configuration(profile, run_id=run_id, cluster=store.registry.load(run_id).cluster_name,
        launch_sha=digest, cgroup=Path(launch['cgroup_directory']), cgroup_id=state.subject.cgroup_id)
    if digest != change['launch_plan_sha256'] or store._read(root / 'native/configuration.json') != _canonical(config):
        raise ValueError('credential fault network launch binding disagrees')
    if ({p.name for p in root.iterdir()} != {'launch-source.json', 'profile.json', 'native'}
            or {p.name for p in (root / 'native').iterdir()} != {'configuration.json', 'failure.json', *ROLES}):
        raise ValueError('credential fault network inventory disagrees')
    if (root / 'SHA256SUMS').exists() or (root / 'native/SHA256SUMS').exists():
        raise ValueError('credential fault network capture was sealed')
    if store._read(root / 'native/failure.json') != _canonical({
            'run_id': run_id, 'reason': 'controller launch interrupted before network evidence finalization'}):
        raise ValueError('credential fault network abort disagrees')
    identities = set()
    for role in ROLES:
        native = root / 'native' / role
        if {p.name for p in native.iterdir()} != {'context.jsonl', 'events.raw', 'terminal.json', 'collector.stderr'}:
            raise ValueError('credential fault network prefix inventory disagrees')
        context = decode_network_sensor_record(store._read(native / 'context.jsonl'))
        _context_matches(context, config, role, state.enrollment['observed_monotonic_ns'])
        observed = _subject(proof['collectors'][role])
        validate_collector(observed, collector_pid=context.collector_pid,
            collector_sha256=profile['producers'][role]['collector_sha256'], receiver_pid=proof['receiver_pid'],
            boot_id=state.subject.boot_id, source_host=state.subject.source_host)
        identities.add(observed.identity_key)
    if len(identities) != len(ROLES):
        raise ValueError('credential fault collector identities are duplicated')
    return {'case': CASE, 'run_id': run_id, **result, 'credential_policy_failure_qualified': True,
            'rejection_responses': 2, 'worker_exited': True, 'owned_network_collectors_exited': 3,
            'receiver_alive': True, 'cgroup_populated_after': False, 'successful_launch_published': False,
            'credential_lifecycle_published': False, 'arbitrary_reader_failures_qualified': False,
            'scientific_measurement': False, 'full_workflow_qualified': False}
