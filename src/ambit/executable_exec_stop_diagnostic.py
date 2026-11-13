"""Owned-subtree exec-stop handle feasibility, never a production capture source.

Run only as a dedicated Linux process. The tracer starts its own unprivileged
subjects in fresh cgroups; it cannot attach to an existing PID. No registers or
syscall results are modified. Stops and their duration are explicitly recorded.
Independent successful-exec joins and container attribution remain separate gates.
"""
from __future__ import annotations

import argparse
import ctypes
import errno
import hashlib
import json
import os
from pathlib import Path
import pwd
import signal
import stat
import subprocess
import sys
import time
import uuid
from dataclasses import asdict

from .trusted_executable_identity_linux import measure_trusted_executable_handle

SCHEMA = 'ambit.executable-exec-stop-diagnostic/v0.2'
_TRACEME, _CONT, _SETOPTIONS, _GETEVENTMSG = 0, 7, 0x4200, 0x4201
_FORK, _VFORK, _CLONE, _EXEC = 1, 2, 3, 4
_OPTIONS = 2 | 4 | 8 | 16 | 0x100000  # fork/vfork/clone/exec plus EXITKILL
_WALL = 0x40000000


class TraceOwnership:
    """Admit only owned births and kernel-reported exec thread handovers."""
    def __init__(self, root: int) -> None:
        self.live = {root}
        self.retired: set[int] = set()
        self.groups = {root: root}

    def born(self, parent: int, child: int, *, tgid: int | None = None) -> None:
        if parent not in self.live or type(child) is not int or child <= 0 or child in self.live:
            raise ValueError('unowned or duplicate task birth')
        self.live.add(child)
        self.retired.discard(child)
        self.groups[child] = child if tgid is None else tgid

    def exec(self, pid: int, old_tid: int) -> None:
        if old_tid not in self.live or self.groups.get(old_tid) != pid:
            raise ValueError('exec handover is not an owned thread group')
        if old_tid != pid:
            self.live.remove(old_tid)
            self.retired.add(old_tid)
            self.groups.pop(old_tid)
        self.live.add(pid)
        self.retired.discard(pid)
        self.groups[pid] = pid

    def exited(self, pid: int) -> None:
        if pid not in self.live:
            raise ValueError('unowned task exit')
        self.live.remove(pid)
        self.retired.add(pid)
        self.groups.pop(pid)


def validate_exec_identity(before: dict, after: dict, task_before: dict,
                           task_after: dict, *, tracer_pid: int, expected_uid: int) -> None:
    """An exec stop does not excuse changed identity or unexpected credentials."""
    if before != after or task_before != task_after:
        raise ValueError('stopped executable or task identity changed')
    if task_after['TracerPid'] != tracer_pid or task_after['Uid'] != (expected_uid,) * 4:
        raise ValueError('unexpected tracer or privileged executable credentials')


def assess_pair(baseline: dict, traced: dict) -> dict:
    """A small mechanism result cannot imply container or platform coverage."""
    clean = all(not row['errors'] and not row['timed_out'] and row['cleanup_complete']
                and not row['outstanding_tasks'] and row['root_exit_code'] == 0
                for row in (baseline, traced))
    equal_output = all(baseline[key] == traced[key] for key in ('stdout_sha256', 'stderr_sha256'))
    acquired = (baseline['traced'] is False and traced['traced'] is True
                and traced['exec_stops'] > 0 and traced['exec_stops'] == traced['handle_count'])
    return dict(assessment='exec-stop-handles-acquired' if clean and equal_output and acquired else 'inconclusive',
                same_exit_and_output=clean and equal_output,
                independent_success_join=False, container_target_identity_established=False,
                observer_effects_excluded=False, full_workflow_qualified=False)


def _ptrace(request: int, pid: int = 0, data: object = 0) -> int:
    libc = ctypes.CDLL(None, use_errno=True)
    call = libc.ptrace
    call.restype = ctypes.c_long
    call.argtypes = (ctypes.c_uint, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)
    ctypes.set_errno(0)
    pointer = ctypes.c_void_p(data) if isinstance(data, int) else ctypes.cast(data, ctypes.c_void_p)
    result = call(request, pid, None, pointer)
    if result == -1:
        raise OSError(ctypes.get_errno(), 'ptrace request failed', str(request))
    return result


def _message(pid: int) -> int:
    value = ctypes.c_ulong()
    _ptrace(_GETEVENTMSG, pid, ctypes.byref(value))
    return value.value


def _task(pid: int) -> dict:
    fields = {}
    for line in Path(f'/proc/{pid}/status').read_text(encoding='ascii').splitlines():
        name, _, value = line.partition(':')
        if name in ('Uid', 'Gid'):
            fields[name] = tuple(int(item) for item in value.split())
        elif name in ('Tgid', 'TracerPid'):
            fields[name] = int(value)
    if set(fields) != {'Uid', 'Gid', 'Tgid', 'TracerPid'}:
        raise ValueError('task status is incomplete')
    return fields


def _handle(pid: int, uid: int) -> dict:
    started = time.monotonic_ns()
    before = _task(pid)
    # This is a kernel procfs magic link at a synchronous exec stop, not a
    # filename reopened after an asynchronous notification.
    descriptor = os.open(f'/proc/{pid}/exe', os.O_RDONLY | os.O_CLOEXEC)
    try:
        value = asdict(measure_trusted_executable_handle(descriptor))
        current = os.stat(f'/proc/{pid}/exe')
        after = dict(value, device_major=os.major(current.st_dev), device_minor=os.minor(current.st_dev),
                     inode=current.st_ino, file_size=current.st_size, ctime_ns=current.st_ctime_ns)
        validate_exec_identity(value, after, before, _task(pid), tracer_pid=os.getpid(), expected_uid=uid)
        return dict(identity=value, task=before, file_mode=current.st_mode,
                    acquisition_ns=time.monotonic_ns() - started,
                    filename_display=os.readlink(f'/proc/{pid}/exe'))
    finally:
        os.close(descriptor)


def _wait(deadline: float) -> tuple[int, int]:
    while time.monotonic() < deadline:
        pid, status = os.waitpid(-1, os.WNOHANG | _WALL)
        if pid:
            return pid, status
        time.sleep(0.001)
    raise TimeoutError('owned subtree exceeded diagnostic deadline')


def _child(command: tuple[str, ...], account: pwd.struct_passwd,
           stdout: int, stderr: int, traced: bool, gate: int) -> None:
    try:
        if os.read(gate, 1) != b'1':
            raise ValueError('parent did not establish owned-cgroup membership')
        os.close(gate)
        os.dup2(stdout, 1)
        os.dup2(stderr, 2)
        with open('/dev/null', 'rb') as empty:
            os.dup2(empty.fileno(), 0)
        os.initgroups(account.pw_name, account.pw_gid)
        os.setresgid(account.pw_gid, account.pw_gid, account.pw_gid)
        os.setresuid(account.pw_uid, account.pw_uid, account.pw_uid)
        os.chdir(account.pw_dir)
        if traced:
            _ptrace(_TRACEME)
            os.kill(os.getpid(), signal.SIGSTOP)
        os.execve(command[0], command, {'PATH': '/usr/bin:/bin', 'HOME': account.pw_dir,
                                     'USER': account.pw_name, 'LOGNAME': account.pw_name, 'LANG': 'C'})
    except BaseException as exc:
        try:
            os.write(2, (type(exc).__name__ + ': ' + str(exc) + '\n').encode())
        finally:
            os._exit(125)


def _alarm(signum: int, frame: object) -> None:
    raise TimeoutError('diagnostic wall-clock bound exceeded')


def run_cell(command: tuple[str, ...], account: pwd.struct_passwd, output: Path, *, traced: bool,
             prepared_cgroup: Path | None = None) -> dict:
    """Trace only children of this dedicated process; kill only its fresh cgroup."""
    output.mkdir(mode=0o700)
    cgroup = prepared_cgroup or Path('/sys/fs/cgroup') / ('ambit-exec-stop-' + uuid.uuid4().hex)
    if prepared_cgroup is None:
        cgroup.mkdir()
    else:
        import re
        metadata = cgroup.lstat()
        if (cgroup.parent != Path('/sys/fs/cgroup') or not re.fullmatch('ambit-exec-witness-[0-9a-f]{32}', cgroup.name)
                or not stat.S_ISDIR(metadata.st_mode) or metadata.st_uid != 0
                or (cgroup / 'cgroup.procs').read_text().strip()):
            raise ValueError('prepared witness cgroup is unsafe or occupied')
    row = dict(command=list(command), traced=traced, tracer_uid=os.getuid(), tracer_pid=os.getpid(),
               target_uid=account.pw_uid, capture_start_boot_ns=time.clock_gettime_ns(time.CLOCK_BOOTTIME),
               cgroup=str(cgroup), errors=[], timed_out=False, root_exit_code=None,
               cleanup_complete=False, outstanding_tasks=[], exec_stops=0, handle_count=0,
               observations=[], task_events=[], unexpected_stops=[])
    ledger = None
    root = None
    gate_read = gate_write = None
    released = False
    started = time.monotonic_ns()
    old_handler = signal.signal(signal.SIGALRM, _alarm)
    try:
        if not (cgroup / 'cgroup.kill').is_file():
            raise ValueError('owned-cgroup kill support is required before starting a subject')
        signal.setitimer(signal.ITIMER_REAL, 120)
        with (output / 'stdout.raw').open('xb') as stdout, (output / 'stderr.raw').open('xb') as stderr:
            gate_read, gate_write = os.pipe()
            root = os.fork()
            if root == 0:
                os.close(gate_write)
                _child(command, account, stdout.fileno(), stderr.fileno(), traced, gate_read)
            os.close(gate_read)
            gate_read = None
            row['root_pid'] = root
            ledger = TraceOwnership(root)
            (cgroup / 'cgroup.procs').write_text(str(root), encoding='ascii')
            os.write(gate_write, b'1')
            released = True
            os.close(gate_write)
            gate_write = None
            deadline = time.monotonic() + 110
            initial: set[int] = set()
            held: dict[int, int] = {}
            if traced:
                pid, status = _wait(deadline)
                if pid != root or not os.WIFSTOPPED(status) or os.WSTOPSIG(status) != signal.SIGSTOP:
                    if os.WIFEXITED(status) or os.WIFSIGNALED(status):
                        ledger.exited(pid)
                        row['root_exit_code'] = os.waitstatus_to_exitcode(status)
                    raise ValueError('owned child did not reach initial trace stop')
                _ptrace(_SETOPTIONS, root, _OPTIONS)
                _ptrace(_CONT, root)
            while ledger.live:
                pid, status = _wait(deadline)
                event = status >> 16
                if os.WIFSTOPPED(status) and event == _EXEC:
                    old_tid = _message(pid)
                    ledger.exec(pid, old_tid)
                    row['exec_stops'] += 1
                    if row['exec_stops'] > 4096:
                        raise ValueError('exec stop bound exceeded')
                    stopped = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
                    handle = dict(pid=pid, old_tid=old_tid, stop_observed_boot_ns=stopped,
                                  **_handle(pid, account.pw_uid))
                    handle['resume_boot_ns'] = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
                    row['observations'].append(handle)
                    row['handle_count'] += 1
                    _ptrace(_CONT, pid)
                    continue
                if pid not in ledger.live:
                    # The child's initial stop can be delivered before its
                    # parent's fork notification. Hold it; never resume an
                    # unregistered task on a PID-name inference.
                    if os.WIFSTOPPED(status) and os.WSTOPSIG(status) == signal.SIGSTOP and event == 0:
                        held[pid] = status
                        if len(held) > 4096:
                            raise ValueError('unregistered stop bound exceeded')
                        continue
                    raise ValueError('wait returned an unowned task')
                if os.WIFEXITED(status) or os.WIFSIGNALED(status):
                    ledger.exited(pid)
                    if pid == root:
                        row['root_exit_code'] = os.waitstatus_to_exitcode(status)
                    continue
                if not traced or not os.WIFSTOPPED(status):
                    raise ValueError('unexpected wait status')
                if event in (_FORK, _VFORK, _CLONE):
                    child = _message(pid)
                    ledger.born(pid, child, tgid=_task(child)['Tgid'])
                    row['task_events'].append(dict(parent=pid, child=child, event=event))
                    if len(row['task_events']) > 4096:
                        raise ValueError('task birth bound exceeded')
                    if child in held:
                        held.pop(child)
                        _ptrace(_CONT, child)
                    else:
                        initial.add(child)
                    _ptrace(_CONT, pid)
                elif event:
                    raise ValueError('unsupported ptrace event')
                elif pid in initial and os.WSTOPSIG(status) == signal.SIGSTOP:
                    initial.remove(pid)
                    _ptrace(_CONT, pid)
                else:
                    sig = os.WSTOPSIG(status)
                    # This diagnostic does not attempt a general group-stop
                    # implementation or suppress application SIGSTOP/SIGTRAP.
                    if sig in (signal.SIGSTOP, signal.SIGTSTP, signal.SIGTTIN, signal.SIGTTOU):
                        row['unexpected_stops'].append(dict(pid=pid, signal=sig))
                        raise ValueError('application group stop is outside diagnostic scope')
                    _ptrace(_CONT, pid, sig)
            if held or initial:
                raise ValueError('unreconciled child stops')
    except BaseException as exc:
        row['errors'].append(type(exc).__name__ + ': ' + str(exc))
        row['timed_out'] = isinstance(exc, TimeoutError)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old_handler)
        row['elapsed_ns'] = time.monotonic_ns() - started
        row['capture_finished_boot_ns'] = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
        row['outstanding_tasks'] = sorted(ledger.live) if ledger else []
        try:
            if root is not None and not released:
                # No wait has occurred before gate release. This is still our
                # unreaped direct child even if placement failed; its PID cannot
                # have been reused. Never signal an arbitrary discovered PID.
                os.kill(root, signal.SIGKILL)
            for descriptor in (gate_read, gate_write):
                if descriptor is not None:
                    os.close(descriptor)
            row['cgroup_events_before_cleanup'] = (cgroup / 'cgroup.events').read_text()
            if 'populated 1' in row['cgroup_events_before_cleanup']:
                (cgroup / 'cgroup.kill').write_text('1', encoding='ascii')
            end = time.monotonic() + 10
            while time.monotonic() < end:
                try:
                    pid, _ = os.waitpid(-1, os.WNOHANG | _WALL)
                    no_children = False
                except ChildProcessError:
                    pid = 0
                    no_children = True
                if no_children and 'populated 0' in (cgroup / 'cgroup.events').read_text():
                    row['cleanup_complete'] = True
                    break
                time.sleep(0.01)
            if row['cleanup_complete'] and prepared_cgroup is None:
                cgroup.rmdir()
        except OSError as exc:
            row['errors'].append('cleanup: ' + str(exc))
        for name in ('stdout', 'stderr'):
            path = output / (name + '.raw')
            row[name + '_sha256'] = hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None
        (output / 'report.json').write_text(json.dumps(row, sort_keys=True, indent=2) + '\n')
    return row


def _pinned(path: Path, digest: str, *, executable: bool = False) -> None:
    metadata = path.lstat()
    if (not stat.S_ISREG(metadata.st_mode) or metadata.st_uid != 0 or metadata.st_mode & 0o6022
            or (executable and not metadata.st_mode & 0o111)):
        raise ValueError('diagnostic input is not a nonprivileged root-owned regular file')
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError('diagnostic input digest disagrees')
    try:
        capability = os.getxattr(path, 'security.capability')
    except OSError as exc:
        if exc.errno not in (errno.ENODATA, errno.ENOTSUP):
            raise
    else:
        if capability:
            raise ValueError('file capabilities are outside diagnostic scope')


def main(argv: list[str] | None = None) -> int:
    from .executable_exec_stop_witness import (
        WitnessConfiguration, run_witnessed_cell, replay_witness_report, summarize_witnessed_pair,
    )

    arguments = list(sys.argv[1:] if argv is None else argv)
    if arguments[:1] == ['verify']:
        verify = argparse.ArgumentParser(description='Read-only independent native witness replay')
        verify.add_argument('directory', type=Path)
        verify.add_argument('--manifest-sha256', required=True)
        requested = verify.parse_args(arguments[1:])
        try:
            result = replay_witness_report(requested.directory, requested.manifest_sha256)
        except (ValueError, OSError, KeyError, TypeError) as exc:
            print(json.dumps(dict(verification='diagnostic-replay-failed', error=str(exc), full_workflow_qualified=False)))
            return 2
        print(json.dumps(result))
        return 0 if all(row['assessment'] == 'exec-stop-handles-acquired' for row in result['cases'].values()) else 2

    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('runtime', 'runtime-sha256', 'apptainer-sha256', 'starter-sha256',
                 'true-sha256', 'image', 'image-sha256', 'output', 'successful-exec',
                 'successful-exec-sha256', 'successful-exec-bpf', 'successful-exec-bpf-sha256',
                 'cgroup-probe', 'cgroup-probe-sha256'):
        parser.add_argument('--' + name, required=True)
    args = parser.parse_args(arguments)
    if sys.platform != 'linux' or os.geteuid() != 0:
        parser.error('diagnostic requires a dedicated trusted Linux root process')
    os.umask(0o077)
    account = pwd.getpwnam('user_srishti')
    if account.pw_uid == 0 or not Path(args.image).is_absolute():
        parser.error('unprivileged fixture account and absolute image are required')
    output = Path(args.output)
    if not output.is_absolute() or output.exists():
        parser.error('fresh absolute diagnostic output required')
    _pinned(Path(args.runtime), args.runtime_sha256)
    _pinned(Path('/usr/bin/apptainer'), args.apptainer_sha256, executable=True)
    _pinned(Path('/usr/libexec/apptainer/bin/starter'), args.starter_sha256, executable=True)
    _pinned(Path('/usr/bin/true'), args.true_sha256, executable=True)
    _pinned(Path(args.successful_exec), args.successful_exec_sha256, executable=True)
    _pinned(Path(args.successful_exec_bpf), args.successful_exec_bpf_sha256)
    _pinned(Path(args.cgroup_probe), args.cgroup_probe_sha256, executable=True)
    witness_configuration = WitnessConfiguration(Path(args.successful_exec), Path(args.successful_exec_bpf),
                                                 Path(args.cgroup_probe))
    # Do not execute a privileged alternative starter if installed later.
    if Path('/usr/libexec/apptainer/bin/starter-suid').exists():
        raise ValueError('setuid starter installation is outside the admitted diagnostic setup')
    def image_pin() -> str:
        value = subprocess.run(['/usr/sbin/runuser', '-u', account.pw_name, '--', '/usr/bin/sha256sum', '--', args.image],
                               capture_output=True, timeout=60, check=True)
        digest = value.stdout.decode('utf-8').split()[0]
        if digest != args.image_sha256 or value.stderr:
            raise ValueError('image digest disagrees')
        return digest
    image_pin()
    output.mkdir(mode=0o700)
    report = dict(schema_version=SCHEMA, scope='owned-unprivileged-exec-stop-feasibility',
                  configuration=vars(args), kernel=os.uname().release, source_host=os.uname().nodename,
                  boot_id=Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
                  full_workflow_qualified=False, cases={}, errors=[])
    try:
        for label, command in [('host', ('/usr/bin/true',)),
                               ('apptainer', ('/usr/bin/apptainer', 'exec', args.image, '/bin/true'))]:
            baseline = run_witnessed_cell(command, account, output / (label + '-baseline'),
                                         traced=False, configuration=witness_configuration)
            if not baseline['cleanup_complete']:
                report['cases'][label] = dict(baseline=baseline, assessment='inconclusive')
                raise ValueError('baseline cleanup failed; traced subject not started')
            traced = run_witnessed_cell(command, account, output / (label + '-traced'),
                                       traced=True, configuration=witness_configuration)
            report['cases'][label] = dict(baseline=baseline, traced=traced, **summarize_witnessed_pair(baseline, traced))
            if not baseline['cleanup_complete'] or not traced['cleanup_complete']:
                raise ValueError('owned subject cleanup failed; remaining cases not started')
        image_pin()
        _pinned(Path('/usr/bin/apptainer'), args.apptainer_sha256, executable=True)
        _pinned(Path('/usr/libexec/apptainer/bin/starter'), args.starter_sha256, executable=True)
    except BaseException as exc:
        report['errors'].append(type(exc).__name__ + ': ' + str(exc))
    report['verification'] = 'diagnostic-only'
    report['mechanism_feasible'] = None
    (output / 'report.json').write_text(json.dumps(report, sort_keys=True, indent=2) + '\n')
    manifest = ''.join(hashlib.sha256(path.read_bytes()).hexdigest() + '  ' + str(path.relative_to(output)) + '\n'
                       for path in sorted(output.rglob('*')) if path.is_file())
    (output / 'SHA256SUMS').write_text(manifest)
    print(json.dumps({'output': str(output), 'errors': report['errors'], 'mechanism_feasible': None,
                      'cases': {key: value['assessment'] for key, value in report['cases'].items()}}))
    return 2 if report['errors'] or any(value['assessment'] == 'inconclusive' for value in report['cases'].values()) else 0


if __name__ == '__main__':
    raise SystemExit(main())
