"""Authenticated Hermes boundary datagrams and the operator journal reader."""
from __future__ import annotations

from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import select
import socket
import stat
import struct
import threading
import time

MAX_PACKET = 8192
CREDENTIALS = struct.Struct('3i')
RUNTIME = Path('/nfshome/ambit-site-runtime/hermes/source/.venv/bin/python')
RUNTIME_SHA256 = 'b9128fe43e6c043b07e58f05d71c404a34095d04c4219d573bdede3225df37fc'
STORE = Path('/var/lib/ambit-call-boundaries')
FD_ENV = 'AMBIT_OPERATOR_CALL_FD'


def argument_digest(args: dict) -> str:
    return hashlib.sha256(json.dumps(args, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


class BoundarySender:
    """One nonblocking datagram per event. Sequence gaps invalidate the stream."""
    def __init__(self, endpoint: socket.socket):
        self.socket = endpoint
        self.socket.set_inheritable(False)
        self.sequence = 0
        self.lock = threading.Lock()

    def send(self, payload: dict) -> None:
        with self.lock:
            self.sequence += 1
            packet = json.dumps(dict(payload, seq=self.sequence), separators=(',', ':')).encode()
            if len(packet) <= MAX_PACKET:
                try:
                    self.socket.send(packet, socket.MSG_DONTWAIT)
                except OSError:
                    pass

    def finish(self) -> None:
        # Only shutdown waits for the receiver, so it can check /proc/PID/exe
        # on the last datagram before the enrolled process exits.
        try:
            self.send(dict(kind='finish'))
            self.socket.settimeout(1)
            self.socket.recv(1)
        except OSError:
            pass
        finally:
            self.socket.close()

    def event(self, row: dict) -> None:
        kind = row['event']
        base = dict(kind=kind, call=row.get('tool_call_id'), request=row.get('api_request_id'), boot_ns=row['boot_ns'])
        if kind == 'dispatch':
            base.update(tool=row['tool'], args_sha256=argument_digest(row['args']),
                        background=row['args'].get('background') is True)
        elif kind == 'executor':
            base.update(pid=row['pid'], begin=row['spawn_begin_ns'], role=row['role'],session=row.get('session_id'))
        elif kind == 'hermes-return':
            value = row.get('result')
            if isinstance(value,str):
                try:
                    value=json.loads(value)
                except ValueError:
                    value={}
            value=value if isinstance(value,dict) else {}
            sid=value.get('session_id') if row.get('tool')=='terminal' else None
            base.update(code=value.get('exit_code'), status=row.get('status') or value.get('status'),
                        sessions=[sid] if sid else [])
        elif kind in ('session-exit','session-exit-unobserved'):
            base.update(session=row['session_id'],code=row.get('exit_code'))
        else:
            return
        self.send(base)


def private_path(path: Path) -> None:
    if not path.is_absolute():
        raise ValueError('Absolute operator path required')
    for part in (*reversed(path.parents), path):
        st = part.lstat()
        if st.st_uid or stat.S_ISLNK(st.st_mode) or st.st_mode & 0o022:
            raise PermissionError(part)


class BoundaryReceiver:
    """Created by root before spawn. The supervisor passes only child_fd to Hermes."""
    def __init__(self, directory: Path, trial: str, uid: int):
        if os.geteuid() or not trial or '/' in trial or trial in ('.','..'):
            raise ValueError('Root supervisor and trial ID required')
        private_path(directory.parent)
        directory.mkdir(mode=0o700)
        self.path = directory/'events.jsonl'
        self.out = self.path.open('x')
        self.rx,self.tx=socket.socketpair(socket.AF_UNIX,socket.SOCK_DGRAM)
        self.rx.setsockopt(socket.SOL_SOCKET,socket.SO_PASSCRED,1)
        self.rx.settimeout(0.05)
        self.trial,self.uid=trial,uid
        self.pinned=RUNTIME.resolve(strict=True)
        private_path(self.pinned)
        if hashlib.sha256(self.pinned.read_bytes()).hexdigest()!=RUNTIME_SHA256:
            raise ValueError('Unexpected interpreter executable')
        self.stop=threading.Event()
        self.thread=None
        self.finished=False
        self.sequence=0
        self.gap=False

    def write(self, kind, **fields):
        self.out.write(json.dumps(dict(record=kind,**fields), separators=(',',':'))+'\n')
        self.out.flush()

    def enroll(self, pid: int) -> None:
        self.tx.close()
        self.pid=pid
        self.pidfd=os.pidfd_open(pid)
        start_ticks=int(Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()[19])
        self.write('enroll',trial=self.trial,pid=pid,start_ticks=start_ticks,uid=self.uid,host=socket.gethostname(),
                   boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip(),runtime_sha256=RUNTIME_SHA256)
        self.thread=threading.Thread(target=self.receive,daemon=True)
        self.thread.start()

    def authorized(self, pid: int, uid: int) -> bool:
        if (pid, uid) != (self.pid, self.uid):
            return False
        try:
            return (os.path.samefile(f'/proc/{pid}/exe', self.pinned)
                    and not select.select([self.pidfd], [], [], 0)[0])
        except OSError:
            return False

    def receive(self) -> None:
        try:
            while not self.stop.is_set():
                try:
                    data,ancillary,flags,_=self.rx.recvmsg(MAX_PACKET, socket.CMSG_SPACE(CREDENTIALS.size))
                except socket.timeout:
                    continue
                creds=[CREDENTIALS.unpack(v) for level,k,v in ancillary
                       if level==socket.SOL_SOCKET and k==socket.SCM_CREDENTIALS and len(v)==CREDENTIALS.size]
                pid,uid,_=creds[0] if len(creds)==1 else (-1,-1,-1)
                if (pid,uid)!=(self.pid,self.uid):
                    self.write('rejected',pid=pid,uid=uid,reason='sender identity')
                    continue
                if not self.authorized(pid, uid):
                    self.write('rejected',pid=pid,reason='executable or lifetime')
                    self.gap=True
                    continue
                if flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC):
                    self.gap=True
                    continue
                event=json.loads(data)
                self.sequence+=1
                if event['seq']!=self.sequence or self.finished:
                    self.gap=True
                self.write('event',sender_pid=pid,sender_uid=uid,received_ns=time.clock_gettime_ns(time.CLOCK_BOOTTIME),event=event)
                if event['kind']=='finish':
                    self.finished=True
                    self.rx.send(b'1')
        except Exception as exc:
            self.gap=True
            self.write('receiver_error',reason=type(exc).__name__)

    def close(self, rc: int | None) -> None:
        self.stop.set()
        if self.thread is not None:
            self.thread.join()
            os.close(self.pidfd)
        self.write('closed',controller_rc=rc,complete=self.finished and not self.gap and rc==0)
        os.fsync(self.out.fileno())
        self.out.close()
        self.rx.close()
        self.tx.close()


def unknown_view(call: str) -> dict:
    return dict(command='',stdout=None,host=None,boot=None,pid=None,dispatch_ns=None,returned_ns=None,
                executor_windows=[],status='unresolved',background_exits={},
                transcript=dict(message=call,file='operator/events.jsonl',field='call'))


def witnessed_views(events: list[dict], *, host: str, boot: str, complete: bool) -> dict:
    groups=defaultdict(list)
    for row in events:
        if isinstance(row.get('call'),str) and row['call']:
            groups[row['call']].append(row)
    result={}
    for call,records in groups.items():
        view=result[call]=unknown_view(call)
        starts=[r for r in records if r['kind']=='dispatch']
        ends=[r for r in records if r['kind']=='hermes-return']
        if not complete or len(starts)!=1 or len(ends)!=1 or len({r.get('request') for r in records})!=1:
            continue
        start,end=starts[0],ends[0]
        if records[0] is not start or not start.get('request') or not 0 < start['boot_ns'] <= end['boot_ns']:
            continue
        workers=[r for r in records if r['kind']=='executor' and r['role']!='session_init']
        if any(type(r['pid']) is not int or r['pid']<=0 or
               not start['boot_ns']<=r['begin']<=r['boot_ns']<=end['boot_ns'] for r in workers):
            continue
        finals=[r for r in records if r['kind'].startswith('session-exit')]
        sessions=set(end['sessions'])
        sessions.update(r['session'] for r in workers if r['role']=='background' and r.get('session'))
        exits={r['session']:r.get('code') for r in finals}
        status='unresolved'
        bg_workers=[r for r in workers if r['role']=='background']
        all_bound=all(r.get('session') in sessions for r in bg_workers)
        if (all_bound and set(exits)==sessions and len(exits)==len(finals) and all(type(c) is int for c in exits.values())
                and (sessions or not start.get('background'))):
            if end['status'] in ('failed','error','timeout','timed_out','refused') or any(exits.values()):
                status='failed'
            elif type(end['code']) is int:
                status='failed' if end['code'] else 'success'
            elif end['status'] in ('success','running'):
                status='success'
        view.update(host=host,boot=boot,dispatch_ns=start['boot_ns'],returned_ns=end['boot_ns'],
                    boundary_sequences=(start.get('seq'),end.get('seq')),
                    request_id=start['request'],tool=start['tool'],args_sha256=start['args_sha256'],
                    status=status,end_status=end['status'],exit_code=end['code'],sessions=sorted(sessions),background_exits=exits,
                    executor_windows=[dict(host=host,boot=boot,pid=r['pid'],begin=r['begin'],end=r['boot_ns']) for r in workers])
    return result


def read_journal(path: Path, trial: str) -> dict:
    private_path(path)
    rows=[json.loads(line) for line in path.read_bytes().splitlines()]
    if not rows or rows[0].get('record')!='enroll' or rows[0].get('trial')!=trial:
        raise ValueError('Operator enrollment and trial differ')
    header=rows[0]
    events=[r['event'] for r in rows if r.get('record')=='event']
    complete=(rows[-1].get('record')=='closed' and rows[-1].get('complete') is True
              and rows[-1].get('controller_rc')==0 and header['runtime_sha256']==RUNTIME_SHA256
              and all((r.get('sender_pid'),r.get('sender_uid'))==(header['pid'],header['uid'])
                      for r in rows if r.get('record')=='event')
              and [e['seq'] for e in events]==list(range(1,len(events)+1))
              and [e['kind'] for e in events].count('finish')==1 and events[-1]['kind']=='finish')
    return witnessed_views(events,host=header['host'],boot=header['boot'],complete=complete)
