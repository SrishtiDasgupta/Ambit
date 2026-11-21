"""Verify pathname evidence against a private two-client Linux fixture."""
import base64
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import select
import signal
import subprocess
import sys
import time


CLIENT = """
import errno, json, os, socket, sys

def identity(path):
    fd = os.open(path, os.O_PATH)
    try:
        stat = os.fstat(fd)
        with open(f'/proc/self/fdinfo/{fd}') as info:
            mount = next(int(line.split()[1]) for line in info if line.startswith('mnt_id:'))
        return dict(inode=stat.st_ino, mount_id=mount,
                    device=(os.major(stat.st_dev) << 20) | os.minor(stat.st_dev))
    finally:
        os.close(fd)

start, end, marker = sys.argv[1:]
os.chdir(start)
before = identity('.')
peer = identity('service.sock')
with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as missing:
    try:
        missing.connect('missing.sock')
    except FileNotFoundError as error:
        assert error.errno == errno.ENOENT
    else:
        raise ValueError('unexpected missing-socket connection')
with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
    client.connect('service.sock')
    cookie = int.from_bytes(client.getsockopt(socket.SOL_SOCKET, 57, 8), sys.byteorder)
    os.chdir(end)
    after = identity('.')
    different_peer = identity('service.sock')
    try:
        client.connect('service.sock')
    except OSError as error:
        assert error.errno == errno.EISCONN
    else:
        raise ValueError('unexpected second connection on the same socket')
    client.sendall(marker.encode('ascii'))
    client.shutdown(socket.SHUT_WR)
    try:
        client.send(b'closed', socket.MSG_NOSIGNAL)
    except BrokenPipeError as error:
        assert error.errno == errno.EPIPE
    else:
        raise ValueError('unexpected send after shutdown')
print(json.dumps(dict(pid=os.getpid(), cookie=cookie, mount_namespace_inode=os.stat('/proc/self/ns/mnt').st_ino,
    directory_before=before, directory_after=after, peer=peer, peer_in_new_directory=different_peer,
    marker=marker)))
"""


FIXTURE = """
from contextlib import ExitStack
import json, os, socket, subprocess, sys
from pathlib import Path

cgroup, root, client = sys.argv[1:]
with open(cgroup + '/cgroup.procs', 'w') as group:
    group.write(str(os.getpid()))
paths = [Path(root) / name for name in ('left', 'right')]
with ExitStack() as cleanup:
    listeners = []
    for index, path in enumerate(paths):
        path.mkdir(mode=0o700)
        os.chdir(path)
        listener = cleanup.enter_context(socket.socket(socket.AF_UNIX, socket.SOCK_STREAM))
        bound = 'peer.sock' if index == 0 else 'service.sock'
        listener.bind(bound)
        if bound != 'service.sock':
            Path('service.sock').symlink_to(bound)
        listener.listen()
        listener.settimeout(5)
        listeners.append(listener)
    results = []
    for index, listener in enumerate(listeners):
        marker = ('LEFT', 'RIGHT')[index]
        child = subprocess.run([sys.executable, '-I', '-S', '-B', '-c', client,
            str(paths[index]), str(paths[1 - index]), marker], check=True, capture_output=True, timeout=5)
        connection, _ = listener.accept()
        with connection, connection.makefile('rb') as reader:
            connection.settimeout(5)
            received = reader.read(32).decode('ascii')
        results.append(dict(json.loads(child.stdout), received=received))
print(json.dumps(results))
"""


ROLES = {'network-connect': 'socket-connect-shutdown', 'network-transfer': 'socket-lifecycle-transfer'}
# Native records contain Linux errno values even when replayed on another OS.
LINUX_ENOENT = 2
LINUX_EPIPE = 32
LINUX_EISCONN = 106


def digest(payload):
    return hashlib.sha256(payload).hexdigest()


def replay(sources, witness, run_id):
    from src.ambit.network_connect_qualification_capture import build_network_socket_operation_stream
    from src.ambit.network_operation_normalizer import normalize_network_event
    from src.ambit.network_socket_record_decoder import decode_network_socket_record, socket_record_bytes
    from src.ambit.schemas.network_sensor_records import NetworkOperation, NetworkSocketEvent
    from src.ambit.storage.jsonl_network_operations import (
        decode_network_operation_record, encode_network_operation_record,
    )
    from src.ambit.storage.jsonl_network_sensor_records import decode_network_sensor_record

    pairs, gaps, terminals, failures, repeated = [], [], {}, [], []
    clients = {client['pid']: client for client in witness}
    table = {pid: {} for pid in clients}
    if set(sources) != set(ROLES):
        raise ValueError('native role inventory disagrees')
    for channel, encoded in sources.items():
        payload = {name: base64.b64decode(item['base64'], validate=True) for name, item in encoded.items()}
        if any(digest(raw) != encoded[name]['sha256'] for name, raw in payload.items()):
            raise ValueError('retained source digest disagrees')
        context = decode_network_sensor_record(payload['context.jsonl'])
        terminal = json.loads(payload['terminal.json'])
        terminals[channel] = terminal
        stream = build_network_socket_operation_stream(context, payload['events.raw'], payload['terminal.json'])
        width = socket_record_bytes(context)
        expected = NetworkOperation.CONNECT if channel == 'network-connect' else NetworkOperation.SEND
        for event in stream:
            if not isinstance(event, NetworkSocketEvent) or event.operation is not expected:
                continue
            pid = event.common.tgid
            if pid not in table:
                continue
            remote = event.remote_endpoint
            if remote and remote.address == b'missing.sock':
                if channel == 'network-connect':
                    failures.append(dict(pid=pid, errno=event.errno, sequence=event.common.sequence,
                                         has_context=remote.unix_path_context is not None))
                continue
            if event.socket_cookie != clients[pid]['cookie']:
                continue
            path = remote.unix_path_context if remote else None
            if channel == 'network-connect' and event.errno == LINUX_EISCONN:
                repeated.append(dict(pid=pid, errno=event.errno, sequence=event.common.sequence,
                    has_context=path is not None))
                continue
            if path is None:
                gaps.append(dict(pid=pid, channel=channel, sequence=event.common.sequence))
                continue
            operation = normalize_network_event(run_id=run_id, context=context, event=event,
                artifact_id='sha256:' + encoded['events.raw']['sha256'])
            if decode_network_operation_record(encode_network_operation_record(operation)) != operation:
                raise ValueError('normalized operation does not round trip')
            kind = 'failed-send' if channel == 'network-transfer' and event.errno == LINUX_EPIPE else channel
            if kind in table[pid]:
                raise ValueError('multiple observations of the targeted operation')
            start = (event.common.sequence - 1) * width
            raw = decode_network_socket_record(payload['events.raw'][start:start + width])
            table[pid][kind] = dict(sequence=event.common.sequence,
                source_sha256=encoded['events.raw']['sha256'], filename=os.fsdecode(remote.address),
                endpoint=operation.remote_endpoint.observed_identity, socket=operation.socket_identity,
                native_errno=event.errno, entry_boot_ns=raw.entry_boot_ns, exit_boot_ns=raw.exit_boot_ns,
                mount_namespace_inode=path.mount_namespace_inode,
                directory=dict(inode=path.directory_inode, mount_id=path.directory_mount_id, device=path.directory_device),
                peer=dict(inode=path.socket_inode, mount_id=path.socket_mount_id, device=path.socket_device),
                lookup_boot_ns=path.lookup_boot_ns, bytes_transferred=operation.bytes_transferred)
    for client in witness:
        pair = table[client['pid']]
        connect, send = (pair.get(role) for role in ROLES)
        failed = pair.get('failed-send')
        supported = (connect is not None and send is not None and failed is not None
            and connect['filename'] == 'service.sock'
            and connect['directory'] == send['directory'] == client['directory_before'] != client['directory_after']
            and connect['peer'] == send['peer'] == client['peer'] != client['peer_in_new_directory']
            and connect['mount_namespace_inode'] == send['mount_namespace_inode'] == client['mount_namespace_inode']
            and connect['endpoint'] == send['endpoint'] and connect['socket'] == send['socket']
            and connect['entry_boot_ns'] <= send['lookup_boot_ns'] <= connect['exit_boot_ns'] <= send['entry_boot_ns']
            and connect['native_errno'] == send['native_errno'] == 0
            and failed['native_errno'] == LINUX_EPIPE and failed['bytes_transferred'] is None
            and failed['endpoint'] == send['endpoint'] and failed['socket'] == send['socket']
            and failed['lookup_boot_ns'] == send['lookup_boot_ns'] and send['exit_boot_ns'] <= failed['entry_boot_ns']
            and connect['bytes_transferred'] is None
            and send['bytes_transferred'] == len(client['marker']) and client['received'] == client['marker'])
        pairs.append(dict(pid=client['pid'], cookie=client['cookie'], supported=supported, records=pair))
    return dict(pairs=pairs, gaps=gaps, missing_socket_connects=failures, repeated_connects=repeated, terminals=terminals,
        verification=len(pairs) == 2 and all(pair['supported'] for pair in pairs)
            and len({pair['records']['network-connect']['endpoint'] for pair in pairs}) == 2
            and len(failures) == 2 and {failure['pid'] for failure in failures} == set(table)
            and all(failure['errno'] == LINUX_ENOENT and not failure['has_context'] for failure in failures)
            and len(repeated) == 2 and {failure['pid'] for failure in repeated} == set(table)
            and all(not failure['has_context'] for failure in repeated)
            and not gaps and all(terminal['disposition'] == 'clean' for terminal in terminals.values()))


def capture(root, profile, cgroup, run_id):
    from src.ambit.filesystem_channel_runtime_linux import (
        FilesystemChannelLinuxSystem, FilesystemChannelLinuxSystemConfiguration,
    )
    from src.ambit.network_dynamic_runtime_linux import collector_context
    from src.ambit.slurm_observer_capture import collector_commands, network_configuration
    from src.ambit.storage.jsonl_network_sensor_records import encode_network_sensor_record

    profile = {**profile, 'capture_cgroup': str(cgroup)}
    system = FilesystemChannelLinuxSystem(FilesystemChannelLinuxSystemConfiguration(Path(profile['cgroup_probe'])))
    platform = system.platform_identity()
    binding = dict(session_id=run_id, source_host=os.uname().nodename, boot_id=platform.boot_id,
        producer_instance_id='relative-unix-control', target_cgroup_id=system.cgroup_id(cgroup))
    config = network_configuration(profile, binding)
    children = []
    with ExitStack() as cleanup:
        try:
            for channel, role in ROLES.items():
                source = root / channel
                source.mkdir(mode=0o700)
                ready, writer = os.pipe()
                cleanup.callback(os.close, ready)
                errors = cleanup.enter_context((source / 'collector.stderr').open('xb'))
                try:
                    argv = collector_commands(profile, binding, root, writer)[channel]
                    started = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
                    child = subprocess.Popen(argv, pass_fds=(writer,), stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL, stderr=errors)
                    children.append(child)
                finally:
                    os.close(writer)
                if not select.select([ready], [], [], 15)[0] or os.read(ready, 1) != b'1':
                    raise ValueError(f'{channel} failed before readiness\n' + (source / 'collector.stderr').read_text()[-6000:])
                context = collector_context(role, config, pid=child.pid, uid=os.geteuid(), node_name=binding['source_host'],
                    boot_id=platform.boot_id, kernel_release=os.uname().release,
                    btf_sha256=digest(Path('/sys/kernel/btf/vmlinux').read_bytes()), started=started)
                (source / 'context.jsonl').write_bytes(encode_network_sensor_record(context))
            with (root / 'fixture.json').open('xb') as witness:
                subprocess.run([sys.executable, '-I', '-S', '-B', '-c', FIXTURE, str(cgroup), str(root), CLIENT],
                    check=True, stdout=witness, timeout=20)
        finally:
            for child in children:
                if child.poll() is None:
                    child.send_signal(signal.SIGTERM)
            for child in children:
                try:
                    child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=5)
    return {channel: {path.name: dict(sha256=digest(raw), base64=base64.b64encode(raw).decode('ascii'))
        for path in sorted((root / channel).iterdir()) for raw in [path.read_bytes()]} for channel in ROLES}, [
        child.returncode for child in children]


if __name__ == '__main__':
    if sys.argv[1] == '--replay':
        result = json.loads(Path(sys.argv[2]).read_text())
        if 'stdout' in result:
            result = json.loads(result['stdout'])
        checked = replay(result['sources'], result['witness'], result['run_id'])
        if checked != result['replay'] or checked['verification'] is not True:
            raise ValueError('local replay disagrees with the native result')
        print(json.dumps(checked, sort_keys=True))
    else:
        run_id, release_id, pin = sys.argv[1:]
        release = Path('/opt/ambit/slurm-observer') / release_id
        runtime = release / 'runtime.pyz'
        if (os.uname().nodename != 'white-lion-login' or os.geteuid() != 0 or digest(runtime.read_bytes()) != pin):
            raise ValueError('socket diagnostic host or retained runtime disagrees')
        sys.path.insert(0, str(runtime))
        from src.ambit.slurm_observer_release import verify_release

        profile = verify_release(release)['capture_profile']
        if profile.get('unix_socket_path_context') is not True:
            raise ValueError('live control requires a pinned pathname context profile')
        root = Path('/var/lib/ambit/qualification-evidence') / run_id
        root.mkdir(mode=0o700)
        cgroup = Path('/sys/fs/cgroup') / run_id
        cgroup.mkdir()
        try:
            sources, codes = capture(root, profile, cgroup, run_id)
        finally:
            cgroup.rmdir()
        witness = json.loads((root / 'fixture.json').read_bytes())
        result = replay(sources, witness, run_id)
        result_bundle = dict(run_id=run_id, release_id=release_id, sources=sources, witness=witness,
            collector_returncodes=codes, replay=result, evidence_directory=str(root), verification=(codes == [0, 0]
                and result['verification']))
        for source in root.glob('*/*'):
            source.chmod(0o400)
        (root / 'fixture.json').chmod(0o400)
        with (root / 'result.json').open('x') as summary:
            json.dump(result_bundle, summary, sort_keys=True)
        (root / 'result.json').chmod(0o400)
        print(json.dumps(result_bundle, sort_keys=True))
