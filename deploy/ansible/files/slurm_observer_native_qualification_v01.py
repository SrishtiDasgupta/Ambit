"""White Lion native hook controls, with exact temporary configuration rollback.

This is an administrative qualification driver, never a workload launcher API.
It owns one exclusive bounded allocation and receiver children. Optional passive
capture pre-arms existing kernel collectors in an observer-only unit. This does
not change ordinary worker environments or establish full graph coverage.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import signal
import shlex
import stat
import subprocess
import sys
import tempfile
import time


LEGACY_ROOT = '/opt/ambit/distributed-launch/fbb7ff6aa9f251b168419d9523a48dd9e56d19b513453347cc9800cc923f0270'
LEGACY_STACK = (f'required {LEGACY_ROOT}/ambit-distributed-launch-spank-v03.so '
                f'helper={LEGACY_ROOT}/ambit-slurm-launch-hook-v03.pyz '
                'event-socket=/run/ambit-native-launch/service.sock\n').encode()
LEGACY_SHA256 = '2394e611361525af2b206d78ddb73f70b9f5e1562fe768713d9519e41f38ff57'
WORK = ('printf "AMBIT_OBSERVER_WORK|%s|%s|%s|%s\\n" '
        '"$SLURM_JOB_ID" "$SLURM_STEP_ID" "$SLURM_PROCID" "$SLURMD_NODENAME"; '
        '/usr/bin/true')

# Administrative test workload only. No sensor configuration, external service,
# DNS lookup or workload-launch mediation. Ephemeral ports remain held until the
# corresponding checks finish; a bound non-listening TCP socket proves refusal.
NETWORK_BACKGROUND_ROUNDS = 600
NETWORK_BACKGROUND_INTERVAL_SECONDS = 0.005
NETWORK_CHANNEL_ROLES = {'network-dns':'dns', 'network-connect':'socket-connect-shutdown',
                         'network-transfer':'socket-lifecycle-transfer'}
NETWORK_WORKER = (f'BACKGROUND_ROUNDS = {NETWORK_BACKGROUND_ROUNDS}\n'
                  f'BACKGROUND_INTERVAL_SECONDS = {NETWORK_BACKGROUND_INTERVAL_SECONDS!r}\n' + r'''
import errno,json,os,socket,subprocess,sys,time
def connect_control_socket(item,address):
    # Positive Python timeouts make connect nonblocking at the syscall boundary.
    # This calibration deliberately checks synchronous kernel return values.
    # The enclosing native Slurm step and local test subprocess bound runtime.
    item.settimeout(None)
    try: item.connect(address)
    finally: item.settimeout(2)
fault_work=len(sys.argv)>1 and sys.argv[1]=='fault-work'
background=len(sys.argv)>1 and sys.argv[1] in ('unrelated','fault-work')
if fault_work:
    print('AMBIT_NET_STARTED|'+os.environ['SLURM_JOB_ID']+'|'+os.environ['SLURM_STEP_ID']+'|'+os.environ['SLURM_PROCID'],flush=True)
held=[]
for iteration in range(BACKGROUND_ROUNDS if background else 1):
    sockets=[]
    completed=False
    def new(kind):
        item=socket.socket(socket.AF_INET,kind); item.settimeout(2); sockets.append(item); return item
    try:
        listener=new(socket.SOCK_STREAM); listener.bind(('127.0.0.1',0)); listener.listen(1)
        client=new(socket.SOCK_STREAM); client.bind(('127.0.0.1',0))
        connect_control_socket(client,listener.getsockname())
        accepted,_=listener.accept(); accepted.settimeout(2); sockets.append(accepted)
        message=b'AMBITnet'
        client.sendall(message)
        def read_exact(item):
            data=b''
            while len(data)<len(message):
                part=item.recv(len(message)-len(data))
                if not part: raise ValueError('short TCP control receive')
                data+=part
            if data!=message: raise ValueError('TCP control data disagrees')
        read_exact(accepted); accepted.sendall(message); read_exact(client)
        refused=new(socket.SOCK_STREAM); refused.bind(('127.0.0.1',0))
        # Portable tests can exercise successful traffic separately. Native
        # qualification never selects traffic-only and still requires the raw
        # ECONNREFUSED record; timeout is not a refused or denied operation.
        if 'traffic-only' not in sys.argv[1:]:
            failed=new(socket.SOCK_STREAM)
            try: connect_control_socket(failed,refused.getsockname())
            except OSError as error:
                if error.errno!=errno.ECONNREFUSED: raise
            else: raise ValueError('non-listening socket unexpectedly accepted')
        receiver=new(socket.SOCK_DGRAM); receiver.bind(('127.0.0.1',0))
        sender=new(socket.SOCK_DGRAM); sender.bind(('127.0.0.1',0))
        if sender.sendto(message,receiver.getsockname())!=len(message): raise ValueError('short UDP send')
        data,peer=receiver.recvfrom(64)
        if data!=message or peer!=sender.getsockname(): raise ValueError('UDP control data disagrees')
        row=dict(pid=os.getpid(),uid=os.getuid(),tcp_server=listener.getsockname()[1],
                 tcp_client=client.getsockname()[1],refused=refused.getsockname()[1],
                 udp_server=receiver.getsockname()[1],udp_client=sender.getsockname()[1])
        print('AMBIT_OBSERVER_NETWORK|'+json.dumps(row,sort_keys=True),flush=True)
        if fault_work and iteration%100==0:
            subprocess.run(['/usr/bin/true'],check=True,timeout=2)
        completed=True
    finally:
        if background and iteration==0 and completed:
            # Keep the first witnessed objects alive throughout later bursts.
            # Explicit binds prevent port reuse from making its controls ambiguous.
            held.extend(sockets)
        else:
            for item in sockets: item.close()
    if background: time.sleep(BACKGROUND_INTERVAL_SECONDS)
for item in held: item.close()
if fault_work:
    print('AMBIT_NET_FINISHED|'+os.environ['SLURM_JOB_ID']+'|'+os.environ['SLURM_STEP_ID']+'|'+os.environ['SLURM_PROCID'],flush=True)
''')


DNS_QUERY = b'\x12\x34\x01\0\0\1\0\0\0\0\0\0\7success\5ambit\4test\0\0\1\0\1'
DNS_WORKER = r'''
import json,os,socket,sys
query=b'\x12\x34\x01\0\0\1\0\0\0\0\0\0\7success\5ambit\4test\0\0\1\0\1'
reply=query[:2]+b'\x81\x80\0\1\0\1\0\0\0\0'+query[12:]+b'\xc0\x0c\0\1\0\1\0\0\0\x3c\0\4\xc0\0\2\x0a'
port=int(sys.argv[1])
# Distinct loopback addresses let independent ranks use the declared DNS port
# without SO_REUSEPORT or an external resolver. Portable tests pass 127.0.0.1/0.
address=sys.argv[2] if len(sys.argv)>2 else '127.0.0.'+str(2+int(os.environ['SLURM_PROCID']))
with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as server, socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as client:
    server.settimeout(2); client.settimeout(2)
    server.bind((address,port)); client.bind(('127.0.0.1',0))
    if client.sendto(query,server.getsockname())!=len(query): raise ValueError('short DNS query send')
    request,peer=server.recvfrom(512)
    if request!=query or peer!=client.getsockname(): raise ValueError('DNS query or sender disagrees')
    if server.sendto(reply,peer)!=len(reply): raise ValueError('short DNS response send')
    response,peer=client.recvfrom(512)
    if response!=reply or peer!=server.getsockname(): raise ValueError('DNS response or peer disagrees')
    print('AMBIT_OBSERVER_DNS|'+json.dumps(dict(pid=os.getpid(),uid=os.getuid(),
        server_address=address,server_port=server.getsockname()[1],client_port=client.getsockname()[1],
        query_hex=query.hex()),sort_keys=True),flush=True)
'''


def stage_dns_worker(path: Path) -> None:
    stage_network_worker(path, source=DNS_WORKER)


def read_dns_witnesses(output: str) -> list[dict]:
    """Resource witnesses only; printed PID never establishes native membership."""
    import ipaddress
    rows=[]
    for line in output.splitlines():
        if not line.startswith('AMBIT_OBSERVER_DNS|'):
            continue
        row=json.loads(line.split('|',1)[1])
        if (not isinstance(row,dict) or set(row)!={'pid','uid','server_address','server_port','client_port','query_hex'}
                or type(row['pid']) is not int or row['pid']<=0 or type(row['uid']) is not int or row['uid']<0
                or any(type(row[key]) is not int or not 1<=row[key]<=65535 for key in ('server_port','client_port'))
                or not isinstance(row['server_address'],str)
                or not ipaddress.IPv4Address(row['server_address']).is_loopback
                or row['query_hex']!=DNS_QUERY.hex() or any(r['pid']==row['pid'] for r in rows)):
            raise ValueError('DNS control witness is invalid or duplicated')
        rows.append(row)
    if not rows or len(rows)>12:
        raise ValueError('DNS control witness inventory is empty or excessive')
    return rows


def audit_dns_controls(capture: object, *, subjects: list[dict], witnesses: list[dict],
                       unrelated_subject: dict, unrelated_witnesses: list[dict]) -> dict:
    """Require clean packet pairs and independently corroborated native actors."""
    import ipaddress
    from src.ambit.network_dns_dynamic_capture import parse_query, parse_response
    from src.ambit.schemas.network_sensor_records import (
        NetworkSensorStatus, NetworkOperationOutcome, NetworkResolvedAddress, NetworkAddressFamily)
    pids=[s['task_pid'] for s in subjects]
    if (capture.status is not NetworkSensorStatus.STOPPED or not subjects or len(set(pids))!=len(pids)
            or unrelated_subject['task_pid'] in pids or len(witnesses)!=len(subjects)
            or {w['pid'] for w in witnesses}!=set(pids) or len(unrelated_witnesses)!=1
            or unrelated_witnesses[0]['pid']!=unrelated_subject['task_pid']
            or any(s['uid']!=unrelated_subject['uid'] for s in subjects)):
        raise ValueError('DNS source health or native actor inventory disagrees')
    def verify(subject, witness):
        if witness['uid']!=subject['uid'] or witness['query_hex']!=DNS_QUERY.hex():
            raise ValueError('DNS control witness disagrees')
        eligible=[(i,r) for i,r in enumerate(capture.records,1)
            if r.pid==r.tgid==subject['task_pid'] and r.uid==subject['uid']
            and r.cgroup_id==subject['native_cgroup_id']
            and r.task_start_boot_ns==r.process_start_boot_ns<=subject['birth_boot_ns']
            and max(subject['birth_boot_ns'],subject['exec_boot_ns'])<=r.query_boot_ns
            <=r.response_boot_ns<=subject['death_boot_ns']]
        matches=[(i,r) for i,r in eligible if r.record_type==1 and not r.result_errno
            and r.query_payload==DNS_QUERY and r.address_family==2
            and r.server_address[:4]==ipaddress.IPv4Address(witness['server_address']).packed
            and r.local_address[:4]==b'\x7f\0\0\1'
            and r.server_port==witness['server_port'] and r.local_port==witness['client_port']]
        if len(matches)!=1:
            raise ValueError('DNS control lacks unique native actor, resource or successful outcome')
        ordinal,record=matches[0]
        query=parse_query(record.query_payload); response=parse_response(query,record.response_payload)
        if (response.outcome is not NetworkOperationOutcome.SUCCEEDED
                or response.answers!=(NetworkResolvedAddress(NetworkAddressFamily.IPV4,b'192.0.2.10'),)
                or record.query_truncated or record.response_truncated):
            raise ValueError('DNS control resolution outcome disagrees')
        paired=[r for _,r in eligible if r.record_type==3 and r.query_payload==record.query_payload
            and (r.socket_cookie,r.network_namespace_inode,r.query_boot_ns,r.local_port,r.server_port)==
                (record.socket_cookie,record.network_namespace_inode,record.query_boot_ns,record.local_port,record.server_port)]
        if len(paired)!=1:
            raise ValueError('DNS control query/response identity is missing or ambiguous')
        return dict(task_pid=subject['task_pid'],record_ordinal=ordinal,query_name=query.query_name.decode('ascii'))
    verified=[verify(s,next(w for w in witnesses if w['pid']==s['task_pid'])) for s in subjects]
    other=verify(unrelated_subject,unrelated_witnesses[0])
    return dict(subjects_verified=len(verified),subjects=verified,resolutions_verified=len(verified),
        unrelated_resolutions_verified=1,unrelated_subject=other,unrelated_activity_excluded=True,
        unselected_resolution_records=sum(r.record_type==1 and r.tgid not in pids for r in capture.records),
        dns_activity_qualified=True,workflow_attribution='selected-native-controls-only',measurement_complete=False)


def stage_network_worker(path: Path, *, source: str = NETWORK_WORKER) -> None:
    """Create the exact read-only control script despite the private umask."""
    descriptor=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600)
    with os.fdopen(descriptor,'wb') as target:
        target.write(source.encode())
        target.flush()
        os.fchmod(target.fileno(),0o444)
        os.fsync(target.fileno())


def read_network_witnesses(output: str, *, repeated: bool = False) -> list[dict]:
    """Read control outputs as resource witnesses, never as actor authority."""
    rows = []
    keys = {'pid','uid','tcp_server','tcp_client','refused','udp_server','udp_client'}
    for line in output.splitlines():
        if not line.startswith('AMBIT_OBSERVER_NETWORK|'):
            continue
        row = json.loads(line.split('|',1)[1])
        if (not isinstance(row,dict) or set(row)!=keys
                or any(type(v) is not int for v in row.values())
                or row['pid']<=0 or row['uid']<0
                or any(not 1<=row[key]<=65535 for key in keys-{'pid','uid'})):
            raise ValueError('network control witness is invalid')
        if not repeated and any(prior['pid']==row['pid'] for prior in rows):
            raise ValueError('duplicate network control witness')
        rows.append(row)
    if not rows or len(rows)>(NETWORK_BACKGROUND_ROUNDS if repeated else 30):
        raise ValueError('network control witness inventory is empty or excessive')
    return rows


def audit_unrelated_network_process(process: tuple, success: tuple, *, binding: dict,
                                    launched: dict) -> dict:
    """Corroborate the operator's direct child; never trust worker-reported PID."""
    from src.ambit.native_execution_join import join_native_executions
    from src.ambit.schemas.process_sensor_records import ProcessEventKind as Kind, ProcessLifecycleEvent
    joined=join_native_executions(run_id=binding['session_id'],process_records=process,
                                 successful_exec_records=success)
    if process[0].node_name!=binding['source_host'] or process[0].boot_id!=binding['boot_id']:
        raise ValueError('unrelated process source host or boot disagrees')
    pid=launched['pid']
    events=[r for r in process if isinstance(r,ProcessLifecycleEvent)]
    births=[r for r in events if r.event_kind is Kind.FORK and r.event.child_pid==pid
            and launched['before_boot_ns']<=r.common.boot_ns<=launched['after_boot_ns']]
    deaths=[r for r in events if r.event_kind is Kind.EXIT and r.event.pid==pid
            and launched['before_boot_ns']<=r.common.boot_ns<=launched['after_boot_ns']]
    if len(births)!=1 or len(deaths)!=1 or births[0].event.parent_pid!=launched['parent_pid']:
        raise ValueError('unrelated process direct parent or unique lifetime disagrees')
    birth,death=births[0].common.boot_ns,deaths[0].common.boot_ns
    executions=[(seq,e) for seq,e in joined.matches if e.exec_pid==e.old_pid==pid
                and e.filename==b'/usr/bin/python3.10' and birth<=e.boot_ns<=death]
    if len(executions)!=1:
        raise ValueError('unrelated process has no unique corroborated Python execution')
    sequence,execution=executions[0]
    event=next(r for r in events if r.common.sequence==sequence)
    if event.common.uid!=launched['uid']:
        raise ValueError('unrelated process native UID disagrees')
    return dict(task_pid=pid,uid=event.common.uid,native_cgroup_id=execution.cgroup_id,
                birth_boot_ns=birth,exec_boot_ns=execution.boot_ns,death_boot_ns=death,
                process_event_sequence=sequence,successful_exec_sequence=execution.sequence)


def audit_network_controls(raw: dict[str, bytes], *, subjects: list[dict], witnesses: list[dict],
                           unrelated_subject: dict, unrelated_witnesses: list[dict]) -> dict:
    """Check known native actors after callers replay source custody and health.

    Raw role/ordinal references stay separate. A successful PID match alone is
    insufficient: native fork/exec/exit, UID, cgroup and call interval must agree.
    This control is not a general workflow-membership or policy classifier.
    """
    from src.ambit.network_socket_operation_v03 import (
        NETWORK_SOCKET_OPERATION_RECORD_BYTES_V03 as size, decode_network_socket_operation_record_v03)
    from src.ambit.schemas.network_sensor_records import NetworkOperation as Op, NetworkTransport as Transport
    if set(raw)!={'socket-connect-shutdown','socket-lifecycle-transfer'}:
        raise ValueError('network control raw roles disagree')
    records = []
    for role,payload in sorted(raw.items()):
        if len(payload)%size:
            raise ValueError('network control raw stream is truncated')
        for offset in range(0,len(payload),size):
            records.append((role,offset//size+1,decode_network_socket_operation_record_v03(payload[offset:offset+size])))
    pids = [s['task_pid'] for s in subjects]
    if (not subjects or len(set(pids))!=len(pids) or unrelated_subject['task_pid'] in pids
            or len(witnesses)!=len(subjects) or {r['pid'] for r in witnesses}!=set(pids)):
        raise ValueError('network control actor inventory disagrees')
    if (not unrelated_witnesses
            or any(r['pid']!=unrelated_subject['task_pid'] for r in unrelated_witnesses)
            or any(s['uid']!=unrelated_subject['uid'] for s in subjects)):
        raise ValueError('unrelated control must be a distinct same-UID actor')

    def verify(subject: dict, witness: dict) -> dict:
        if witness['uid']!=subject['uid']:
            raise ValueError('network witness UID disagrees with native actor')
        eligible = [(role,index,r) for role,index,r in records
            if r.pid==r.tgid==subject['task_pid'] and r.uid==subject['uid']
            and r.cgroup_id==subject['native_cgroup_id']
            and max(subject['birth_boot_ns'],subject['exec_boot_ns'])<=r.entry_boot_ns
            <=r.exit_boot_ns<=subject['death_boot_ns']]
        references=[]
        cookie_namespaces=[]
        for op,transport,port,error,amount in (
            (Op.CONNECT,Transport.TCP,witness['tcp_server'],0,None),
            (Op.ACCEPT,Transport.TCP,witness['tcp_client'],0,None),
            (Op.SEND,Transport.TCP,witness['tcp_server'],0,8),
            (Op.RECEIVE,Transport.TCP,witness['tcp_server'],0,8),
            (Op.CONNECT,Transport.TCP,witness['refused'],111,None),
            (Op.SEND,Transport.UDP,witness['udp_server'],0,8),
            (Op.RECEIVE,Transport.UDP,witness['udp_client'],0,8)):
            matches=[(role,index,r) for role,index,r in eligible
                if r.operation is op and r.transport is transport and r.result_errno==error
                and r.remote_endpoint is not None and not r.remote_endpoint.truncated
                and r.remote_endpoint.address==b'127.0.0.1' and r.remote_endpoint.port==port
                and (amount is None or r.bytes_transferred==amount)]
            if len(matches)!=1:
                raise ValueError('network control lacks unique native actor/resource/outcome support')
            role,index,r=matches[0]
            expected_role='socket-connect-shutdown' if op is Op.CONNECT else 'socket-lifecycle-transfer'
            if role!=expected_role:
                raise ValueError('network control operation producer disagrees')
            references.append(dict(role=role,record_ordinal=index,operation=op.value,
                                   entry_boot_ns=r.entry_boot_ns,exit_boot_ns=r.exit_boot_ns))
            if transport is Transport.TCP and port==witness['tcp_server']:
                cookie_namespaces.append((r.socket_cookie,r.network_namespace_inode))
        if len(set(cookie_namespaces))!=1:
            raise ValueError('TCP control socket identity disagrees across producers')
        return dict(task_pid=subject['task_pid'],references=references)

    verified=[verify(s,next(r for r in witnesses if r['pid']==s['task_pid'])) for s in subjects]
    # The first unrelated iteration is checked exactly. Its full raw inventory
    # remains excluded by native process identity, including later iterations.
    other=verify(unrelated_subject,unrelated_witnesses[0])
    if not any(max(s['exec_boot_ns'],unrelated_subject['exec_boot_ns'])
               <min(s['death_boot_ns'],unrelated_subject['death_boot_ns']) for s in subjects):
        raise ValueError('unrelated control did not overlap selected actor lifetimes')
    if not any(r.pid==r.tgid==unrelated_subject['task_pid']
               and r.uid==unrelated_subject['uid'] and r.cgroup_id==unrelated_subject['native_cgroup_id']
               and unrelated_subject['exec_boot_ns']<=r.entry_boot_ns<=r.exit_boot_ns<=unrelated_subject['death_boot_ns']
               and any(s['exec_boot_ns']<=r.entry_boot_ns<=r.exit_boot_ns<=s['death_boot_ns'] for s in subjects)
               for _,_,r in records):
        raise ValueError('no unrelated network activity occurred during selected lifetimes')
    return dict(subjects_verified=len(verified),subjects=verified,control_events_verified=7*len(verified),
        unrelated_control_events_verified=len(other['references']),unrelated_activity_excluded=True,
        concurrent_network_activity_verified=True,
        unselected_socket_records=sum(r.tgid not in pids for _,_,r in records),
        workflow_attribution='selected-native-controls-only',measurement_complete=False,
        dns_activity_qualified=False)


def read_stack(path: Path, *, owner: int = 0) -> bytes:
    """Read only one protected regular config; never follow a link."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError as error:
        raise ValueError('unsafe plugstack path') from error
    try:
        before = os.fstat(fd)
        if (not stat.S_ISREG(before.st_mode) or before.st_uid != owner or before.st_nlink != 1
                or stat.S_IMODE(before.st_mode) != 0o444 or before.st_size > 65536):
            raise ValueError('unsafe plugstack metadata')
        with os.fdopen(os.dup(fd), 'rb') as source:
            data = source.read(65537)
        def identity(info):
            return (info.st_dev, info.st_ino, info.st_uid, info.st_gid, info.st_mode,
                    info.st_nlink, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
        if identity(os.fstat(fd)) != identity(before) or identity(path.lstat()) != identity(before):
            raise ValueError('plugstack changed while reading')
        return data
    finally:
        os.close(fd)


def check_stack_ancestry(path: Path, *, owner: int = 0,
                         trusted_parents: dict[Path, tuple[int, int, int]] | None = None) -> None:
    """Check before requesting any allocation, and again before each write."""
    for parent in (path.parent, *path.parent.parents):
        info = parent.lstat()
        reviewed = (trusted_parents or {}).get(parent)
        if reviewed is None:
            trusted = (info.st_uid in (0, owner) and
                       (not info.st_mode & 0o022 or (info.st_uid == 0 and info.st_mode & stat.S_ISVTX)))
        else:
            # An explicit deployment binding is exact, not permission to trust
            # this UID at unrelated ancestors or to accept writable directories.
            trusted = (reviewed[2] == 0o755 and
                       (info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) == reviewed)
        if not stat.S_ISDIR(info.st_mode) or not trusted:
            raise ValueError(f'unsafe plugstack ancestry: {parent} '
                             f'uid={info.st_uid} gid={info.st_gid} mode={stat.S_IMODE(info.st_mode):04o} '
                             f'symlink={stat.S_ISLNK(info.st_mode)}')


def replace_stack(path: Path, expected: bytes, replacement: bytes, *, owner: int = 0,
                  trusted_parents: dict[Path, tuple[int, int, int]] | None = None) -> None:
    """Refuse unknown bytes and preserve the reviewed config on failed checks."""
    check_stack_ancestry(path, owner=owner, trusted_parents=trusted_parents)
    if read_stack(path, owner=owner) != expected:
        raise ValueError('plugstack bytes differ; refusing replacement')
    fd, name = tempfile.mkstemp(prefix='.ambit-observer-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as target:
            target.write(replacement)
            target.flush()
            os.fchmod(target.fileno(), 0o444)
            os.fsync(target.fileno())
        if read_stack(path, owner=owner) != expected:
            raise ValueError('plugstack changed before replacement')
        os.replace(name, path)
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def check_work(output: str, job: int, host: str, *, network_actors: bool = False,
               dns_actors: bool = False) -> set[tuple[int, int]]:
    if network_actors and dns_actors:
        raise ValueError('separate DNS and socket control modes required')
    if dns_actors:
        if len(read_dns_witnesses(output))!=2:
            raise ValueError('two distinct DNS rank reports are required')
        output='\n'.join(line for line in output.splitlines() if not line.startswith('AMBIT_OBSERVER_DNS|'))
    if network_actors:
        # Both frames are produced by this opt-in control. Validate the closed
        # network witness format before separating it from rank markers. Do not
        # ignore arbitrary stdout or treat printed PIDs as platform attribution.
        if len(read_network_witnesses(output))!=2:
            raise ValueError('two distinct network rank reports are required')
        output='\n'.join(line for line in output.splitlines()
                         if not line.startswith('AMBIT_OBSERVER_NETWORK|'))
    rows = []
    for line in output.splitlines():
        match = re.fullmatch(r'AMBIT_OBSERVER_WORK\|(\d+)\|(\d+)\|([01])\|([A-Za-z0-9-]+)', line)
        if not match or int(match[1]) != job or match[4] != host:
            raise ValueError('native task output identity disagrees')
        rows.append((int(match[2]), int(match[3])))
    if len(rows) != 2 or len(set(rows)) != 2 or {rank for _, rank in rows} != {0, 1} or len({step for step, _ in rows}) != 1:
        raise ValueError('native task output is missing, duplicated or mixed')
    return set(rows)


def audit_entries(records: list[dict], rows: set[tuple[int, int]], host: str, boot: str,
                  *, job: int, expected_arguments: tuple[str, ...] | None = None) -> int:
    from src.ambit.slurm_observer_notice import decode_slurm_observer_notice
    found = []
    for record in records:
        raw = bytes.fromhex(record['raw_notice_hex'])
        notice = decode_slurm_observer_notice(raw)
        if (record['schema_version'] != 'ambit.slurm-observer-receipt/v0.1'
                or record['raw_notice_sha256'] != hashlib.sha256(raw).hexdigest()
                or record['notice'] != notice or record['peer']['uid'] != 0
                or record['peer']['pid'] != notice['emitter_pid']
                or record['source_host'] != host or record['boot_id'] != boot
                or notice['job_id'] != job):
            raise ValueError('native callback source identity disagrees')
        if notice['action'] != 'rank-entry':
            continue
        expected_arguments = expected_arguments or ('/bin/sh', '-c', WORK)
        if notice['argv_status'] != 'complete' or notice['argv_hex'] != [x.encode().hex() for x in expected_arguments]:
            raise ValueError('native callback arguments disagree')
        if notice['local_task_id'] != notice['global_task_id']:
            raise ValueError('single-node callback rank disagrees')
        found.append((notice['step_id'], notice['global_task_id']))
    if len(found) != 2 or set(found) != rows:
        raise ValueError('native rank-entry coverage disagrees')
    return len(found)


def audit_accounting(output: str, job: int, host: str, successful_steps: set[int]) -> dict:
    """Corroborate real step outcomes from retained scheduler accounting."""
    found = {}
    for line in output.splitlines():
        fields = [field.strip() for field in line.split('|')]
        if len(fields) != 5:
            raise ValueError('scheduler accounting record shape disagrees')
        identity, state, exit_code, node, tasks = fields
        match = re.fullmatch(str(job) + r'\.([0-9]+)', identity)
        if match is None:
            continue  # Allocation/extern rows are not the tested numeric steps.
        step = int(match[1])
        if step in found or node != host or tasks != '2':
            raise ValueError('scheduler accounting step identity or topology disagrees')
        found[step] = (state, exit_code)
    if not successful_steps <= found.keys() or len(found) != len(successful_steps) + 1:
        raise ValueError('scheduler accounting has omitted or unexpected tested steps')
    if any(found[step] != ('COMPLETED', '0:0') for step in successful_steps):
        raise ValueError('scheduler accounting success outcome disagrees')
    failed = set(found) - successful_steps
    if len(failed) != 1 or found[next(iter(failed))] != ('FAILED', '7:0'):
        raise ValueError('scheduler accounting deliberate failure disagrees')
    return {'successful_steps': sorted(successful_steps), 'failed_step': next(iter(failed))}


def verify_reviewed_baseline(payload: bytes, pin: str) -> bytes:
    """Admit only a pinned AMBIT-only original; never remove site enforcement."""
    if not re.fullmatch('[0-9a-f]{64}',pin) or hashlib.sha256(payload).hexdigest()!=pin:
        raise ValueError('reviewed original plugstack pin disagrees')
    if payload==LEGACY_STACK and pin==LEGACY_SHA256:
        return payload
    from src.ambit.slurm_observer_deployment import require_optional_stack
    match=re.fullmatch(rb'optional (/opt/ambit/slurm-observer/[0-9a-f]{64}/observer[.]so) notice-socket=[^\n]+\n',payload)
    if match is None:
        raise ValueError('original plugstack is not a reviewed AMBIT-only configuration')
    require_optional_stack(payload,Path(match[1].decode('ascii')))
    return payload


def load_continuous_calibration_profile(path: Path, pin: str, *, assets: Path,
                                        trusted_uid: int = 0) -> dict:
    """Admit a complete pinned candidate; installed production selection is untouched."""
    from src.ambit.slurm_observer_capture import _file,decode_capture_profile,CONTINUOUS_PROFILE,_check_artifacts,_ROLES
    if path!=assets/'continuous-profile.json' or not re.fullmatch('[0-9a-f]{64}',pin):
        raise ValueError('continuous calibration profile path or pin disagrees')
    payload=_file(path,trusted_uid,read=True,maximum=65536)
    if hashlib.sha256(payload).hexdigest()!=pin or stat.S_IMODE(path.lstat().st_mode)!=0o444:
        raise ValueError('continuous calibration profile is unsafe or changed')
    profile=decode_capture_profile(payload)
    if (profile['schema_version']!=CONTINUOUS_PROFILE or profile['capture_cgroup']!='/sys/fs/cgroup'
            or profile['cluster_name']!='white-lion' or profile['maximum_seconds']>360
            or profile['stop_timeout_seconds']>15 or profile['readiness_timeout_seconds']>15
            or profile['storage']['delivery_grace_seconds']>30
            or profile['storage']['worker_stop_seconds']>5 or profile['storage']['workers']>4):
        raise ValueError('unsupported continuous calibration scope or lifecycle bounds')
    _check_artifacts(profile,trusted_uid)
    for role in _ROLES:
        expected=0o444 if role.endswith('_bpf') else 0o555
        if stat.S_IMODE(Path(profile[role]).lstat().st_mode)!=expected:
            raise ValueError('continuous calibration artifacts must be immutable')
    return profile


def load_archived_calibration_inputs(root: Path, *, replay_pin: str, capture_pin: str,
                                     health_output: Path, trusted_uid: int = 0) -> dict:
    """Verify archive reconstruction, then expose the same native control inputs.

    Clean source health is necessary, never sufficient for control qualification.
    The unchanged independent actor/resource audits must still pass afterward.
    """
    from src.ambit.observer_reconstructed_audit import audit_reconstructed_capture,_VerifiedPayloads
    from src.ambit.observer_capture_replay import _manifest_members
    from src.ambit.storage.jsonl_process_sensor_records import decode_process_sensor_stream
    from src.ambit.storage.json_trusted_successful_exec import decode_trusted_successful_exec_stream
    health=audit_reconstructed_capture(root,health_output,replay_manifest_sha256=replay_pin,
        capture_manifest_sha256=capture_pin,trusted_uid=trusted_uid)
    if not health['all_sources_replayed'] or not health['all_sources_clean']:
        raise ValueError('archived native sources are not clean; preserve source-health report')
    payloads=_VerifiedPayloads(root,_manifest_members(root,replay_pin,trusted_uid),trusted_uid)
    return dict(root=root,payloads=payloads,source_health=health,
        profile=json.loads(payloads['capture-profile.json']),binding=json.loads(payloads['capture-binding.json']),
        process=decode_process_sensor_stream(payloads['process/events.jsonl']),
        success=decode_trusted_successful_exec_stream(payloads['success/events.jsonl']))


def audit_kernel_capture(profile: dict, binding: dict, process: tuple, success: tuple,
                         notices: list[dict], *, job: int) -> dict:
    """Corroborate callback-selected execs inside observed fork/exit lifetimes.

    This verifies these controls, not membership of all subtree activity in a
    workflow. Neither a pathname nor a PID/timestamp resemblance is an identity.
    """
    from src.ambit.native_execution_join import join_native_executions
    from src.ambit.schemas.process_sensor_records import ProcessEventKind, ProcessLifecycleEvent
    from src.ambit.slurm_observer_notice import decode_slurm_observer_notice
    joined = join_native_executions(run_id=binding['session_id'], process_records=process,
                                    successful_exec_records=success)
    pc, sc = process[0], success[0]
    if (pc.node_name != binding['source_host'] or pc.boot_id != binding['boot_id']
            or pc.cluster_name != profile['cluster_name']
            or pc.collector_euid != 0 or pc.collector_pid != binding['collector_pids']['process']
            or pc.sensor_binary_sha256 != profile['process_collector_sha256']
            or pc.target_cgroup_path != profile['capture_cgroup']
            or pc.target_cgroup_path != binding['capture_cgroup']
            or pc.target_cgroup_id != binding['target_cgroup_id']
            or pc.scope_match.value != 'target_and_descendants'
            or sc.producer_instance_id != binding['producer_instance_id']
            or pc.started_boot_ns > binding['collectors_ready_boottime_ns']):
        raise ValueError('pre-armed kernel source context disagrees')
    events = [r for r in process if isinstance(r, ProcessLifecycleEvent)]
    events_by_sequence = {r.common.sequence: r for r in events}
    verified = []
    argument_count = 0
    identities = set()
    for record in notices:
        raw = bytes.fromhex(record['raw_notice_hex'])
        notice = decode_slurm_observer_notice(raw)
        if notice['action'] != 'rank-entry':
            continue
        if (hashlib.sha256(raw).hexdigest() != record['raw_notice_sha256'] or notice != record['notice']
                or record['peer']['uid'] != 0 or record['peer']['pid'] != notice['emitter_pid']
                or record['source_host'] != pc.node_name or record['boot_id'] != pc.boot_id
                or notice['job_id'] != job or notice['clock_kind'] != 'boottime'
                or notice['callback_ns'] < binding['collectors_ready_boottime_ns']
                or notice['argv_status'] != 'complete'):
            raise ValueError('pre-armed native notice context disagrees')
        identity = (notice['step_id'], notice['global_task_id'])
        if identity in identities:
            raise ValueError('duplicate callback-selected native subject')
        identities.add(identity)
        pid = notice['task_pid']
        lifetime_events = []
        for event in events:
            if event.event_kind is ProcessEventKind.FORK and event.event.child_pid == pid:
                lifetime_events.append((event.common.boot_ns, event.common.sequence, 'birth'))
            elif event.event_kind is ProcessEventKind.EXIT and event.event.pid == pid:
                lifetime_events.append((event.common.boot_ns, event.common.sequence, 'death'))
        active = None
        lifetimes = []
        for timestamp, _sequence, kind in sorted(lifetime_events):
            if kind == 'birth':
                if active is not None:
                    raise ValueError('ambiguous native PID lifetime')
                active = timestamp
            elif active is not None:
                lifetimes.append((active, timestamp))
                active = None
        enclosing = [(start, end) for start, end in lifetimes if start <= notice['callback_ns'] <= end]
        if len(enclosing) != 1:
            raise ValueError('native callback has no unique observed fork/exit lifetime')
        start, end = enclosing[0]
        arguments = tuple(bytes.fromhex(value) for value in notice['argv_hex'])
        candidates = [(sequence, execution) for sequence, execution in joined.matches
            if execution.exec_pid == pid and execution.old_pid == pid
            and execution.filename == arguments[0]
            and max(start, notice['callback_ns']) <= execution.boot_ns <= end]
        if len(candidates) != 1:
            raise ValueError('native callback has no unique corroborated kernel execution')
        sequence, execution = candidates[0]
        if execution.observed_argv is not None:
            if execution.observed_argv != arguments:
                raise ValueError('post-exec native arguments disagree')
            argument_count += 1
        verified.append({'step_id': identity[0], 'global_task_id': identity[1],
            'task_pid': pid, 'process_event_sequence': sequence,
            'successful_exec_sequence': execution.sequence, 'native_cgroup_id': execution.cgroup_id,
            'birth_boot_ns': start, 'exec_boot_ns': execution.boot_ns, 'death_boot_ns': end,
            'uid': events_by_sequence[sequence].common.uid})
    if not verified:
        raise ValueError('no callback-selected kernel subjects were verified')
    return dict(rank_executions_verified=len(verified), arguments_verified=argument_count,
        subjects=verified, all_kernel_matches=len(joined.matches),
        unresolved_lifecycle_count=len(joined.unresolved_lifecycle),
        unmatched_success_count=len(joined.unmatched_successes),
        workflow_attribution='not-established', measurement_complete=False)


def audit_filesystem_capture(profile: dict, binding: dict, context_payload: bytes,
                            raw: bytes, terminal: bytes, kernel: dict, witness: dict) -> dict:
    """Replay known file-open controls against independently verified rank lives."""
    import errno
    from src.ambit.filesystem_sensor_capture import build_filesystem_sensor_stream_from_bytes
    from src.ambit.filesystem_sensor_abi import (
        FILESYSTEM_SENSOR_RECORD_BYTES_V01, FILESYSTEM_SENSOR_PATH_CAPACITY_V01, decode_filesystem_open_record)
    from src.ambit.schemas.filesystem_sensor_records import FilesystemSensorContext, FilesystemSensorStatus
    from src.ambit.storage.jsonl_filesystem_sensor_records import decode_filesystem_sensor_record, validate_filesystem_sensor_stream
    from src.ambit.slurm_observer_capture import filesystem_ring_capacity
    context = decode_filesystem_sensor_record(context_payload)
    if (not isinstance(context, FilesystemSensorContext) or context.node_name != binding['source_host']
            or context.cluster_name != profile['cluster_name'] or context.boot_id != binding['boot_id']
            or context.collector_euid != 0 or context.collector_pid != binding['collector_pids']['filesystem']
            or context.sensor_binary_sha256 != profile['filesystem_collector_sha256']
            or context.sensor_instance_id != binding['filesystem_sensor_instance_id']
            or binding['filesystem_platform_source'] != 'live-linux'
            or context.target_cgroup_id != binding['target_cgroup_id']
            or context.target_cgroup_path != profile['capture_cgroup']
            or context.scope_match.value != 'target_and_descendants'
            or context.maximum_path_bytes != FILESYSTEM_SENSOR_PATH_CAPACITY_V01
            or context.ring_buffer_capacity_bytes != filesystem_ring_capacity(profile)
            or context.drain_interval_microseconds != 1000
            or context.started_boot_ns > binding['collectors_ready_boottime_ns']):
        raise ValueError('filesystem source context disagrees with pre-armed capture')
    records = validate_filesystem_sensor_stream(build_filesystem_sensor_stream_from_bytes(raw, terminal, context))
    health = records[-1]
    if (health.status is not FilesystemSensorStatus.STOPPED or any(getattr(health, name) for name in
        ('ring_reservation_failures', 'abi_records_rejected', 'userspace_write_failures',
         'pending_misses', 'pending_update_failures'))):
        raise ValueError('filesystem source is incomplete')
    native = [decode_filesystem_open_record(raw[index:index + FILESYSTEM_SENSOR_RECORD_BYTES_V01])
              for index in range(0, len(raw), FILESYSTEM_SENSOR_RECORD_BYTES_V01)]
    expected = witness['allowed']
    completed = []
    for subject in kernel['subjects']:
        eligible = [r for r in native if r.pid == r.tgid == subject['task_pid']
            and r.uid == subject['uid'] and r.cgroup_id == subject['native_cgroup_id']
            and max(subject['birth_boot_ns'], subject['exec_boot_ns']) <= r.entry_boot_ns
            <= r.exit_boot_ns <= subject['death_boot_ns']]
        succeeded = [r for r in eligible if r.result >= 0 and r.object_enriched
            and (r.device_major, r.device_minor, r.inode) ==
                (expected['device_major'], expected['device_minor'], expected['inode'])]
        denied = [r for r in eligible if r.result == -errno.EACCES
                  and r.input_path == witness['denied']['path'].encode() and not r.input_path_truncated]
        failed = [r for r in eligible if r.result == -errno.ENOENT
                  and r.input_path == witness['missing']['path'].encode() and not r.input_path_truncated]
        if not succeeded or not denied or not failed:
            raise ValueError('known filesystem controls lack actor/lifetime/resource/outcome support')
        completed.append({'task_pid': subject['task_pid'], 'successful_opens': len(succeeded),
                          'denied_attempts': len(denied), 'failed_attempts': len(failed)})
    if not completed:
        raise ValueError('no filesystem control subjects were verified')
    return dict(subjects_verified=len(completed), subjects=completed,
        operation_boundary=health.operation_boundary,unadmitted_exits=health.unadmitted_exits,
        successful_opens_verified=sum(row['successful_opens'] for row in completed),
        denied_attempts_verified=sum(row['denied_attempts'] for row in completed),
        failed_attempts_verified=sum(row['failed_attempts'] for row in completed),
        failed_attempt_object_identity_established=False,
        workflow_attribution='not-established', measurement_complete=False)


def verify_capture_files(root: Path, *, filesystem_terminal_required: bool = True,
                         failed_network_channel: str | None = None, trusted_uid: int = 0) -> None:
    """Verify the closed raw session inventory before decoding native sources."""
    from src.ambit.slurm_observer_capture import _file
    if failed_network_channel is not None and failed_network_channel not in NETWORK_CHANNEL_ROLES:
        raise ValueError('unsupported failed network source')
    manifest = _file(root / 'SHA256SUMS', trusted_uid, read=True, maximum=65536).decode()
    seen = set()
    for line in manifest.splitlines():
        digest, name = line.split('  ', 1)
        path = Path(name)
        if (not re.fullmatch('[0-9a-f]{64}', digest) or path.is_absolute() or '..' in path.parts
                or path.as_posix() != name or name in seen or name == 'SHA256SUMS'):
            raise ValueError('native capture manifest member is invalid')
        seen.add(name)
        if _file(root / name, trusted_uid, maximum=1073741824, allow_empty=True) != digest:
            raise ValueError('native capture manifest digest disagrees')
    actual = {path.relative_to(root).as_posix() for path in root.rglob('*')
              if not stat.S_ISDIR(path.lstat().st_mode) and path != root / 'SHA256SUMS'}
    required = {'profile.json', 'binding.json', 'terminal.json',
                              'process/events.jsonl', 'success/events.jsonl',
                              'filesystem/context.jsonl', 'filesystem/filesystem.raw',
                              'filesystem/runtime-provenance.json'}
    if filesystem_terminal_required:
        required.add('filesystem/collector-terminal.json')
    required.update(channel + '/' + name for channel in NETWORK_CHANNEL_ROLES
                    for name in ('context.jsonl', 'events.raw', 'collector.stderr'))
    required.update(channel+'/terminal.json' for channel in NETWORK_CHANNEL_ROLES
                    if channel!=failed_network_channel)
    if failed_network_channel is not None and failed_network_channel+'/terminal.json' in seen:
        raise ValueError('killed network recorder published an unexpected terminal')
    if seen != actual or not required <= seen:
        raise ValueError('native capture manifest inventory disagrees')


def check_owned_capture_unit(properties: str, *, runtime: Path, profile: Path, pin: str) -> None:
    """Authorize cleanup from unit configuration, never a notice or PID label."""
    values = dict(line.split('=', 1) for line in properties.splitlines() if '=' in line)
    execution = values.get('ExecStart', '')
    if (values.get('User') != 'root' or values.get('KillMode') != 'mixed'
            or 'src.ambit.slurm_observer_capture' not in execution
            or str(runtime) not in execution
            or '--profile ' + str(profile) + ' ' not in execution
            or '--profile-sha256 ' + pin + ' ' not in execution):
        raise ValueError('refusing control of an unverified observer unit')


def save(path: Path, value: object) -> None:
    with path.open('x', encoding='utf-8') as target:
        json.dump(value, target, sort_keys=True)
        target.write('\n')
        target.flush()
        os.fsync(target.fileno())


def seal_controls(root: Path) -> None:
    """Hash actual closed qualification files, including incomplete captures."""
    lines = []
    for path in sorted(root.rglob('*')):
        info = path.lstat()
        if stat.S_ISDIR(info.st_mode):
            continue
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError('qualification output contains an unsafe source')
        lines.append(hashlib.sha256(path.read_bytes()).hexdigest() + '  ' + str(path.relative_to(root)) + '\n')
        if stat.S_IMODE(info.st_mode) != 0o400:
            path.chmod(0o400)
    manifest = root / 'SHA256SUMS'
    with manifest.open('x') as target:
        target.write(''.join(lines))
        target.flush()
        os.fsync(target.fileno())
    manifest.chmod(0o400)


def wait_for(predicate, timeout: float = 5) -> None:
    deadline = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() >= deadline:
            raise ValueError('bounded control witness timed out')
        time.sleep(0.02)


def bind_filesystem_candidate(profile: dict, *, candidate: Path | None, pin: str | None,
                              assets: Path, trusted_uid: int = 0) -> tuple[dict, dict | None]:
    """Select a protected qualification-only BPF object; preserve installed inputs."""
    selected = dict(profile)
    if candidate is None and pin is None:
        return selected, None
    if (candidate != assets / 'filesystem_open_v01.bpf.o' or not isinstance(pin, str)
            or re.fullmatch('[0-9a-f]{64}', pin) is None):
        raise ValueError('filesystem candidate path and pin must be bound together')
    from src.ambit.slurm_observer_capture import _file
    if (_file(candidate, trusted_uid) != pin
            or stat.S_IMODE(candidate.lstat().st_mode) != 0o444):
        raise ValueError('filesystem candidate artifact hash disagrees')
    receipt = dict(installed_path=profile['filesystem_bpf'], installed_sha256=profile['filesystem_bpf_sha256'],
        candidate_path=str(candidate), candidate_sha256=pin, installed_profile_changed=False)
    selected.update(filesystem_bpf=str(candidate), filesystem_bpf_sha256=pin)
    return selected, receipt


def bind_filesystem_pair_candidate(profile: dict, *, collector: Path | None, collector_pin: str | None,
                                   candidate: Path | None, pin: str | None,
                                   assets: Path, trusted_uid: int = 0) -> tuple[dict, dict | None]:
    """Select both explicit artifacts; never mix a new BPF map with an old reader."""
    if all(v is None for v in (collector,collector_pin,candidate,pin)):
        return dict(profile),None
    if (collector!=assets/'filesystem-collector' or not isinstance(collector_pin,str)
            or re.fullmatch('[0-9a-f]{64}',collector_pin) is None or candidate is None or pin is None):
        raise ValueError('filesystem collector and BPF candidate must be selected as one pinned pair')
    from src.ambit.slurm_observer_capture import _file
    if _file(collector,trusted_uid)!=collector_pin or stat.S_IMODE(collector.lstat().st_mode)!=0o555:
        raise ValueError('filesystem collector candidate custody or pin disagrees')
    selected,receipt=bind_filesystem_candidate(profile,candidate=candidate,pin=pin,assets=assets,trusted_uid=trusted_uid)
    receipt.update(installed_collector_path=profile['filesystem_collector'],
        installed_collector_sha256=profile['filesystem_collector_sha256'],
        candidate_collector_path=str(collector),candidate_collector_sha256=collector_pin)
    selected.update(filesystem_collector=str(collector),filesystem_collector_sha256=collector_pin)
    return selected,receipt


def kill_owned_collector(pid: int, *, owner_pid: int, expected_prefix: list[str],
                         trusted_uid: int = 0) -> dict:
    """Fault only a verified child through a Linux process handle, never PID alone."""
    descriptor = os.pidfd_open(pid)
    try:
        directory = Path('/proc') / str(pid)
        status = dict(line.split(':', 1) for line in (directory / 'status').read_text().splitlines() if ':' in line)
        argv = (directory / 'cmdline').read_bytes().rstrip(b'\0').split(b'\0')
        actual = [os.fsdecode(value) for value in argv]
        fdinfo = dict(line.split(':', 1) for line in Path('/proc/self/fdinfo', str(descriptor)).read_text().splitlines() if ':' in line)
        if (not actual or not expected_prefix
                or int(status['PPid']) != owner_pid or any(int(value) != trusted_uid for value in status['Uid'].split())
                or actual[:-1] != expected_prefix or not actual[-1].isdigit() or int(actual[-1]) < 3
                or os.readlink(directory / 'exe') != expected_prefix[0] or int(fdinfo['Pid']) != pid):
            raise ValueError('collector fault target ownership disagrees')
        signal.pidfd_send_signal(descriptor, signal.SIGKILL)
        return dict(pid=pid, owner_pid=owner_pid, pidfd_target_verified=True,
                    signal='SIGKILL', command_sha256=hashlib.sha256(b'\0'.join(argv)).hexdigest())
    finally:
        os.close(descriptor)


def bind_network_candidates(profile: dict, inputs: dict, *, assets: Path, trusted_uid: int = 0) -> dict:
    """Require three explicit protected native interfaces, never installed-role inference."""
    roles = {'dns':'network_dns', 'socket-connect-shutdown':'network_connect_shutdown',
             'socket-lifecycle-transfer':'network_lifecycle_transfer'}
    if (not isinstance(inputs, dict) or set(inputs) != {'dns_server_port', 'producers'}
            or type(inputs['dns_server_port']) is not int or not 1 <= inputs['dns_server_port'] <= 65535
            or not isinstance(inputs['producers'], dict) or set(inputs['producers']) != set(roles)):
        raise ValueError('native network candidate declaration is invalid')
    from src.ambit.slurm_observer_capture import _file
    selected = dict(profile, dns_server_port=inputs['dns_server_port'])
    for role, prefix in roles.items():
        producer = inputs['producers'][role]
        if not isinstance(producer, dict) or set(producer) != {'collector','collector_sha256','bpf_object','bpf_object_sha256'}:
            raise ValueError('native network producer role is incomplete')
        for field, suffix, mode, key in (('collector','.collector',0o555,'_collector'), ('bpf_object','.bpf.o',0o444,'_bpf')):
            path = assets / (role + suffix)
            pin = producer[field + '_sha256']
            if (producer[field] != str(path) or not isinstance(pin, str) or re.fullmatch('[0-9a-f]{64}', pin) is None
                    or _file(path, trusted_uid) != pin or stat.S_IMODE(path.lstat().st_mode) != mode):
                raise ValueError('native network candidate path, custody or hash disagrees')
            selected[prefix + key] = str(path)
            selected[prefix + key + '_sha256'] = pin
    return selected


def audit_filesystem_failure(terminal: dict) -> None:
    """An expected recorder failure never becomes a clean measurement."""
    if (terminal.get('setup_ready') is not True or terminal.get('capture_lifecycle_complete') is not False
            or terminal.get('measurement_complete') is not False or terminal.get('errors') != []
            or terminal.get('budget_exceeded') is not False or terminal.get('stop_reason') != 'requested'
            or terminal.get('collector_exit_codes') != {'process':0, 'success':0, 'filesystem':-signal.SIGKILL,
                'network-dns':0, 'network-connect':0, 'network-transfer':0}
            or terminal.get('collector_failures') != {'filesystem':{
                'returncode':-signal.SIGKILL, 'reason':'collector-exited-before-session-stop'}}
            or terminal.get('source_semantic_verification') != 'pending-independent-replay'):
        raise ValueError('filesystem interruption did not retain the exact incomplete-source outcome')


def audit_network_failure(terminal: dict, channel: str) -> None:
    """A controlled recorder death permits control success, never clean data."""
    if channel not in NETWORK_CHANNEL_ROLES:
        raise ValueError('unsupported network fault role')
    expected=dict.fromkeys(('process','success','filesystem',*NETWORK_CHANNEL_ROLES),0)
    expected[channel]=-signal.SIGKILL
    if (terminal.get('setup_ready') is not True or terminal.get('capture_lifecycle_complete') is not False
            or terminal.get('measurement_complete') is not False or terminal.get('errors')!=[]
            or terminal.get('budget_exceeded') is not False or terminal.get('stop_reason')!='requested'
            or terminal.get('collector_exit_codes')!=expected
            or terminal.get('collector_failures')!={channel:{'returncode':-signal.SIGKILL,
                'reason':'collector-exited-before-session-stop'}}
            or terminal.get('source_semantic_verification')!='pending-independent-replay'):
        raise ValueError('network interruption did not retain the exact incomplete-source outcome')


def audit_post_fault_recording(process: tuple, success: tuple, filesystem_raw: bytes,
                               *, binding: dict, signal_boot_ns: int, stopped_boot_ns: int,
                               work_uid: int) -> dict:
    """Require actual post-signal events after callers verify custody and health.

    UID selects the declared control user's activity; it does not establish
    workflow membership. Process executions still need the exact native join.
    """
    from src.ambit.native_execution_join import join_native_executions
    from src.ambit.schemas.process_sensor_records import ProcessLifecycleEvent
    from src.ambit.filesystem_sensor_abi import FILESYSTEM_SENSOR_RECORD_BYTES_V01 as size, decode_filesystem_open_record
    if (type(signal_boot_ns) is not int or type(stopped_boot_ns) is not int or type(work_uid) is not int
            or not 0<signal_boot_ns<stopped_boot_ns or work_uid<0 or len(filesystem_raw)%size):
        raise ValueError('post-fault source interval or filesystem framing is invalid')
    joined=join_native_executions(run_id=binding['session_id'],process_records=process,successful_exec_records=success)
    by_sequence={r.common.sequence:r for r in process if isinstance(r,ProcessLifecycleEvent)}
    executions=[(sequence,r) for sequence,r in joined.matches
        if signal_boot_ns<r.boot_ns<=stopped_boot_ns and r.filename==b'/usr/bin/true'
        and by_sequence[sequence].common.uid==work_uid]
    files=[decode_filesystem_open_record(filesystem_raw[offset:offset+size])
           for offset in range(0,len(filesystem_raw),size)]
    opened=[r for r in files if signal_boot_ns<r.exit_boot_ns<=stopped_boot_ns and r.uid==work_uid]
    if not executions or not opened:
        raise ValueError('surviving process, exec or filesystem source lacks post-fault recording')
    return dict(paired_execs_after_signal=len(executions),filesystem_records_after_signal=len(opened),
                workflow_membership_established=False,measurement_complete=False)


def replay_network_survivors(profile: dict, binding: dict, terminal: dict, components: tuple,
                             *, failed_channel: str, killed_context: object, signal_boot_ns: int) -> dict:
    """Replay surviving sources only; the killed prefix has no invented terminal."""
    from src.ambit.slurm_observer_capture import network_configuration, decode_capture_profile, SCHEMA
    from src.ambit.slurm_observer_service import _canonical
    from src.ambit.network_dynamic_runtime import _context_matches
    from src.ambit.network_channel_dynamic_capture import _scope
    from src.ambit.network_channel_capture import _SOCKET_OPERATIONS
    from src.ambit.network_dns_dynamic_capture import build_dynamic_dns_capture
    from src.ambit.network_connect_qualification_capture import build_network_socket_operation_v03_stream
    from src.ambit.schemas.network_sensor_records import NetworkSensorStatus, NetworkSensorContext
    audit_network_failure(terminal,failed_channel)
    profile=decode_capture_profile(_canonical(profile))
    stopped=terminal.get('capture_stopped_boottime_ns')
    if (binding.get('schema_version')!=SCHEMA or terminal.get('schema_version')!=SCHEMA
            or binding.get('network_platform_source')!='live-linux'
            or terminal.get('session_id')!=binding.get('session_id')
            or terminal.get('source_host')!=binding.get('source_host')
            or terminal.get('boot_id')!=binding.get('boot_id')
            or binding.get('capture_cgroup')!=profile['capture_cgroup']
            or type(signal_boot_ns) is not int or type(stopped) is not int
            or not binding['collectors_ready_boottime_ns']<=signal_boot_ns<=stopped):
        raise ValueError('network fault source binding or capture interval disagrees')
    failed_role=NETWORK_CHANNEL_ROLES[failed_channel]
    expected=set(NETWORK_CHANNEL_ROLES.values())-{failed_role}
    if len(components)!=2 or {c.role.value for c in components}!=expected:
        raise ValueError('network survivor role inventory disagrees')
    configuration=network_configuration(profile,binding)
    inverse={role:channel for channel,role in NETWORK_CHANNEL_ROLES.items()}
    contexts=[(failed_channel,killed_context)]+[(inverse[c.role.value],c.context) for c in components]
    pids=[]
    for channel,context in contexts:
        if not isinstance(context,NetworkSensorContext):
            raise ValueError('network fault context type disagrees')
        _context_matches(context,configuration,NETWORK_CHANNEL_ROLES[channel],binding['collectors_ready_boottime_ns'])
        if (context.node_name!=binding['source_host'] or context.boot_id!=binding['boot_id']
                or context.collector_euid!=0 or context.collector_pid!=binding['collector_pids'][channel]
                or context.sensor_instance_id!=binding['network_sensor_instances'][channel]
                or _scope(context)!=_scope(killed_context)):
            raise ValueError('network fault collector identity or scope disagrees')
        pids.append(context.collector_pid)
    if len(set(pids))!=3:
        raise ValueError('network collector roles share a PID')
    verified=[]
    for component in components:
        if component.role.value=='dns':
            capture=build_dynamic_dns_capture(component.context,component.raw_payload,component.terminal_payload)
            status=capture.status; events=capture.events
            if any(r.response_boot_ns>stopped for r in capture.records):
                raise ValueError('surviving DNS source exceeds capture interval')
        else:
            stream=build_network_socket_operation_v03_stream(component.context,component.raw_payload,component.terminal_payload)
            status=stream[-1].status; events=stream[2:-1]
            if any(event.operation not in _SOCKET_OPERATIONS[component.role] for event in events):
                raise ValueError('surviving network source operation disagrees with role')
        if status is not NetworkSensorStatus.STOPPED or any(e.common.boot_ns>stopped for e in events):
            raise ValueError('surviving network source is incomplete or outside capture interval')
        post=sum(e.common.boot_ns>signal_boot_ns for e in events)
        if component.role.value!='dns' and post==0:
            raise ValueError('surviving socket source has no post-fault event')
        verified.append(dict(role=component.role.value,status='clean',events=len(events),post_fault_events=post))
    return dict(network_channel_clean=False,failed_roles=[failed_role],surviving_sources=verified,
                source_semantic_verification='surviving-sources-only',measurement_complete=False,
                full_workflow_qualified=False,dns_activity_qualified=False,workflow_attribution='not-established')


def recorder_diagnostics(capture: Path, *, trusted_uid: int = 0) -> dict:
    """Read bounded closed recorder outcomes without repairing raw evidence."""
    from src.ambit.slurm_observer_capture import _file, ObserverNoticeStorageError
    result = {'sources':{}}
    try:
        result['terminal'] = json.loads(_file(capture / 'terminal.json', trusted_uid, read=True, maximum=65536))
    except (ValueError, OSError, ObserverNoticeStorageError) as error:
        result['diagnostic_error'] = str(error)[:512]
    for channel in ('process','success','filesystem','network-dns','network-connect','network-transfer'):
        report = {}
        directory = capture / channel
        try:
            path = directory / ('collector-terminal.json' if channel == 'filesystem' else 'terminal.json')
            if path.exists() or path.is_symlink():
                report['terminal'] = json.loads(_file(path, trusted_uid, read=True, maximum=65536))
            log = directory / 'collector.stderr'
            if log.exists() or log.is_symlink():
                report['stderr_tail'] = _file(log, trusted_uid, read=True, maximum=65536,
                    allow_empty=True).decode('utf-8', errors='backslashreplace')[-8192:]
        except (ValueError, OSError, ObserverNoticeStorageError) as error:
            report['diagnostic_error'] = str(error)[:512]
        result['sources'][channel] = report
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--id', required=True)
    parser.add_argument('--plugin', type=Path, required=True)
    parser.add_argument('--plugin-sha256', required=True)
    parser.add_argument('--runtime', type=Path, required=True)
    parser.add_argument('--runtime-sha256', required=True)
    parser.add_argument('--slurm-config-uid', required=True, type=int)
    parser.add_argument('--slurm-config-gid', required=True, type=int)
    parser.add_argument('--capture-passive', action='store_true')
    parser.add_argument('--filesystem-bpf', type=Path)
    parser.add_argument('--filesystem-bpf-sha256')
    parser.add_argument('--filesystem-collector',type=Path)
    parser.add_argument('--filesystem-collector-sha256')
    parser.add_argument('--filesystem-failure', action='store_true')
    parser.add_argument('--network-actors', action='store_true')
    parser.add_argument('--dns-actors', action='store_true')
    parser.add_argument('--network-failure-role', choices=tuple(NETWORK_CHANNEL_ROLES))
    parser.add_argument('--network-inputs', type=Path)
    parser.add_argument('--network-inputs-sha256')
    parser.add_argument('--continuous-profile',type=Path)
    parser.add_argument('--continuous-profile-sha256')
    parser.add_argument('--original-plugstack-sha256',default=LEGACY_SHA256)
    args = parser.parse_args()
    continuous=args.continuous_profile is not None
    if continuous != (args.continuous_profile_sha256 is not None):
        raise ValueError('continuous calibration requires both profile and pin')
    if continuous and (not args.capture_passive or args.filesystem_failure or args.network_failure_role
            or any(value is not None for value in (args.filesystem_collector,args.filesystem_collector_sha256,
                args.filesystem_bpf,args.filesystem_bpf_sha256,args.network_inputs,args.network_inputs_sha256))):
        raise ValueError('continuous calibration requires its own clean complete profile without mixed overrides')
    if args.dns_actors and (not args.capture_passive or args.filesystem_failure or args.network_actors or args.network_failure_role):
        raise ValueError('DNS actor controls require separate clean passive capture')
    if args.network_actors and (not args.capture_passive or args.filesystem_failure):
        raise ValueError('network actor controls require clean passive capture, separate from fault controls')
    if args.network_failure_role and (not args.capture_passive or args.filesystem_failure or args.network_actors):
        raise ValueError('network failure requires its own passive control, separate from other fault or actor modes')
    if args.filesystem_failure and not args.capture_passive:
        raise ValueError('filesystem failure control requires passive capture')
    selected_filesystem=(args.filesystem_collector,args.filesystem_collector_sha256,args.filesystem_bpf,args.filesystem_bpf_sha256)
    if any(v is not None for v in selected_filesystem) and (not args.capture_passive or any(v is None for v in selected_filesystem)):
        raise ValueError('passive filesystem override requires both pinned collector and BPF inputs')
    if not continuous and args.capture_passive != (args.network_inputs is not None and args.network_inputs_sha256 is not None):
        raise ValueError('passive capture requires explicit pinned network inputs')
    if (args.network_inputs is not None or args.network_inputs_sha256 is not None) and not args.capture_passive:
        raise ValueError('network candidate requires passive capture')
    if (args.filesystem_bpf is not None or args.filesystem_bpf_sha256 is not None) and not args.capture_passive:
        raise ValueError('filesystem candidate requires passive capture mode')
    if os.geteuid() != 0 or not re.fullmatch(r'obsh-[a-z0-9-]{1,32}', args.id):
        raise ValueError('reviewed root qualification identity required')
    assets = Path('/opt/ambit-slurm-observer') / args.id
    if args.plugin != assets / 'observer.so' or args.runtime != assets / 'receiver.pyz':
        raise ValueError('candidate paths differ from the reviewed deployment')
    host = os.uname().nodename
    if host not in {f'white-lion-node{x}' for x in (4, 5, 6, 7)}:
        raise ValueError('host is outside the reviewed compute set')
    for artifact, pin in ((args.plugin, args.plugin_sha256), (args.runtime, args.runtime_sha256)):
        info = artifact.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_nlink != 1
                or stat.S_IMODE(info.st_mode) != 0o555 or not re.fullmatch('[0-9a-f]{64}', pin)
                or hashlib.sha256(artifact.read_bytes()).hexdigest() != pin):
            raise ValueError('candidate artifact is unsafe or changed')
    sys.path.insert(0, str(args.runtime))
    root = Path('/var/lib/ambit/qualification-evidence') / args.id
    sockets = Path('/run/ambit-observer-q') / args.id
    os.umask(0o077)
    root.mkdir(mode=0o700)
    sockets.mkdir(mode=0o700)
    env = {'PATH': '/usr/bin:/bin', 'LC_ALL': 'C', 'HOME': pwd.getpwnam('user_srishti').pw_dir,
           'USER': 'user_srishti', 'LOGNAME': 'user_srishti'}
    job = None
    current = baseline = None
    stack = Path('/etc/slurm/plugstack.conf')
    service_account = pwd.getpwnam('slurm')
    if (args.slurm_config_uid, args.slurm_config_gid) != (service_account.pw_uid, service_account.pw_gid):
        raise ValueError('reviewed Slurm configuration owner differs from the installed service account')
    trusted_parents = {stack.parent: (args.slurm_config_uid, args.slurm_config_gid, 0o755)}
    result = dict(schema_version='ambit.slurm-observer-native-qualification/v0.1',
                  qualification_id=args.id, verification='failed', host=host, cases=[], hook_loaded_in_slurm=False,
                  full_workflow_qualified=False, kernel_collectors_armed=False,
                  production_observer_independence_qualified=False, scientific_measurement=False,
                  scope='native-single-node-two-rank-shell-and-child-hook-controls')
    result['candidate_sha256'] = {'plugin': args.plugin_sha256, 'runtime': args.runtime_sha256}
    result['original_plugstack_sha256'] = args.original_plugstack_sha256
    result['reviewed_slurm_config_directory'] = {'path': str(stack.parent),
        'uid': args.slurm_config_uid, 'gid': args.slurm_config_gid, 'mode': '0755'}
    passive = None
    passive_profile = None
    passive_binding = None
    passive_profile_pin = None
    passive_quiesced = False
    passive_unit = 'ambit-observer-' + args.id + '.service'
    passive_stop_grace=60
    passive_runtime_max=360
    passive_setup_timeout=40
    kernel_notices = []
    filesystem_witness = None
    witness_descriptors = []
    fault_work = None
    fault_step = None
    fault_receipt = None
    unrelated = None
    unrelated_launch = None
    unrelated_witnesses = []
    network_witnesses = []
    work_command = WORK
    result['passive_capture_requested'] = args.capture_passive
    if args.capture_passive:
        result['scope'] = 'prearmed-process-successful-exec-and-native-slurm-hook-controls'
    if args.filesystem_failure:
        result['scope'] = 'native-filesystem-recorder-failure-independence'
    if args.network_actors:
        result['scope'] = 'native-selected-network-actors-and-same-uid-unrelated-control'
    if args.dns_actors:
        result['scope'] = 'native-selected-dns-actors-and-same-uid-unrelated-control'
    if args.network_failure_role:
        result['scope'] = 'native-owned-network-recorder-failure-independence'
        result['network_failure_role'] = args.network_failure_role

    def command(label, argv, *, user=False, timeout=30):
        save(root / (label + '.request.json'), {'argv': argv, 'as_user': user})
        prefix = ['/usr/sbin/runuser', '-u', 'user_srishti', '--'] if user else []
        with (root / (label + '.stdout')).open('xb') as out, (root / (label + '.stderr')).open('xb') as err:
            try:
                process = subprocess.run(prefix + argv, stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                                         cwd='/', env=env, timeout=timeout)
            except subprocess.TimeoutExpired:
                save(root / (label + '.result.json'), {'outcome': 'unknown-timeout'})
                raise
        save(root / (label + '.result.json'), {'returncode': process.returncode})
        return process.returncode, (root / (label + '.stdout')).read_text(), (root / (label + '.stderr')).read_text()

    # Cooperative qualification lock; never unlink a lock another run may hold.
    lock = os.open('/run/ambit-observer-q/native-hook.lock', os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        info = os.fstat(lock)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_nlink != 1 or info.st_mode & 0o077:
            raise ValueError('unsafe qualification lock')
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        check_stack_ancestry(stack, trusted_parents=trusted_parents)
        baseline=verify_reviewed_baseline(read_stack(stack),args.original_plugstack_sha256)
        current=baseline
        (root / 'plugstack.before').write_bytes(baseline)
        rc, _, _ = command('slurm-version', ['/usr/bin/srun', '--version'])
        if rc:
            raise ValueError('installed Slurm version is unavailable')
        rc, _, _ = command('slurm-configuration', ['/usr/bin/scontrol', 'show', 'config'])
        if rc:
            raise ValueError('installed Slurm configuration is unavailable')
        rc, queue, _ = command('initial-queue', ['/usr/bin/squeue', '--noheader', '--nodelist=' + host, '--format=%i'])
        if rc or queue.strip():
            raise ValueError('node is busy; no configuration change permitted')
        if args.capture_passive:
            # Administrative profile discovery is not workflow identity inference.
            # Read the effective root-installed unit and its pinned profile; keep
            # those exact source bytes in the qualification receipt.
            from src.ambit.slurm_observer_capture import decode_capture_profile, _file, collector_commands, PROFILE
            if continuous:
                passive_profile=load_continuous_calibration_profile(args.continuous_profile,
                    args.continuous_profile_sha256,assets=assets)
                policy=passive_profile['storage']
                if (Path(policy['spool'])!=Path('/var/lib/ambit/storage-qualification')/(args.id+'-spool')
                        or Path(policy['archive'])!=Path('/nfshome')/args.id/host):
                    raise ValueError('continuous qualification requires fresh explicit per-test storage paths')
                if any(os.path.lexists(Path(policy[key])) for key in ('spool','archive')):
                    raise FileExistsError('refusing qualification storage namespace reuse')
                from src.ambit.observer_segment_storage import _private
                _private(Path(policy['archive']).parent,0)
                result['continuous_capture_requested']=True
                result['capture_transport']='segmented-archive'
                result['capture_profile_source_sha256']=args.continuous_profile_sha256
                stop=passive_profile['stop_timeout_seconds']
                passive_stop_grace=(6*(stop+5)+30+6*(stop+policy['worker_stop_seconds']+5)
                    +policy['delivery_grace_seconds']+policy['workers']*(policy['worker_stop_seconds']+5))
                passive_setup_timeout=12*passive_profile['readiness_timeout_seconds']+30
                passive_runtime_max=passive_setup_timeout+passive_profile['maximum_seconds']+passive_stop_grace+30
            else:
                rc, unit, _ = command('installed-launch-unit', ['/usr/bin/systemctl', 'show',
                    'ambit-native-launch-node.service', '--property=ExecStart', '--value'])
                paths = re.findall(r'--sensor-lifecycle-profile (/[^ ;]+)', unit)
                pins = re.findall(r'--sensor-lifecycle-profile-sha256 ([0-9a-f]{64})(?:[ ;]|$)', unit)
                if rc or len(paths) != 1 or len(pins) != 1:
                    raise ValueError('installed native collector profile is ambiguous')
                source_bytes = _file(Path(paths[0]), 0, maximum=65536, read=True)
                if hashlib.sha256(source_bytes).hexdigest() != pins[0]:
                    raise ValueError('installed native collector profile pin disagrees')
                source_profile = json.loads(source_bytes)
                if source_profile.get('schema_version') != 'ambit.production-native-sensor-profile/v0.3':
                    raise ValueError('installed native collector profile schema is unsupported')
                with (root / 'installed-sensor-profile.json').open('xb') as target:
                    target.write(source_bytes)
                passive_profile = dict(schema_version=PROFILE,
                    cluster_name='white-lion', capture_cgroup='/sys/fs/cgroup', maximum_seconds=360,
                    maximum_output_bytes=67108864, readiness_timeout_seconds=15, stop_timeout_seconds=15)
                for role in ('process_collector', 'process_bpf', 'successful_exec_collector',
                             'successful_exec_bpf', 'filesystem_collector', 'filesystem_bpf', 'cgroup_probe'):
                    passive_profile[role] = source_profile[role]
                    passive_profile[role + '_sha256'] = _file(Path(source_profile[role]), 0)
                passive_profile, candidate_receipt = bind_filesystem_pair_candidate(passive_profile,
                    candidate=args.filesystem_bpf, pin=args.filesystem_bpf_sha256,
                    collector=args.filesystem_collector,collector_pin=args.filesystem_collector_sha256,assets=assets)
                if candidate_receipt is not None:
                    save(root / 'filesystem-candidate.json', candidate_receipt)
                if (args.network_inputs != assets / 'network-inputs.json'
                        or not re.fullmatch('[0-9a-f]{64}', args.network_inputs_sha256)
                        or _file(args.network_inputs, 0) != args.network_inputs_sha256):
                    raise ValueError('native network input binding disagrees')
                network_inputs = json.loads(_file(args.network_inputs, 0, maximum=65536, read=True))
                passive_profile = bind_network_candidates(passive_profile, network_inputs, assets=assets)
                save(root / 'network-candidates.json', {'inputs':network_inputs, 'sha256':args.network_inputs_sha256,
                                                     'installed_profile_changed':False})
            if args.dns_actors and passive_profile['dns_server_port']<1024:
                raise ValueError('DNS engineering control requires an explicit unprivileged test port')
            payload = (json.dumps(passive_profile, sort_keys=True, separators=(',', ':')) + '\n').encode()
            decode_capture_profile(payload)
            profile_path = root / 'capture-profile.json'
            with profile_path.open('xb') as target:
                target.write(payload)
            profile_path.chmod(0o400)
            passive_profile_pin = hashlib.sha256(payload).hexdigest()
            space = os.statvfs(root)
            headroom=(passive_profile['storage']['minimum_free_bytes']+268435456 if continuous else
                      2*passive_profile['maximum_output_bytes']+268435456)
            if space.f_bavail * space.f_frsize < headroom:
                raise ValueError('insufficient local capture storage headroom')
            filesystem_witness = {}
            for kind, mode in (('allowed', 0o444), ('denied', 0o400)):
                path = assets / ('filesystem-' + kind)
                descriptor = os.open(path, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
                witness_descriptors.append(descriptor)  # Hold objects through native replay.
                content = b'AMBIT bounded filesystem observation control\n'
                if os.write(descriptor, content) != len(content):
                    raise ValueError('short filesystem witness write')
                os.fchmod(descriptor, mode)
                os.fsync(descriptor)
                info = os.fstat(descriptor)
                filesystem_witness[kind] = {'path': str(path), 'device_major': os.major(info.st_dev),
                    'device_minor': os.minor(info.st_dev), 'inode': info.st_ino,
                    'sha256': hashlib.sha256(content).hexdigest()}
            missing = assets / 'filesystem-missing'
            if missing.exists() or missing.is_symlink():
                raise ValueError('missing-file control unexpectedly exists')
            filesystem_witness['missing'] = {'path': str(missing)}
            save(root / 'filesystem-witness.json', filesystem_witness)
            # This is the explicitly declared engineering test program, not a
            # transformation of an ordinary measured workflow's launch chain.
            work_command = (WORK + '; true < ' + filesystem_witness['allowed']['path'] + ' || exit 43'
                + '; if true < ' + filesystem_witness['denied']['path'] + '; then exit 41; fi'
                + '; if true < ' + filesystem_witness['missing']['path'] + '; then exit 42; fi')
            if args.network_actors or args.network_failure_role:
                worker = assets / 'network-worker.py'
                stage_network_worker(worker)
                save(root / 'network-worker-source.json',dict(path=str(worker),
                    sha256=hashlib.sha256(NETWORK_WORKER.encode()).hexdigest()))
                if args.network_actors:
                    work_command += '; exec /usr/bin/python3.10 -I -S ' + shlex.quote(str(worker))
            if args.dns_actors:
                worker=assets / 'dns-worker.py'
                stage_dns_worker(worker)
                save(root / 'dns-worker-source.json',dict(path=str(worker),
                    sha256=hashlib.sha256(DNS_WORKER.encode()).hexdigest()))
                work_command+='; exec /usr/bin/python3.10 -I -S '+shlex.quote(str(worker))+' '+str(passive_profile['dns_server_port'])
            save(root / 'capture-admission.json', {'installed_profile': None if continuous else paths[0],
                'installed_profile_sha256': None if continuous else pins[0],
                'candidate_profile':str(args.continuous_profile) if continuous else None,
                'candidate_profile_sha256':args.continuous_profile_sha256 if continuous else None,
                'profile_sha256': hashlib.sha256(payload).hexdigest(),
                'capture_scope': 'existing-whole-node-cgroup-subtree',
                'systemd_run_sha256': _file(Path('/usr/bin/systemd-run'), 0),
                'systemctl_sha256': _file(Path('/usr/bin/systemctl'), 0),
                'workflow_attribution': 'not-established'})
            rc, _, _ = command('capture-scope-probe', [passive_profile['cgroup_probe'], '--cgroup',
                                                      passive_profile['capture_cgroup']])
            if rc:
                raise ValueError('native capture scope probe failed before allocation')
            rc, state, _ = command('observer-unit-before', ['/usr/bin/systemctl', 'show', passive_unit,
                '--property=LoadState', '--value'])
            if rc < 0 or state.strip() != 'not-found':
                raise ValueError('refusing reuse of an existing observer unit')
            passive_command = ['/usr/bin/systemd-run', '--quiet', '--wait', '--pipe',
                '--unit=' + passive_unit, '--property=Type=exec', '--property=User=root',
                '--property=KillMode=mixed', '--property=SendSIGKILL=yes', '--property=Restart=no',
                '--property=RuntimeMaxSec='+str(passive_runtime_max),
                '--property=TimeoutStopSec='+str(passive_stop_grace), '--working-directory=/',
                '/usr/bin/python3.10', '-I', '-S', '-c',
                        'import runpy,sys; sys.path.insert(0,sys.argv.pop(1)); '
                        'runpy.run_module("src.ambit.slurm_observer_capture",run_name="__main__")',
                        str(args.runtime), '--profile', str(profile_path), '--profile-sha256',
                        passive_profile_pin, '--session-id', args.id + '-capture',
                        '--output', str(root / 'passive')]
            save(root / 'passive.request.json', {'argv': passive_command})
            with (root / 'passive.stdout').open('xb') as out, (root / 'passive.stderr').open('xb') as err:
                passive = subprocess.Popen(passive_command,
                        stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                        env=env, cwd='/')
            def capture_ready():
                for line in (root / 'passive.stdout').read_text().splitlines():
                    try:
                        if json.loads(line).get('status') == 'capture-ready':
                            return True
                    except (ValueError, AttributeError):
                        pass
                return passive.poll() is not None
            wait_for(capture_ready, timeout=passive_setup_timeout)
            if passive.poll() is not None:
                raise ValueError('native passive collector session was not ready before allocation')
            rc, properties, _ = command('observer-unit-started', ['/usr/bin/systemctl', 'show', passive_unit,
                '--property=ExecStart', '--property=User', '--property=MainPID',
                '--property=KillMode', '--property=ControlGroup'])
            if rc:
                raise ValueError('native observer unit ownership is unavailable')
            check_owned_capture_unit(properties, runtime=args.runtime, profile=profile_path, pin=passive_profile_pin)
            result['observer_unit'] = passive_unit
            passive_binding = json.loads((root / 'passive/binding.json').read_bytes())
            ready_witness = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
            if passive_binding['collectors_ready_boottime_ns'] > ready_witness:
                raise ValueError('native collector readiness clock disagrees')
            save(root / 'preallocation-capture-ready.json', {'witness_boottime_ns': ready_witness,
                'capture_binding': passive_binding, 'allocation_requested': False})
            result['kernel_collectors_armed'] = True
        rc, out, err = command('allocation', ['/usr/bin/salloc', '--no-shell', '--exclusive', '--immediate=10',
            '--nodes=1', '--ntasks=2', '--nodelist=' + host, '--partition=batch', '--time=00:05:00',
            '--job-name=' + args.id], user=True)
        granted = re.findall(r'Granted job allocation ([1-9][0-9]*)', out + '\n' + err)
        if rc or len(granted) != 1:
            raise ValueError('allocation response uncertain; never resubmit this ID; inspect retained receipt')
        job = int(granted[0])
        result['job_id'] = job
        rc, identity, _ = command('allocation-identity', ['/usr/bin/scontrol', 'show', 'job', str(job), '--oneliner'])
        fields = dict(re.findall(r'(\w+)=([^\s]+)', identity))
        if rc or fields.get('JobId') != str(job) or fields.get('NodeList') != host or fields.get('JobName') != args.id or fields.get('UserId') != f'user_srishti({pwd.getpwnam("user_srishti").pw_uid})' or fields.get('JobState') != 'RUNNING':
            job = None  # Do not cancel an unverified identity.
            raise ValueError('allocation ownership or placement disagrees')
        rc, queue, _ = command('exclusive-queue', ['/usr/bin/squeue', '--noheader', '--nodelist=' + host, '--format=%i'])
        if rc or queue.split() != [str(job)]:
            raise ValueError('node is not exclusively occupied by this control allocation')
        boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
        for case in ('baseline', 'healthy', 'missing', 'paused', 'crashed', 'budget-exhausted'):
            endpoint_root = sockets / case
            endpoint_root.mkdir(mode=0o700)
            endpoint = endpoint_root / 's'
            candidate = (f'optional {args.plugin} notice-socket={endpoint}\n'.encode()
                         if case != 'baseline' else b'# AMBIT observer qualification baseline: no observer hook\n')
            replace_stack(stack, current, candidate, trusted_parents=trusted_parents)
            current = candidate
            receiver = None
            capture = root / case
            try:
                if case not in ('baseline', 'missing'):
                    with (root / (case + '.receiver.stdout')).open('xb') as out, (root / (case + '.receiver.stderr')).open('xb') as err:
                        receiver = subprocess.Popen(['/usr/bin/python3.10', '-I', '-S', str(args.runtime),
                            '--socket', str(endpoint), '--output', str(capture), '--maximum-seconds', '90',
                            '--maximum-bytes', '1' if case == 'budget-exhausted' else '1048576'],
                            stdout=out, stderr=err, stdin=subprocess.DEVNULL, cwd='/', env=env)
                    wait_for(lambda: endpoint.exists() or receiver.poll() is not None)
                    if receiver.poll() is not None:
                        raise ValueError('receiver failed before the fault control')
                    if case == 'paused':
                        receiver.send_signal(signal.SIGSTOP)
                        wait_for(lambda: re.search(r'^State:\s+T', Path(f'/proc/{receiver.pid}/status').read_text(), re.M))
                    if case == 'crashed':
                        receiver.kill()
                        if receiver.wait(timeout=5) != -signal.SIGKILL:
                            raise ValueError('receiver crash was not established')
                if (args.network_actors or args.dns_actors) and case == 'healthy':
                    account=pwd.getpwnam('user_srishti')
                    argv=(['/usr/bin/python3.10','-I','-S',str(worker),str(passive_profile['dns_server_port']),'127.0.0.4']
                          if args.dns_actors else ['/usr/bin/python3.10','-I','-S',str(worker),'unrelated'])
                    before=time.clock_gettime_ns(time.CLOCK_BOOTTIME)
                    with (root / 'unrelated-network.stdout').open('xb') as out, (root / 'unrelated-network.stderr').open('xb') as err:
                        unrelated=subprocess.Popen(argv,stdin=subprocess.DEVNULL,stdout=out,stderr=err,
                            cwd='/',env=env,user=account.pw_uid,group=account.pw_gid,
                            extra_groups=os.getgrouplist(account.pw_name,account.pw_gid))
                    unrelated_launch=dict(pid=unrelated.pid,parent_pid=os.getpid(),uid=account.pw_uid,
                                          before_boot_ns=before,argv=argv)
                    save(root / 'unrelated-network.request.json',unrelated_launch)
                rc, output, work_error = command(case, ['/usr/bin/srun', '--jobid=' + str(job), '--nodes=1',
                    '--ntasks=2', '--mpi=none', '--time=00:00:30', '--chdir=/',
                    '/bin/sh', '-c', work_command], user=True, timeout=45)
                if rc:
                    result['work_failure']=dict(case=case,returncode=rc,
                        stdout_tail=output[-4096:],stderr_tail=work_error[-4096:])
                    raise ValueError('native work failed; observer continuation not qualified')
                try:
                    rows = check_work(output, job, host, network_actors=args.network_actors,dns_actors=args.dns_actors)
                except ValueError:
                    result['work_validation_failure']=dict(case=case,returncode=rc,
                        stdout_tail=output[-4096:],stderr_tail=work_error[-4096:])
                    raise
                if args.network_actors and case in ('healthy','paused'):
                    seen=read_network_witnesses(output)
                    if len(seen)!=2:
                        raise ValueError('two distinct network control rank witnesses required')
                    network_witnesses.extend(seen)
                if args.dns_actors and case in ('healthy','paused'):
                    seen=read_dns_witnesses(output)
                    if len(seen)!=2:
                        raise ValueError('two distinct DNS control rank witnesses required')
                    network_witnesses.extend(seen)
                if (args.network_actors or args.dns_actors) and case == 'healthy':
                    if unrelated.wait(timeout=10)!=0:
                        raise ValueError('unrelated same-UID network work failed')
                    unrelated_launch['after_boot_ns']=time.clock_gettime_ns(time.CLOCK_BOOTTIME)
                    unrelated_witnesses=(read_dns_witnesses((root / 'unrelated-network.stdout').read_text()) if args.dns_actors else
                        read_network_witnesses((root / 'unrelated-network.stdout').read_text(),repeated=True))
                    if len(unrelated_witnesses)!=(1 if args.dns_actors else NETWORK_BACKGROUND_ROUNDS) or any(r['pid']!=unrelated.pid for r in unrelated_witnesses):
                        raise ValueError('unrelated direct child witness inventory disagrees')
                    save(root / 'unrelated-network.result.json',dict(unrelated_launch,returncode=0,
                         rounds=1 if args.dns_actors else NETWORK_BACKGROUND_ROUNDS,
                         interval_seconds=0 if args.dns_actors else NETWORK_BACKGROUND_INTERVAL_SECONDS,
                         witnesses=unrelated_witnesses))
                entry_count = None
                if receiver is not None and case != 'crashed':
                    if case == 'paused':
                        # The work already completed before resuming this receiver.
                        receiver.send_signal(signal.SIGCONT)
                    if case in ('healthy', 'paused'):
                        def entries_arrived():
                            path = capture / 'notices.jsonl.partial'
                            try:
                                records = [json.loads(line) for line in path.read_text().splitlines()]
                                return sum(r['notice']['action'] == 'rank-entry' for r in records) >= 2
                            except (FileNotFoundError, json.JSONDecodeError):
                                return False
                        wait_for(entries_arrived)
                        receiver.terminate()
                    observer_rc = receiver.wait(timeout=10)
                    terminal = json.loads((capture / 'terminal.json').read_text())
                    if case == 'budget-exhausted':
                        if observer_rc != 65 or terminal.get('raw_journal_finalized') is not False or terminal.get('stop_reason') != 'storage-failed':
                            raise ValueError('observer storage fault was not established')
                    else:
                        if observer_rc != 0:
                            raise ValueError('healthy receiver failed')
                        records = [json.loads(line) for line in (capture / 'notices.jsonl').read_text().splitlines()]
                        entry_count = audit_entries(records, rows, host, boot, job=job,
                                                    expected_arguments=('/bin/sh', '-c', work_command))
                        kernel_notices.extend(r for r in records if r['notice']['action'] == 'rank-entry')
                        result['hook_loaded_in_slurm'] = True
                elif case == 'crashed':
                    if (capture / 'terminal.json').exists() or (capture / 'SHA256SUMS').exists():
                        raise ValueError('crashed observer incorrectly published a clean terminal')
                result['cases'].append({'case': case, 'work_returncode': rc, 'rank_entries_audited': entry_count,
                                        'step_id': next(iter(rows))[0], 'verification': 'pass'})
                save(root / (case + '.qualification.json'), result['cases'][-1])
            finally:
                if receiver is not None and receiver.poll() is None:
                    receiver.send_signal(signal.SIGCONT)
                    receiver.terminate()
                    try:
                        receiver.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        receiver.kill()
                        receiver.wait(timeout=5)
        if args.filesystem_failure or args.network_failure_role:
            # A fixed-duration engineering subject, not a pause inserted into a
            # measured workflow. It progresses independently of recorder state.
            fault_channel='filesystem' if args.filesystem_failure else args.network_failure_role
            fault_label='filesystem-fault' if args.filesystem_failure else 'network-fault'
            marker='AMBIT_FS_' if args.filesystem_failure else 'AMBIT_NET_'
            if args.filesystem_failure:
                body = ('printf "AMBIT_FS_STARTED|%s|%s|%s\\n" "$SLURM_JOB_ID" "$SLURM_STEP_ID" "$SLURM_PROCID"; '
                    '/bin/sleep 10; true < ' + filesystem_witness['allowed']['path'] + ' || exit 43; '
                    'printf "AMBIT_FS_FINISHED|%s|%s|%s\\n" "$SLURM_JOB_ID" "$SLURM_STEP_ID" "$SLURM_PROCID"')
            else:
                body='exec /usr/bin/python3.10 -I -S '+shlex.quote(str(worker))+' fault-work'
            argv = ['/usr/sbin/runuser', '-u', 'user_srishti', '--', '/usr/bin/srun', '--jobid=' + str(job),
                '--nodes=1', '--ntasks=2', '--mpi=none', '--time=00:00:30', '--chdir=/', '/bin/sh', '-c', body]
            save(root / (fault_label+'-work.request.json'), {'argv':argv})
            def markers(label):
                return {(int(step), int(rank)) for step, rank in re.findall(
                    '^'+marker+label+r'\|'+str(job)+r'\|([0-9]+)\|([01])$',
                    (root / (fault_label+'-work.stdout')).read_text(), re.MULTILINE)}
            with (root / (fault_label+'-work.stdout')).open('xb') as out, (root / (fault_label+'-work.stderr')).open('xb') as err:
                fault_work = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=out, stderr=err, env=env, cwd='/')
                wait_for(lambda: len(markers('STARTED')) == 2 or fault_work.poll() is not None, timeout=10)
                started_rows = markers('STARTED')
                if (fault_work.poll() is not None or len(started_rows) != 2
                        or {rank for _,rank in started_rows} != {0,1}
                        or len({step for step,_ in started_rows}) != 1 or passive.poll() is not None):
                    raise ValueError('recorder fault requires independently running two-rank work')
                fault_step = next(iter(started_rows))[0]
                rc, properties, _ = command('observer-unit-before-'+fault_label, ['/usr/bin/systemctl', 'show', passive_unit,
                    '--property=ExecStart', '--property=User', '--property=KillMode', '--property=MainPID'])
                if rc:
                    raise ValueError('observer fault ownership unavailable')
                check_owned_capture_unit(properties, runtime=args.runtime, profile=root / 'capture-profile.json', pin=passive_profile_pin)
                owner_pid = int(dict(line.split('=',1) for line in properties.splitlines() if '=' in line)['MainPID'])
                if fault_work.poll() is not None or markers('FINISHED'):
                    raise ValueError('work already completed before recorder fault')
                receipt = kill_owned_collector(passive_binding['collector_pids'][fault_channel], owner_pid=owner_pid,
                    expected_prefix=collector_commands(passive_profile, passive_binding, root / 'passive', 3)[fault_channel][:-1])
                receipt.update(work_running_before_signal=True, signal_boottime_ns=time.clock_gettime_ns(time.CLOCK_BOOTTIME),
                    work_step=fault_step,role=fault_channel)
                fault_receipt=receipt
                save(root / (fault_label+'-injection.json'), receipt)
                work_code = fault_work.wait(timeout=35)
            finished=time.clock_gettime_ns(time.CLOCK_BOOTTIME)
            save(root / (fault_label+'-work.result.json'), {'returncode':work_code, 'finished_boottime_ns':finished})
            if work_code != 0 or markers('FINISHED') != started_rows:
                raise ValueError('independent work did not finish normally after recorder failure')
            result['filesystem_failure_work' if args.filesystem_failure else 'network_failure_work'] = {
                'step_id':fault_step,'ranks_finished':2,'returncode':work_code,
                'finished_after_signal':finished>receipt['signal_boottime_ns']}
        rc, _, _ = command('declared-work-failure', ['/usr/bin/srun', '--jobid=' + str(job), '--nodes=1',
            '--ntasks=2', '--mpi=none', '--time=00:00:30', '--chdir=/', '/bin/sh', '-c', 'exit 7'], user=True, timeout=45)
        if rc != 7:
            raise ValueError('declared native failure was not preserved')
        result['declared_work_failure_returncode'] = rc
        successful_steps = {case['step_id'] for case in result['cases']}
        if len(successful_steps) != 6:
            raise ValueError('native control step identities were reused')
        if fault_step is not None:
            if fault_step in successful_steps:
                raise ValueError('recorder fault work reused a step identity')
            successful_steps.add(fault_step)
        for attempt in range(1, 11):
            rc, output, _ = command('accounting-' + str(attempt), ['/usr/bin/sacct', '--noheader',
                '--parsable2', '--jobs=' + str(job), '--format=JobIDRaw,State%30,ExitCode,NodeList%100,NTasks'])
            try:
                if rc:
                    raise ValueError('scheduler accounting command failed')
                result['scheduler_accounting'] = audit_accounting(output, job, host, successful_steps)
                break
            except ValueError:
                if attempt == 10:
                    raise
                time.sleep(1)
        result['verification'] = 'pass'
    except Exception as error:
        result['error'] = f'{type(error).__name__}: {error}'
    finally:
        if unrelated is not None and unrelated.poll() is None:
            # This exact direct child belongs to the administrative control.
            # Never terminate an inferred PID, Slurm rank or collector here.
            try:
                unrelated.kill()
                unrelated.wait(timeout=5)
            except Exception as error:
                result['verification']='failed'
                result['unrelated_cleanup_error']=f'{type(error).__name__}: {error}'
        try:
            if baseline is not None and current is not None and current != baseline:
                replace_stack(stack, current, baseline, trusted_parents=trusted_parents)
            result['plugstack_restored'] = baseline is not None and read_stack(stack) == baseline
        except Exception as error:
            result['verification'] = 'failed'
            result['rollback_error'] = str(error)
        if job is not None:
            try:
                rc, _, _ = command('explicit-harness-cancel', ['/usr/bin/scancel', str(job)], user=True)
                if rc:
                    raise ValueError('owned allocation cancellation failed')
                for attempt in range(1, 11):
                    rc, output, _ = command('cancellation-queue-' + str(attempt), ['/usr/bin/squeue',
                        '--noheader', '--nodelist=' + host, '--format=%i'])
                    if rc == 0 and str(job) not in output.split():
                        break
                    if attempt == 10:
                        raise ValueError('owned allocation disappearance was not confirmed')
                    time.sleep(1)
                result['explicit_harness_cancellation_confirmed'] = True
            except Exception as error:
                result['verification'] = 'failed'
                result['cancellation_error'] = str(error)
        if fault_work is not None:
            try:
                fault_work.wait(timeout=10)
            except subprocess.TimeoutExpired:
                result['verification'] = 'failed'
                result['fault_work_cleanup_error'] = 'Slurm client remains after owned allocation cleanup'
            if fault_work.poll() is not None:
                try:
                    result['fault_work_diagnostics']={name:(root / (fault_label+'-work.'+name)).read_text()[-4096:]
                                                      for name in ('stdout','stderr')}
                except (OSError,UnicodeError) as error:
                    result['fault_work_diagnostics']={'diagnostic_error':f'{type(error).__name__}: {error}'}
        if passive is not None:
            # The subject controls and explicit allocation cleanup have already
            # finished. Only the observer is stopped/finalized here.
            try:
                rc, properties, _ = command('observer-unit-final', ['/usr/bin/systemctl', 'show', passive_unit,
                    '--property=ExecStart', '--property=User', '--property=KillMode', '--property=LoadState'])
                if 'LoadState=not-found' not in properties:
                    if rc:
                        raise ValueError('owned observer unit cleanup identity unavailable')
                    check_owned_capture_unit(properties, runtime=args.runtime,
                        profile=root / 'capture-profile.json', pin=passive_profile_pin)
                    rc, _, _ = command('observer-unit-stop', ['/usr/bin/systemctl', 'stop', passive_unit], timeout=passive_stop_grace+15)
                    if rc:
                        raise ValueError('owned observer unit shutdown failed')
                passive_quiesced = True
                try:
                    passive_code = passive.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    # This is the systemd-run client, not the service owner or a
                    # workload. The bounded service remains owned by systemd.
                    passive.kill()
                    passive.wait(timeout=5)
                    raise ValueError('owned observer service waiter did not finish')
                result['passive_capture_exit_code'] = passive_code
                if passive_code != (65 if args.filesystem_failure or args.network_failure_role else 0):
                    raise ValueError('native passive capture failed; inspect its retained terminal and stderr')
                native_root=root/'passive'
                if continuous:
                    from src.ambit.observer_capture_replay import materialize_capture
                    from src.ambit.observer_segment_storage import FilesystemArchive
                    capture_pin=_file(native_root/'SHA256SUMS',0)
                    replay=materialize_capture(native_root,FilesystemArchive(Path(passive_profile['storage']['archive']),create=False),
                        root/'archived-native-replay',expected_manifest_sha256=capture_pin)
                    native_root=root/'archived-native-replay'
                    inputs=load_archived_calibration_inputs(native_root,
                        replay_pin=_file(native_root/'SHA256SUMS',0),capture_pin=capture_pin,
                        health_output=root/'archived-source-health.json')
                    if inputs['profile']!=passive_profile or inputs['binding']!=passive_binding:
                        raise ValueError('archived calibration profile or native producer binding changed')
                    result['archived_capture_replay']=replay
                    result['archived_source_health']=inputs['source_health']
                else:
                    verify_capture_files(native_root, filesystem_terminal_required=not args.filesystem_failure,
                                         failed_network_channel=args.network_failure_role)
                def native_bytes(name):
                    return inputs['payloads'][name] if continuous else (native_root/name).read_bytes()
                from src.ambit.storage.jsonl_process_sensor_records import decode_process_sensor_stream
                from src.ambit.storage.json_trusted_successful_exec import decode_trusted_successful_exec_stream
                terminal = json.loads((root / 'passive/terminal.json').read_bytes())
                from src.ambit.slurm_observer_capture import replay_network_capture,_replay_network_sources,CONTINUOUS_SCHEMA
                from src.ambit.network_channel_dynamic_capture import DynamicNetworkComponent
                from src.ambit.network_channel_capture import NetworkChannelComponentRole
                from src.ambit.storage.jsonl_network_sensor_records import decode_network_sensor_record
                network_sources = tuple(DynamicNetworkComponent(NetworkChannelComponentRole(role),
                    decode_network_sensor_record(native_bytes(channel+'/context.jsonl')),
                    native_bytes(channel+'/events.raw'),native_bytes(channel+'/terminal.json'))
                    for channel, role in (('network-dns','dns'), ('network-connect','socket-connect-shutdown'),
                                          ('network-transfer','socket-lifecycle-transfer'))
                    if channel!=args.network_failure_role)
                if args.network_failure_role:
                    result['native_network_audit']=replay_network_survivors(passive_profile,passive_binding,terminal,
                        network_sources,failed_channel=args.network_failure_role,
                        killed_context=decode_network_sensor_record((root / 'passive' / args.network_failure_role / 'context.jsonl').read_bytes()),
                        signal_boot_ns=fault_receipt['signal_boottime_ns'])
                else:
                    result['native_network_audit'] = (_replay_network_sources(passive_profile,passive_binding,terminal,
                        network_sources,session_schema=CONTINUOUS_SCHEMA) if continuous else
                        replay_network_capture(passive_profile, passive_binding, terminal, network_sources))
                    if not result['native_network_audit']['network_channel_clean']:
                        raise ValueError('native network recording is incomplete; retain source loss counters')
                if args.filesystem_failure:
                    audit_filesystem_failure(terminal)
                elif args.network_failure_role:
                    audit_network_failure(terminal,args.network_failure_role)
                elif not terminal['capture_lifecycle_complete'] or terminal['budget_exceeded']:
                    raise ValueError('native passive lifecycle was incomplete')
                if job is None or len(kernel_notices) != 4:
                    raise ValueError('native control notice inventory is incomplete')
                process = inputs['process'] if continuous else decode_process_sensor_stream((native_root/'process/events.jsonl').read_bytes())
                success = inputs['success'] if continuous else decode_trusted_successful_exec_stream((native_root/'success/events.jsonl').read_bytes())
                result['native_kernel_audit'] = audit_kernel_capture(passive_profile, passive_binding,
                    process, success, kernel_notices, job=job)
                if args.network_actors or args.network_failure_role:
                    if _file(worker,0)!=hashlib.sha256(NETWORK_WORKER.encode()).hexdigest():
                        raise ValueError('network worker source changed')
                if args.dns_actors:
                    if _file(worker,0)!=hashlib.sha256(DNS_WORKER.encode()).hexdigest():
                        raise ValueError('DNS worker source changed')
                    from src.ambit.network_dns_dynamic_capture import build_dynamic_dns_capture
                    dns_source=next(c for c in network_sources if c.role.value=='dns')
                    other=audit_unrelated_network_process(process,success,binding=passive_binding,launched=unrelated_launch)
                    result['native_dns_actor_audit']=audit_dns_controls(
                        build_dynamic_dns_capture(dns_source.context,dns_source.raw_payload,dns_source.terminal_payload),
                        subjects=result['native_kernel_audit']['subjects'],witnesses=network_witnesses,
                        unrelated_subject=other,unrelated_witnesses=unrelated_witnesses)
                    save(root / 'dns-actor-control.json',dict(result['native_dns_actor_audit'],witnesses=network_witnesses))
                if args.network_actors:
                    other=audit_unrelated_network_process(process,success,binding=passive_binding,launched=unrelated_launch)
                    result['native_network_actor_audit'] = audit_network_controls(
                        {role:native_bytes(channel+'/events.raw')
                         for role,channel in (('socket-connect-shutdown','network-connect'),
                                              ('socket-lifecycle-transfer','network-transfer'))},
                        subjects=result['native_kernel_audit']['subjects'],witnesses=network_witnesses,
                        unrelated_subject=other,unrelated_witnesses=unrelated_witnesses)
                    save(root / 'network-actor-control.json',dict(result['native_network_actor_audit'],
                         witnesses=network_witnesses,unrelated_subject=other))
                for kind, descriptor in zip(('allowed', 'denied'), witness_descriptors):
                    expected = filesystem_witness[kind]
                    info = os.fstat(descriptor)
                    named = Path(expected['path']).lstat()
                    if ((info.st_dev, info.st_ino) != (named.st_dev, named.st_ino)
                            or (os.major(info.st_dev), os.minor(info.st_dev), info.st_ino) !=
                                (expected['device_major'], expected['device_minor'], expected['inode'])
                            or _file(Path(expected['path']), 0) != expected['sha256']):
                        raise ValueError('held filesystem witness identity changed')
                if args.filesystem_failure:
                    if (root / 'passive/filesystem/collector-terminal.json').exists():
                        raise ValueError('killed filesystem recorder unexpectedly published a terminal')
                    raw_size = (root / 'passive/filesystem/filesystem.raw').stat().st_size
                    if raw_size == 0 or 'filesystem_failure_work' not in result:
                        raise ValueError('filesystem failure has no retained prefix or work completion')
                    result['filesystem_failure_qualified'] = result['verification'] == 'pass'
                    result['filesystem_raw_prefix_bytes'] = raw_size
                    result['filesystem_source_complete'] = False
                    result['passive_prearming_qualified'] = False
                else:
                    result['native_filesystem_audit'] = audit_filesystem_capture(passive_profile, passive_binding,
                        native_bytes('filesystem/context.jsonl'),native_bytes('filesystem/filesystem.raw'),
                        native_bytes('filesystem/collector-terminal.json'),
                        result['native_kernel_audit'], filesystem_witness)
                    result['passive_prearming_qualified'] = not args.network_failure_role and result['verification'] == 'pass'
                    if args.network_failure_role:
                        prefix=(root / 'passive' / args.network_failure_role / 'events.raw').stat().st_size
                        if args.network_failure_role!='network-dns' and prefix==0:
                            raise ValueError('killed socket recorder has no retained raw prefix')
                        if not result.get('network_failure_work',{}).get('finished_after_signal'):
                            raise ValueError('network fault lacks independently completed post-signal work')
                        result['post_fault_recording']=audit_post_fault_recording(process,success,
                            (root / 'passive/filesystem/filesystem.raw').read_bytes(),binding=passive_binding,
                            signal_boot_ns=fault_receipt['signal_boottime_ns'],
                            stopped_boot_ns=terminal['capture_stopped_boottime_ns'],
                            work_uid=pwd.getpwnam('user_srishti').pw_uid)
                        result['network_failure_qualified']=result['verification']=='pass'
                        result['network_failed_source_complete']=False
                        result['network_raw_prefix_bytes']=prefix
            except Exception as error:
                result['verification'] = 'failed'
                result['passive_capture_error'] = f'{type(error).__name__}: {error}'
            result['passive_observer_cleanup_confirmed'] = passive_quiesced
            if passive_quiesced:
                result['recorder_diagnostics'] = recorder_diagnostics(root / 'passive')
        result['control_outputs_quiesced']=(passive is None or passive_quiesced) and all(
            child is None or child.poll() is not None for child in (fault_work,unrelated))
        if not result['control_outputs_quiesced']:
            result['verification']='failed'
        save(root / 'qualification.json', result)
        # Never chmod/hash an observer's raw files while its ownership/stop is
        # unconfirmed. Missing publication remains an explicit failed boundary.
        if result['control_outputs_quiesced']:
            seal_controls(root)
        for descriptor in witness_descriptors:
            os.close(descriptor)
        os.close(lock)
    print(json.dumps(result, sort_keys=True))
    return 0 if result['verification'] == 'pass' else 65


if __name__ == '__main__':
    raise SystemExit(main())
