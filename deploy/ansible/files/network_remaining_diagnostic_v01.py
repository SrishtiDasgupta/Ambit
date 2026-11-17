"""Controlled Linux diagnosis using existing pinned recorders, never real jobs.

Read the owned collector's maps through read-only libbpf calls. Do not change map
contents, admission, loss accounting or workload behavior to obtain a clean trace.
"""
from __future__ import annotations

import argparse
import ctypes
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import select
import signal
import socket
import stat
import sys
import time


CASES = ('blocked-pipe-read', 'blocked-socket-read', 'unconnected-send')


def canonical(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)+'\n').encode()


def trusted_read(path: Path, mode: int, maximum: int, *, allow_empty: bool = False) -> bytes:
    if not path.is_absolute() or '..' in path.parts:
        raise ValueError('invalid trusted input path')
    descriptor = os.open('/', os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for part in path.parts[1:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=descriptor)
            os.close(descriptor); descriptor = child
            info = os.fstat(descriptor)
            if info.st_uid != 0 or info.st_mode & 0o022:
                raise ValueError('unsafe input directory')
        leaf = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=descriptor)
        with os.fdopen(leaf, 'rb') as stream:
            before = os.fstat(stream.fileno())
            if (not stat.S_ISREG(before.st_mode) or before.st_uid != 0 or before.st_nlink != 1
                    or stat.S_IMODE(before.st_mode) != mode or not (0 if allow_empty else 1) <= before.st_size <= maximum):
                raise ValueError('unsafe input file')
            payload = stream.read(maximum+1)
            after = os.fstat(stream.fileno())
            stable = lambda value: (value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns, value.st_ctime_ns)
            if stable(before) != stable(after) or len(payload) != before.st_size:
                raise ValueError('input changed during read')
            return payload
    finally:
        os.close(descriptor)


def child_call(case: str, pipe_read: int, sock: socket.socket, witness: int) -> None:
    """Actual calls, with kernel errno/result returned through a private pipe."""
    if case not in CASES:
        raise ValueError('unknown fixture case')
    fd = pipe_read if case == 'blocked-pipe-read' else sock.fileno()
    code, result = 0, None
    cookie = int.from_bytes(sock.getsockopt(socket.SOL_SOCKET,57,8),sys.byteorder) if sys.platform=='linux' else None
    clock_id = getattr(time, 'CLOCK_BOOTTIME', time.CLOCK_MONOTONIC)
    clock_kind = 'boottime' if hasattr(time, 'CLOCK_BOOTTIME') else 'monotonic-portable-test-only'
    started = time.clock_gettime_ns(clock_id)
    try:
        result = os.write(fd, b'diagnostic') if case == 'unconnected-send' else os.read(fd, 1)
    except OSError as error:
        code = error.errno
    if isinstance(result, bytes):
        result = result.hex()
    payload = canonical(dict(pid=os.getpid(), fd=fd, errno=code, result=result,
        started=started, finished=time.clock_gettime_ns(clock_id), clock_kind=clock_kind, socket_cookie=cookie))
    if os.write(witness, payload) != len(payload):
        raise OSError('short fixture witness write')


class MapInfo(ctypes.Structure):
    _fields_ = [(name, ctypes.c_uint32) for name in
                ('type', 'id', 'key_size', 'value_size', 'max_entries', 'map_flags')] + [
                    ('name', ctypes.c_char*16)]


class MapReader:
    """Read-only map API; kernel names are truncated labels, never map identity."""
    def __init__(self) -> None:
        try:
            self.lib = ctypes.CDLL('libbpf.so.0', use_errno=True)
        except OSError:
            self.lib = ctypes.CDLL('libbpf.so.1', use_errno=True)
        self.lib.bpf_map_get_fd_by_id.argtypes = (ctypes.c_uint32,)
        self.lib.bpf_map_get_fd_by_id.restype = ctypes.c_int
        self.lib.bpf_obj_get_info_by_fd.argtypes = (ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32))
        self.lib.bpf_obj_get_info_by_fd.restype = ctypes.c_int
        self.lib.bpf_map_lookup_elem.argtypes = (ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)
        self.lib.bpf_map_lookup_elem.restype = ctypes.c_int

    def snapshot(self, collector: object, actor: int, observe: object) -> dict:
        if observe(pid=collector.pid).identity_key != collector.identity_key:
            raise ValueError('collector lifetime changed before map read')
        maps = []
        directory = Path('/proc')/str(collector.pid)/'fdinfo'
        members = list(directory.iterdir())
        if len(members) > 256:
            raise ValueError('unexpected collector descriptor inventory')
        for path in members:
            try:
                payload = path.read_text()
            except FileNotFoundError:
                continue
            match = re.search(r'^map_id:\s*(\d+)\s*$', payload, re.M)
            if match is None:
                continue
            map_id = int(match[1])
            fd = self.lib.bpf_map_get_fd_by_id(map_id)
            if fd < 0:
                raise OSError(ctypes.get_errno(), 'read owned collector map')
            try:
                info = MapInfo(); size = ctypes.c_uint32(ctypes.sizeof(info))
                if self.lib.bpf_obj_get_info_by_fd(fd, ctypes.byref(info), ctypes.byref(size)) != 0:
                    raise OSError(ctypes.get_errno(), 'read map metadata')
                if info.id != map_id:
                    raise ValueError('collector fdinfo/map identity disagrees')
                # Only fixed-size hash keys for this actual native thread. No
                # enumeration of other processes or unbounded map allocation.
                if info.type != 1 or info.key_size != 4 or not 0 < info.value_size <= 512:
                    continue
                key = ctypes.c_uint32(actor)
                value = ctypes.create_string_buffer(info.value_size)
                status = self.lib.bpf_map_lookup_elem(fd, ctypes.byref(key), value)
                code = ctypes.get_errno() if status != 0 else 0
                if code not in (0, errno.ENOENT):
                    raise OSError(code, 'read owned diagnostic key')
                maps.append(dict(map_id=map_id, kernel_name=bytes(info.name).decode('ascii'),
                    key_size=info.key_size, value_size=info.value_size, actor_tid=actor,
                    found=status == 0, value_hex=value.raw.hex() if status == 0 else None))
            finally:
                os.close(fd)
        if observe(pid=collector.pid).identity_key != collector.identity_key:
            raise ValueError('collector lifetime changed during map read')
        return dict(boottime_ns=time.clock_gettime_ns(time.CLOCK_BOOTTIME), maps=maps)


def witness_from(fd: int, timeout: float) -> dict:
    if not select.select((fd,), (), (), timeout)[0]:
        raise TimeoutError('fixture witness did not arrive')
    payload = os.read(fd, 4097)
    if len(payload) > 4096:
        raise ValueError('fixture witness exceeds bound')
    return json.loads(payload)


def wait_child(pid: int, timeout: float) -> int:
    deadline = time.monotonic()+timeout
    while time.monotonic() < deadline:
        found, status = os.waitpid(pid, os.WNOHANG)
        if found:
            return os.waitstatus_to_exitcode(status)
        time.sleep(0.01)
    raise TimeoutError('owned fixture did not exit')


def assess_corrected_case(report: dict, context: object, raw: bytes, actor: object) -> dict:
    """Require clean non-socket/failure controls and a genuinely incomplete call."""
    from src.ambit.network_connect_qualification_capture import build_network_socket_operation_stream
    from src.ambit.network_operation_normalizer import normalize_network_operations
    from src.ambit.schemas.network_sensor_records import NetworkSocketEvent,NetworkOperation,NetworkTransport
    from src.ambit.storage.jsonl_network_operations import encode_network_operation_record,decode_network_operation_record
    case=report['case'];terminal=report['terminal']
    if case=='blocked-socket-read':
        expected={key:0 for key in ('abi_records_rejected','events_written','kernel_operations_observed',
            'pending_misses','pending_update_failures','ring_events_submitted','ring_reservation_failures',
            'syscall_exits_observed','userspace_events_received','userspace_write_failures')}
        expected.update(schema_version='ambit.network-connect-qualification-terminal/v0.1',
            disposition='detected-incomplete',runtime_status=80,syscall_entries_observed=1)
        if report['recorder_returncode']!=1 or terminal!=expected or raw:
            raise ValueError('actual open socket boundary was hidden or has additional loss')
        return dict(verification='pass',scope='actual-open-socket-remains-incomplete',normalized_records=[])
    if case not in ('blocked-pipe-read','unconnected-send') or report['recorder_returncode']!=0:
        raise ValueError('corrected completed source did not close cleanly')
    stream=build_network_socket_operation_stream(context,raw,canonical(terminal))
    events=tuple(r for r in stream if isinstance(r,NetworkSocketEvent))
    normalized=normalize_network_operations(run_id='controlled-network-recorder-correction',artifact_id=case,records=stream)
    if case=='blocked-pipe-read':
        if events or normalized or terminal['syscall_entries_observed']!=0:
            raise ValueError('non-socket read was promoted to network activity')
    else:
        if len(events)!=1 or len(normalized)!=1:
            raise ValueError('failed unconnected send occurrence count disagrees')
        event=events[0];witness=report['witness']
        if (event.operation is not NetworkOperation.SEND or event.errno!=witness['errno']
                or event.errno==0 or event.outcome.value!='failed' or event.remote_endpoint is not None
                or event.transport is not NetworkTransport.UDP or event.bytes_transferred is not None
                or event.socket_cookie!=witness['socket_cookie'] or event.socket_fd!=witness['fd']
                or event.common.pid!=actor.pid or event.common.tgid!=actor.pid
                or event.common.uid!=actor.uid or event.common.gid!=report['actor_gid']
                or event.common.cgroup_id!=actor.cgroup_id
                or event.common.network_namespace_inode!=report['actor_network_namespace_inode']
                or not witness['started']<=event.common.boot_ns<=witness['finished']):
            raise ValueError('failed peerless send native identity/outcome disagrees')
    result=[json.loads(encode_network_operation_record(r)) for r in normalized]
    if any(decode_network_operation_record(encode_network_operation_record(r))!=r for r in normalized):
        raise ValueError('corrected operation normalization replay disagrees')
    return dict(verification='pass',scope=case,normalized_records=result)


def replay_correction(root: Path, config: dict, base: object) -> tuple[dict,list[dict]]:
    from src.ambit.storage.jsonl_network_sensor_records import decode_network_sensor_record
    manifest=trusted_read(root/'SHA256SUMS',0o400,1048576)
    if base._manifest(root,0)!=manifest:
        raise ValueError('correction retained inventory/digests disagree')
    summary=json.loads(trusted_read(root/'diagnostic.json',0o400,65536))
    if (summary['schema_version']!='ambit.network-recorder-correction-qualification/v0.1'
            or summary['diagnostic_id']!=root.name or summary['verification']!='scoped-correction-pass'):
        raise ValueError('correction summary scope disagrees')
    reports=[]
    for case in CASES:
        directory=root/case
        report=json.loads(trusted_read(directory/'diagnostic.json',0o400,262144))
        context=decode_network_sensor_record(trusted_read(directory/'context.jsonl',0o400,65536))
        actor=base._subject(report['actor']);collector=base._subject(report['collector'])
        expected_group=Path('/sys/fs/cgroup/ambit-network-recorder-diagnostic')/root.name/case
        if (report['case']!=case or report['fixture_returncode']!=0
                or actor.uid!=config['uid'] or base._credentials(actor.proc_status,'Gid')!=config['gid']
                or report['actor_gid']!=config['gid']
                or actor.executable_sha256!=config['python_sha256']
                or actor.boot_id!=context.boot_id or actor.source_host!=context.node_name
                or collector.pid!=context.collector_pid or collector.uid!=0
                or collector.boot_id!=context.boot_id or collector.source_host!=context.node_name
                or collector.executable_sha256!=config['transfer_sha256']
                or context.sensor_binary_sha256!=config['transfer_sha256']
                or context.target_cgroup_id!=actor.cgroup_id
                or context.target_cgroup_path!=str(expected_group)
                or Path('/sys/fs/cgroup'+base._cgroup_membership(actor.proc_cgroup))!=expected_group
                or report['witness']['pid']!=actor.pid or report['witness']['fd']!=report['expected_fd']
                or report['witness']['clock_kind']!='boottime'):
            raise ValueError('correction retained actor or producer binding disagrees')
        if (canonical(report['terminal'])!=trusted_read(directory/'terminal.json',0o400,65536)
                or canonical(actor.document())!=trusted_read(directory/'actor.json',0o400,65536)
                or canonical(collector.document())!=trusted_read(directory/'collector-subject.json',0o400,65536)):
            raise ValueError('correction source metadata disagrees with its retained member')
        if case!='unconnected-send' and (report['witness']['errno']!=0 or report['witness']['result']!='58'
                or not report['witness']['started']<=report['stop_requested']<=report['stop_finished']<=report['witness']['finished']):
            raise ValueError('correction fixture continuation disagrees')
        assessment=assess_corrected_case(report,context,
            trusted_read(directory/'events.raw',0o400,67108864,allow_empty=True),actor)
        if canonical(assessment)!=trusted_read(directory/'correction-assessment.json',0o400,65536):
            raise ValueError('correction independent semantic replay disagrees')
        report['assessment']=assessment;reports.append(report)
    return summary,reports


def exercise(case: str, config: dict, root: Path, groups: Path, base: object,
             system: object, reader: MapReader, *, expect_corrected: bool = False) -> dict:
    group = groups/case; group.mkdir(mode=0o755)
    directory = root/case; directory.mkdir(mode=0o700)
    cfg = dict(cluster_name='white-lion', target_cgroup=str(group), target_cgroup_id=system.scope_id(group),
        producers={'socket-lifecycle-transfer': dict(collector=config['transfer'],
            collector_sha256=config['transfer_sha256'], bpf_object=config['transfer_bpf'],
            bpf_object_sha256=config['transfer_bpf_sha256'])})
    base._write(directory/'case-configuration.json', canonical(cfg))
    started = base._clock()
    handle = system.start('socket-lifecycle-transfer', cfg, directory)
    child = None
    child_pidfd = None
    reaped = False
    stopped = False
    descriptors = []
    try:
        system.ready(handle, 30)
        context = system.context(handle, cfg, started)
        collector = base.observe_controller_process(pid=handle.process.pid)
        base._write(directory/'context.jsonl', base.encode_network_sensor_record(context))
        base._write(directory/'collector-subject.json', canonical(collector.document()))
        release_read, release_write = os.pipe(); descriptors += [release_read, release_write]
        ready_read, ready_write = os.pipe(); descriptors += [ready_read, ready_write]
        witness_read, witness_write = os.pipe(); descriptors += [witness_read, witness_write]
        pipe_read, pipe_write = os.pipe(); descriptors += [pipe_read, pipe_write]
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock, \
             socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
            sock.bind(('127.0.0.1', 0))
            sock.setblocking(True)
            socket_address = sock.getsockname()
            parent = os.getpid()
            child = os.fork()
            if child == 0:
                try:
                    os.close(release_write); os.close(ready_read); os.close(witness_read)
                    os.setgroups([]); os.setgid(config['gid']); os.setuid(config['uid'])
                    if ctypes.CDLL(None).prctl(1, signal.SIGKILL, 0, 0, 0) != 0 or os.getppid() != parent:
                        os._exit(126)
                    os.write(ready_write, b'1')
                    if os.read(release_read, 1) != b'1':
                        os._exit(126)
                    child_call(case, pipe_read, sock, witness_write)
                    os._exit(0)
                except BaseException:
                    os._exit(126)
            child_pidfd = os.pidfd_open(child)
            descriptors.append(child_pidfd)
            (group/'cgroup.procs').write_text(str(child)+'\n')
            if not select.select((ready_read,), (), (), 5)[0] or os.read(ready_read, 1) != b'1':
                raise ValueError('fixture setup did not finish')
            actor = base.observe_controller_process(pid=child)
            actor_network_namespace_inode = Path('/proc',str(child),'ns/net').stat().st_ino
            if (actor.uid != config['uid'] or actor.cgroup_id != cfg['target_cgroup_id']
                    or base._credentials(actor.proc_status, 'Gid') != config['gid']):
                raise ValueError('fixture native identity disagrees')
            base._write(directory/'actor.json', canonical(actor.document()))
            expected_fd = pipe_read if case == 'blocked-pipe-read' else sock.fileno()
            os.write(release_write, b'1')
            before = None
            syscall = None
            witness = None
            if case == 'unconnected-send':
                witness = witness_from(witness_read, 5)
                code = wait_child(child, 5); reaped = True
                before = reader.snapshot(collector, child, base.observe_controller_process)
            else:
                deadline = time.monotonic()+5
                while time.monotonic() < deadline:
                    syscall = Path('/proc', str(child), 'syscall').read_text().strip()
                    fields = syscall.split()
                    if (len(fields) >= 2 and fields[0] == '0' and int(fields[1], 0) == expected_fd):
                        before = reader.snapshot(collector, child, base.observe_controller_process)
                        if any(m['found'] for m in before['maps']):
                            break
                    time.sleep(0.01)
                else:
                    raise ValueError('expected native read/map state was not observed')
                if base.observe_controller_process(pid=child).identity_key != actor.identity_key:
                    raise ValueError('fixture lifetime changed before stop')
            stop_requested = base._clock()
            system.request_stop(handle)
            recorder_code = system.wait_stopped(handle, 30); stopped = True
            stop_finished = base._clock()
            # Release only our controlled fixture after recorder termination.
            # Its call was neither cancelled nor authorized by the observer.
            if case == 'blocked-pipe-read':
                os.write(pipe_write, b'X')
            elif case == 'blocked-socket-read':
                sender.sendto(b'X', socket_address)
            if not reaped:
                witness = witness_from(witness_read, 5)
                code = wait_child(child, 5); reaped = True
            report = dict(case=case, actor=actor.document(), collector=collector.document(),
                actor_gid=config['gid'],actor_network_namespace_inode=actor_network_namespace_inode,
                context=base.encode_network_sensor_record(context).decode('utf-8'),
                cfg=cfg, expected_fd=expected_fd, native_syscall_before_stop=syscall,
                map_snapshot_before_stop=before, fixture_returncode=code, witness=witness,
                recorder_returncode=recorder_code, stop_requested=stop_requested, stop_finished=stop_finished,
                terminal=json.loads((directory/'terminal.json').read_bytes()),
                stderr=(directory/'collector.stderr').read_text())
            if (code != 0 or witness['pid'] != actor.pid or witness['fd'] != expected_fd
                    or (case != 'unconnected-send' and
                        (witness['result'] != '58' or witness['errno'] != 0 or witness['finished'] < stop_finished))
                    or (case == 'unconnected-send' and witness['errno'] == 0)):
                raise ValueError('fixture actual syscall result or continuation disagrees')
            base._write(directory/'diagnostic.json', canonical(report))
            if expect_corrected:
                report['assessment']=assess_corrected_case(report,context,(directory/'events.raw').read_bytes(),actor)
                base._write(directory/'correction-assessment.json',canonical(report['assessment']))
            return report
    finally:
        try:
            if not stopped:
                system.request_stop(handle)
                system.wait_stopped(handle, 30)
        finally:
            if child is not None and not reaped:
                # Bind cleanup to the actual owned lifetime, even if an error
                # occurred just after waitpid returned. Never signal a PID alone.
                if child_pidfd is not None:
                    try:
                        signal.pidfd_send_signal(child_pidfd, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                else:
                    # The child is still held on our unreleased control pipe.
                    os.close(release_write)
                    descriptors.remove(release_write)
                os.waitpid(child, 0)
            for fd in descriptors:
                os.close(fd)
            if system.scope_empty(group):
                group.rmdir()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--configuration', type=Path, required=True)
    parser.add_argument('--configuration-sha256', required=True)
    parser.add_argument('--diagnostic-id', required=True)
    parser.add_argument('--expect-corrected', action='store_true')
    parser.add_argument('--verify-manifest-sha256')
    args = parser.parse_args(argv)
    root = None
    groups = None
    root_created = groups_created = False
    try:
        if sys.platform != 'linux' or os.geteuid() != 0 or os.uname().machine != 'x86_64':
            raise ValueError('Linux x86_64 root diagnostic owner required')
        if re.fullmatch('net-recorder-diag-[a-z0-9-]{1,36}', args.diagnostic_id) is None:
            raise ValueError('unsafe diagnostic ID')
        payload = trusted_read(args.configuration, 0o400, 65536)
        if hashlib.sha256(payload).hexdigest() != args.configuration_sha256:
            raise ValueError('configuration digest disagrees')
        config = json.loads(payload)
        archive = Path(config['runtime'])
        if hashlib.sha256(trusted_read(archive, 0o555, 67108864)).hexdigest() != config['runtime_sha256']:
            raise ValueError('runtime digest disagrees before import')
        sys.path.insert(0, str(archive))
        from src.ambit import network_socket_subtree_qualification as base
        from src.ambit.network_dynamic_runtime_linux import DynamicNetworkLinuxSystem
        config = base._configuration(payload); base._sources(config)
        root = base.OUTPUT/args.diagnostic_id
        if args.verify_manifest_sha256 is not None:
            if not args.expect_corrected or base._file(root/'SHA256SUMS')!=args.verify_manifest_sha256:
                raise ValueError('correction manifest pin disagrees')
            if trusted_read(root/'configuration.json',0o400,65536)!=payload:
                raise ValueError('correction retained configuration disagrees')
            summary,reports=replay_correction(root,config,base)
            print(canonical({**summary,'manifest_sha256':args.verify_manifest_sha256,
                'independent_semantic_replay':'pass','details':reports}).decode(),end='')
            return 0
        root.mkdir(mode=0o700)
        root_created = True
        base._write(root/'configuration.json', payload)
        base._write(root/'diagnostic-source.sha256', (hashlib.sha256(Path(__file__).read_bytes()).hexdigest()+'\n').encode())
        parent = Path('/sys/fs/cgroup/ambit-network-recorder-diagnostic')
        parent.mkdir(mode=0o755, exist_ok=True)
        info = parent.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise ValueError('unsafe diagnostic cgroup parent')
        groups = parent/args.diagnostic_id; groups.mkdir(mode=0o755)
        groups_created = True
        system = DynamicNetworkLinuxSystem(cluster_name='white-lion')
        reader = MapReader()
        reports = [exercise(case, config, root, groups, base, system, reader,
                            expect_corrected=args.expect_corrected) for case in CASES]
        summary = dict(schema_version=('ambit.network-recorder-correction-qualification/v0.1'
                if args.expect_corrected else 'ambit.network-recorder-diagnostic/v0.1'),
            diagnostic_id=args.diagnostic_id, source_host=os.uname().nodename,
            verification='scoped-correction-pass' if args.expect_corrected else 'diagnostic-only',
            scientific_measurement=False, full_workflow_qualified=False,
            cases=[dict(case=r['case'], fixture_returncode=r['fixture_returncode'],
                        recorder_returncode=r['recorder_returncode'], terminal=r['terminal']) for r in reports])
        base._sources(config)
        base._write(root/'diagnostic.json', canonical(summary))
        for path in root.rglob('*'):
            if path.is_file(): path.chmod(0o400)
        base._write(root/'SHA256SUMS', base._manifest(root, 0))
        if args.expect_corrected:
            summary,reports=replay_correction(root,config,base)
        print(canonical({**summary, 'manifest_sha256':base._file(root/'SHA256SUMS'),
                         **({'independent_semantic_replay':'pass'} if args.expect_corrected else {}),
                         'details':reports}).decode(), end='')
        return 0
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, ImportError) as error:
        if root_created:
            with (root/'failure.json').open('xb') as stream:
                stream.write(canonical(dict(detail=type(error).__name__+': '+str(error))))
            (root/'failure.json').chmod(0o400)
        print('network-recorder-diagnostic: '+type(error).__name__+': '+str(error), file=sys.stderr)
        return 65
    finally:
        if groups_created:
            try:
                groups.rmdir()
            except OSError:
                pass  # Preserve a nonempty failed fixture boundary for diagnosis.


if __name__ == '__main__':
    raise SystemExit(main())
