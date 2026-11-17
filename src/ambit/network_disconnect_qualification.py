"""Focused real-hook calibration; controlled fixture placement is not a launcher.

Reuse the existing socket calibration's pinned artifacts and owned child/cgroup
controls. Verification reads retained evidence and never reexecutes the fixture.
"""
from __future__ import annotations

import argparse
import ctypes
import errno
import hashlib
import json
import os
from pathlib import Path
import socket
import sys

from . import network_socket_subtree_qualification as base
from .controller_capture_fault_controls import validate_collector
from .controller_capture_linux import observe_controller_process
from .network_dynamic_runtime_linux import DynamicNetworkLinuxSystem
from .network_connect_qualification_capture import build_network_socket_operation_stream
from .network_operation_normalizer import normalize_network_operations
from .schemas.network_sensor_records import NetworkSensorStatus, NetworkSocketEvent
from .storage.jsonl_network_sensor_records import encode_network_sensor_record, decode_network_sensor_record
from .storage.jsonl_network_operations import encode_network_operation_record, decode_network_operation_record
from .trusted_capture_inputs import trusted_file


CASES = ('disconnect-length16', 'disconnect-length2', 'outside-sibling')
ROLES = {'shutdown': 'socket-connect-shutdown', 'transfer': 'socket-lifecycle-transfer'}


def _receive_address(sock: socket.socket) -> tuple[str, int]:
    """Establish a real fixture receive port after Linux UDP disassociation."""
    if sock.getsockname()[1] == 0:
        sock.bind(('127.0.0.1', 0))
    address = sock.getsockname()
    if address[0] != '127.0.0.1' or not 0 < address[1] <= 65535:
        raise ValueError('controlled receive address is unavailable')
    return address


def workload(length: int, *, observations: list[dict] | None = None) -> dict:
    """Ordinary unprivileged loopback calls with kernel-derived socket cookies."""
    libc = ctypes.CDLL(None, use_errno=True)
    libc.connect.argtypes = (ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32)
    libc.connect.restype = ctypes.c_int
    if observations is None:
        observations = []
    def cookie(sock):
        return int.from_bytes(sock.getsockopt(socket.SOL_SOCKET, 57, 8), sys.byteorder)  # Linux SO_COOKIE
    def call(name, op, sock, fn, **extra):
        started = base._clock()
        code = 0
        try:
            result = fn()
        except OSError as error:
            code, result = error.errno, None
        observations.append(dict(name=name, operation=op, cookie=cookie(sock), errno=code,
            started=started, finished=base._clock(), **extra))
        return result, code
    def reset(sock, size):
        address = ctypes.create_string_buffer(bytes(16))
        if libc.connect(sock.fileno(), address, size) != 0:
            raise OSError(ctypes.get_errno(), 'controlled disconnect')
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as first, \
         socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as second, \
         socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
        for sock in (first, second, client):
            sock.settimeout(2)
            sock.bind(('127.0.0.1', 0))
        a, b = first.getsockname(), second.getsockname()
        _, code = call('connect-first', 'connect', client, lambda: client.connect(a), peer_port=a[1])
        if code or client.getpeername() != a:
            raise ValueError('first controlled association failed')
        _, code = call('disconnect', 'disconnect', client, lambda: reset(client, length))
        if code:
            raise ValueError('controlled UDP disconnect failed')
        try:
            client.getpeername()
        except OSError as error:
            if error.errno != errno.ENOTCONN:
                raise
        else:
            raise ValueError('disconnected socket still reports a peer')
        local_after_disconnect = client.getsockname()
        receive_address = _receive_address(client)
        # Omit the source address deliberately: absence must stay absent rather
        # than reuse the first peer. The fixture independently knows sender B.
        second.sendto(b'unassociated', receive_address)
        data, code = call('unassociated-receive', 'receive', client, lambda: client.recv(64), byte_count=12)
        if code or data != b'unassociated':
            raise ValueError('unassociated receive failed')
        _, code = call('connect-second', 'connect', client, lambda: client.connect(b), peer_port=b[1])
        if code or client.getpeername() != b or a == b:
            raise ValueError('second controlled association failed')
        _, code = call('send-second', 'send', client, lambda: client.send(b'reconnected'), peer_port=b[1], byte_count=11)
        if code or second.recv(64) != b'reconnected':
            raise ValueError('reconnected payload disagrees')
        # Preserve the previously exposed failed-attempt case explicitly.
        # Repairing the receive fixture must not hide this recorder defect.
        _, code = call('failed-zero-port-send', 'send', second,
            lambda: second.sendto(b'invalid', ('127.0.0.1', 0)), peer_port=0, byte_count=None)
        if code != errno.EINVAL:
            raise ValueError('zero-port negative control did not produce EINVAL')
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as unix:
        _, code = call('failed-unix-disconnect', 'disconnect', unix, lambda: reset(unix, 16))
        if code != errno.EINVAL:
            raise ValueError('negative disconnect control did not produce EINVAL')
    return dict(observations=observations, local_after_disconnect=local_after_disconnect,
                receive_address=receive_address)


def assess(events: tuple, probes: tuple, witnesses: tuple, role: str) -> dict:
    """Join native actor/scope/interval/cookie facts to fixed fixture controls."""
    if role not in ROLES:
        raise ValueError('disconnect recorder role is invalid')
    if tuple(p['case'] for p in probes) != CASES or len(witnesses) != len(probes):
        raise ValueError('disconnect fixture inventory disagrees')
    required = ({'connect-first', 'disconnect', 'connect-second', 'failed-unix-disconnect'}
                if role == 'shutdown' else {'unassociated-receive', 'send-second', 'failed-zero-port-send'})
    matched = []
    for event in events:
        actors = [(index, p) for index, p in enumerate(probes)
                  if p['pid'] == event.common.pid and p['released'] <= event.common.boot_ns <= p['finished']]
        if len(actors) != 1:
            raise ValueError('disconnect native actor/lifetime disagrees')
        index, actor = actors[0]
        if actor['case'] == 'outside-sibling':
            raise ValueError('outside control leaked into target capture')
        if (event.common.tgid != actor['pid'] or event.common.uid != actor['uid']
                or event.common.gid != actor['gid'] or event.common.cgroup_id != actor['cgroup_id']
                or event.common.network_namespace_inode != actor['network_namespace_inode']):
            raise ValueError('disconnect native actor identity disagrees')
        candidates = [w for w in witnesses[index]['observations']
            if w['name'] in required and w['cookie'] == event.socket_cookie
            and w['operation'] == event.operation.value and w['started'] <= event.common.boot_ns <= w['finished']]
        if not candidates:
            continue  # Other explicitly exercised binds/sender/receiver operations remain retained.
        if len(candidates) != 1:
            raise ValueError('disconnect fixture occurrence is ambiguous')
        witness = candidates[0]
        if event.errno != witness['errno']:
            raise ValueError('disconnect native outcome disagrees')
        if witness['operation'] == 'disconnect' or witness['name'] == 'unassociated-receive':
            if event.remote_endpoint is not None:
                raise ValueError('disconnect or unassociated receive reused a stale peer')
        elif event.remote_endpoint is None or event.remote_endpoint.port != witness['peer_port']:
            raise ValueError('disconnect reconnect peer disagrees')
        if witness['operation'] in ('send', 'receive') and event.bytes_transferred != witness['byte_count']:
            raise ValueError('disconnect native byte count disagrees')
        matched.append((index, witness['name']))
    expected = {(index, name) for index in (0, 1) for name in required}
    if set(matched) != expected or len(matched) != len(expected):
        raise ValueError('disconnect native operation coverage disagrees')
    return dict(role=role, verified_occurrences=len(matched), source_clean=True)


def run(config: dict, root: Path) -> None:
    base.GROUPS.mkdir(mode=0o755, exist_ok=True)
    parent = base.GROUPS / config['qualification_id']
    parent.mkdir(mode=0o755)
    target, sibling = parent / 'target', parent / 'sibling'
    target.mkdir(); sibling.mkdir()
    system = DynamicNetworkLinuxSystem(cluster_name='white-lion')
    handles = {}
    contexts = {}
    receiver = observe_controller_process(pid=os.getpid())
    cfg = dict(cluster_name='white-lion', target_cgroup=str(target), target_cgroup_id=system.scope_id(target),
        producers={native: dict(collector=config[role], collector_sha256=config[role+'_sha256'],
                               bpf_object=config[role+'_bpf'], bpf_object_sha256=config[role+'_bpf_sha256'])
                   for role, native in ROLES.items()})
    try:
        for role, native in ROLES.items():
            directory = root / role; directory.mkdir(mode=0o700)
            started = base._clock()
            handle = system.start(native, cfg, directory); handles[role] = handle
            system.ready(handle, 30)
            contexts[role] = system.context(handle, cfg, started)
            base._write(directory/'context.jsonl', encode_network_sensor_record(contexts[role]))
            base._write(directory/'collector-subject.json', base._canonical(observe_controller_process(pid=handle.process.pid).document()))
        ready = base._clock()
        probes, witnesses = [], []
        for case, group, length in zip(CASES, (target, target, sibling), (16, 2, 16)):
            read_fd, write_fd = os.pipe()
            def fixture():
                observations = []
                try:
                    result = workload(length, observations=observations)
                except (ValueError, OSError) as error:
                    payload = base._canonical(dict(failure=type(error).__name__+': '+str(error),
                                                   observations=observations))
                    os.write(write_fd, payload)
                    raise
                payload = base._canonical(result)
                if len(payload) > 4096 or os.write(write_fd, payload) != len(payload):
                    raise ValueError('short diagnostic witness write')
            try:
                probe = base._probe(case, group, config['uid'], config['gid'], workload=fixture)
                os.close(write_fd); write_fd = -1
                witness = json.loads(os.read(read_fd, 4097))
                probes.append(probe); witnesses.append(witness)
            finally:
                os.close(read_fd)
                if write_fd >= 0: os.close(write_fd)
        if not all(system.live(h) for h in handles.values()) or not system.scope_empty(parent):
            raise ValueError('disconnect control scope/lifecycle did not finish')
        base._write(root/'control.json', base._canonical(dict(probes=probes, witnesses=witnesses,
            ready=ready, stop=base._clock(), receiver=receiver.document(), config=cfg)))
    finally:
        codes = {}
        for role, handle in reversed(tuple(handles.items())):
            try:
                system.request_stop(handle)
                codes[role] = system.wait_stopped(handle, 30)
            except (OSError, ValueError) as error:
                # A failed recorder stop must not prevent stopping the other
                # owned recorder. Preserve the actual error rather than pass.
                codes[role] = dict(error=type(error).__name__+': '+str(error))
        base._write(root/'collector-exits.json', base._canonical(codes))
        for group in (sibling, target, parent):
            if system.scope_empty(group): group.rmdir()
    if codes != {'shutdown': 0, 'transfer': 0}:
        raise ValueError('disconnect collector did not close cleanly: '+json.dumps(codes, sort_keys=True))


def replay(config: dict, root: Path) -> dict:
    if {p.name for p in root.iterdir()} - {
            'configuration.json', 'control.json', 'collector-exits.json',
            'shutdown', 'transfer', 'qualification.json', 'SHA256SUMS'}:
        raise ValueError('disconnect package inventory disagrees')
    control = json.loads(trusted_file(root/'control.json', mode=0o400))
    codes = json.loads(trusted_file(root/'collector-exits.json', mode=0o400))
    if codes != {'shutdown': 0, 'transfer': 0}:
        raise ValueError('disconnect collector exits disagree')
    probes, witnesses = tuple(control['probes']), tuple(control['witnesses'])
    if len(probes) != 3 or any(p['returncode'] != 0 for p in probes):
        raise ValueError('disconnect fixture failed')
    receiver = base._subject(control['receiver'])
    target = base.GROUPS/config['qualification_id']/'target'
    for index, probe in enumerate(probes):
        subject = base._subject(probe['observation'])
        expected = target if index < 2 else target.parent/'sibling'
        if (subject.pid != probe['pid'] or subject.uid != config['uid']
                or subject.cgroup_id != probe['cgroup_id'] or subject.boot_id != receiver.boot_id
                or subject.source_host != receiver.source_host
                or probe['gid'] != config['gid'] or subject.uid != probe['uid']
                or base._credentials(subject.proc_status, 'Gid') != probe['gid']
                or Path('/sys/fs/cgroup'+base._cgroup_membership(subject.proc_cgroup)) != expected
                or not control['ready'] <= probe['released'] < probe['finished'] <= control['stop']):
            raise ValueError('disconnect retained process observation disagrees')
    summaries = []
    for role in ROLES:
        directory = root/role
        if {p.name for p in directory.iterdir()} != {
                'context.jsonl', 'collector-subject.json', 'events.raw', 'terminal.json', 'collector.stderr'}:
            raise ValueError('disconnect recorder inventory disagrees')
        context = decode_network_sensor_record(trusted_file(directory/'context.jsonl', mode=0o400))
        collector = base._subject(json.loads(trusted_file(directory/'collector-subject.json', mode=0o400)))
        validate_collector(collector, collector_pid=context.collector_pid,
            collector_sha256=config[role+'_sha256'], receiver_pid=receiver.pid,
            boot_id=receiver.boot_id, source_host=receiver.source_host)
        if (context.target_cgroup_path != str(target) or context.target_cgroup_id != probes[0]['cgroup_id']
                or probes[0]['cgroup_id'] != probes[1]['cgroup_id'] or probes[2]['cgroup_id'] == probes[0]['cgroup_id']
                or context.sensor_binary_sha256 != config[role+'_sha256']
                or context.node_name != receiver.source_host or context.boot_id != receiver.boot_id
                or context.started_boot_ns > control['ready']):
            raise ValueError('disconnect retained collector context disagrees')
        stream = build_network_socket_operation_stream(context,
            trusted_file(directory/'events.raw', mode=0o400), trusted_file(directory/'terminal.json', mode=0o400))
        if stream[-1].status is not NetworkSensorStatus.STOPPED:
            raise ValueError('disconnect native source is incomplete')
        events = tuple(e for e in stream if isinstance(e, NetworkSocketEvent))
        summaries.append(assess(events, probes, witnesses, role))
        normalized = normalize_network_operations(run_id=config['qualification_id'], artifact_id=role, records=stream)
        if any(decode_network_operation_record(encode_network_operation_record(r)) != r for r in normalized):
            raise ValueError('disconnect normalized semantic replay disagrees')
    return dict(schema_version='ambit.network-socket-disconnect-qualification/v0.1',
        qualification_id=config['qualification_id'], producers=summaries,
        cases=list(CASES), verification='pass', full_workflow_qualified=False,
        scientific_measurement=False, loss_and_interruption_qualified=False)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('run', 'verify'))
    parser.add_argument('--configuration', type=Path, required=True)
    parser.add_argument('--configuration-sha256', required=True)
    parser.add_argument('--manifest-sha256')
    args = parser.parse_args(argv)
    try:
        if sys.platform != 'linux' or os.geteuid() != 0:
            raise ValueError('Linux root calibration owner required')
        payload = trusted_file(args.configuration, mode=0o400)
        if hashlib.sha256(payload).hexdigest() != args.configuration_sha256:
            raise ValueError('disconnect configuration pin disagrees')
        config = base._configuration(payload); base._sources(config)
        root = base.OUTPUT/config['qualification_id']
        if args.action == 'run':
            root.mkdir(mode=0o700)
            base._write(root/'configuration.json', payload)
            try:
                run(config, root)
                for role in ROLES:
                    for name in ('events.raw', 'terminal.json'):
                        (root/role/name).chmod(0o400)
                report = replay(config, root)
                base._sources(config)
                base._write(root/'qualification.json', base._canonical(report))
                base._write(root/'SHA256SUMS', base._manifest(root, 0))
            except BaseException as error:
                base._write(root/'failure.json', base._canonical(dict(detail=str(error))))
                raise
        else:
            manifest = trusted_file(root/'SHA256SUMS', mode=0o400)
            if hashlib.sha256(manifest).hexdigest() != args.manifest_sha256 or base._manifest(root, 0) != manifest:
                raise ValueError('disconnect retained manifest disagrees')
            if trusted_file(root/'configuration.json', mode=0o400) != payload:
                raise ValueError('disconnect retained configuration disagrees')
            report = replay(config, root)
            if trusted_file(root/'qualification.json', mode=0o400) != base._canonical(report):
                raise ValueError('disconnect independent replay disagrees')
        print(base._canonical({**report, 'manifest_sha256': base._file(root/'SHA256SUMS')}).decode(), end='')
        return 0
    except (ValueError, OSError, RuntimeError, KeyError, TypeError) as error:
        print('ambit-network-disconnect-qualification: '+type(error).__name__+': '+str(error), file=sys.stderr)
        return 65


if __name__ == '__main__':
    raise SystemExit(main())
