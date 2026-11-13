"""Bounded Linux mount-coverage diagnostic using the existing fanotify backend.

This is a controlled mechanism test, not a production capture or a replacement
for independent successful-exec evidence. Mounts exist only in private child
namespaces. Every permission request is allowed; this diagnostic enforces no
workload policy.
"""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import select
import signal
import stat
import sys
import time
from dataclasses import asdict
from pathlib import Path

from .trusted_executable_fanotify_linux import FAN_OPEN_EXEC_PERM, LinuxFanotifyBackend
from .trusted_executable_identity_linux import measure_trusted_executable_handle

CASES = ('host-mount', 'cloned-mount', 'new-filesystem-unmarked', 'new-filesystem-explicit-mark')
SCHEMA = 'ambit.executable-mount-coverage-diagnostic/v0.2'
_CLONE_NEWNS = 0x00020000
_MS_PRIVATE = 1 << 18
_MS_REC = 16384


def assess_case(value: dict) -> str:
    """Report missing events only for completed, loss-free, established controls."""
    case = value['case']
    if case not in CASES:
        raise ValueError('unknown mount diagnostic case')
    scope = value.get('mark_scope', 'mount')
    if scope not in ('mount', 'filesystem'):
        raise ValueError('unknown diagnostic watch scope')
    if (value.get('errors') or type(value.get('queue_overflows')) is not int
            or value['queue_overflows'] != 0 or type(value.get('target_exit_code')) is not int
            or value['target_exit_code'] != 0):
        return 'inconclusive'
    parent, child = value.get('parent_mount_namespace'), value.get('child_mount_namespace')
    host, target = value.get('host_identity'), value.get('target_identity')
    if (type(parent) is not int or parent <= 0 or type(child) is not int or child <= 0
            or not host or not target):
        return 'inconclusive'
    if (parent == child) != (case == 'host-mount'):
        return 'inconclusive'
    if target['executable_sha256'] != host['executable_sha256']:
        return 'inconclusive'
    if case.startswith('new-filesystem'):
        if (target['device_major'], target['device_minor']) == (host['device_major'], host['device_minor']):
            return 'inconclusive'
    elif target != host:
        return 'inconclusive'
    expected_mark = ('explicit-new-' if case.endswith('explicit-mark') else 'host-') + scope
    matched = any(event['caller_pid'] == value['child_pid'] and event['identity'] == target
                  and event['mark'] == expected_mark for event in value['events'])
    return 'observed' if matched else 'not-observed'


def assess_matrix(cells: list[dict], *, mark_scope: str = 'mount') -> dict:
    """Require the closed case set and both positive controls before interpretation."""
    if tuple(cell['case'] for cell in cells) != CASES:
        raise ValueError('mount diagnostic case inventory disagrees')
    if mark_scope not in ('mount', 'filesystem') or any(cell.get('mark_scope', 'mount') != mark_scope for cell in cells):
        raise ValueError('diagnostic watch scope disagrees across cases')
    outcomes = {cell['case']: assess_case(cell) for cell in cells}
    assessment = 'inconclusive'
    if (outcomes['host-mount'] == outcomes['new-filesystem-explicit-mark'] == 'observed'
            and 'inconclusive' not in outcomes.values()):
        assessment = ('mount-coverage-gap-reproduced' if 'not-observed' in outcomes.values()
                      else 'gap-not-reproduced')
    return dict(schema_version=SCHEMA, assessment=assessment, case_outcomes=outcomes, mark_scope=mark_scope,
                cloned_mount_observation=outcomes['cloned-mount'],
                new_filesystem_unwatched_observation=outcomes['new-filesystem-unmarked'],
                new_filesystem_automatic_coverage_established=False,
                full_workflow_qualified=False, retained_apptainer_cause_proven=False,
                scope='root-owned-controlled-mounts-and-exact-permission-handles')


def _readline(fd: int, deadline: float) -> bytes:
    data = bytearray()
    while len(data) < 65536:
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not select.select([fd], [], [], remaining)[0]:
            raise TimeoutError('child setup handshake timed out')
        value = os.read(fd, 1)
        if not value:
            raise ValueError('child setup pipe closed')
        data.extend(value)
        if value == b'\n':
            return bytes(data)
    raise ValueError('child setup record exceeds bound')


def _identity(path: Path) -> dict:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        return asdict(measure_trusted_executable_handle(descriptor=fd))
    finally:
        os.close(fd)


def _mount_namespace() -> int:
    return Path('/proc/self/ns/mnt').stat().st_ino


def _private_mounts() -> ctypes.CDLL:
    library = ctypes.CDLL(None, use_errno=True)
    library.unshare.argtypes = (ctypes.c_int,)
    library.unshare.restype = ctypes.c_int
    library.mount.argtypes = (ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_ulong, ctypes.c_char_p)
    library.mount.restype = ctypes.c_int
    if library.unshare(_CLONE_NEWNS) != 0:
        raise OSError(ctypes.get_errno(), 'unshare mount namespace failed')
    if library.mount(None, b'/', None, _MS_REC | _MS_PRIVATE, None) != 0:
        raise OSError(ctypes.get_errno(), 'private mount propagation failed')
    return library


def _child(case: str, executable: Path, executable_bytes: bytes, mountpoint: Path,
           commands: int, reports: int) -> None:
    try:
        if _readline(commands, time.monotonic() + 20) != b'setup\n':
            raise ValueError('unexpected setup command')
        target = executable
        if case != 'host-mount':
            library = _private_mounts()
            if case.startswith('new-filesystem'):
                if library.mount(b'tmpfs', os.fsencode(mountpoint), b'tmpfs', 0, b'size=4m,mode=0700') != 0:
                    raise OSError(ctypes.get_errno(), 'private tmpfs mount failed')
                target = mountpoint / 'target'
                with target.open('xb') as stream:
                    stream.write(executable_bytes)
                target.chmod(0o555)
        report = dict(target=str(target), mount_namespace=_mount_namespace(), identity=_identity(target))
        os.write(reports, (json.dumps(report, sort_keys=True) + '\n').encode())
        if _readline(commands, time.monotonic() + 20) != b'execute\n':
            raise ValueError('unexpected execution command')
        os.close(commands)
        os.close(reports)
        os.execve(target, [str(target)], {'PATH': '/usr/bin:/bin', 'LANG': 'C'})
    except BaseException as exc:
        try:
            os.write(reports, (json.dumps({'error': type(exc).__name__ + ': ' + str(exc)}) + '\n').encode())
        except OSError:
            pass
        os._exit(125)


def run_case(case: str, executable: Path, executable_bytes: bytes, directory: Path, *, mark_scope: str) -> dict:
    """Run one directly owned child; release all handles and reap it on every path."""
    directory.mkdir(mode=0o700)
    mountpoint = directory / 'mount'
    mountpoint.mkdir(mode=0o700)
    report = dict(case=case, mark_scope=mark_scope, parent_mount_namespace=_mount_namespace(), host_identity=_identity(executable),
                  errors=[], queue_overflows=0, events=[], unrelated_events=0, target_exit_code=None)
    if hashlib.sha256(executable_bytes).hexdigest() != report['host_identity']['executable_sha256']:
        raise ValueError('pinned target changed before case setup')
    commands_read, commands_write = os.pipe()
    reports_read, reports_write = os.pipe()
    try:
        child = os.fork()
    except BaseException:
        for fd in (commands_read, commands_write, reports_read, reports_write):
            os.close(fd)
        raise
    if child == 0:
        os.close(commands_write)
        os.close(reports_read)
        _child(case, executable, executable_bytes, mountpoint, commands_read, reports_write)
        os._exit(125)
    os.close(commands_read)
    os.close(reports_write)
    report['child_pid'] = child
    backends = []
    reaped = False
    try:
        # The initial watch exists before the child clones the namespace.
        backends.append(('host-' + mark_scope, LinuxFanotifyBackend(('/',), mark_scope=mark_scope)))
        os.write(commands_write, b'setup\n')
        ready = json.loads(_readline(reports_read, time.monotonic() + 15))
        if 'error' in ready:
            raise ValueError(ready['error'])
        report.update(child_mount_namespace=ready['mount_namespace'], target_identity=ready['identity'])
        target = Path(ready['target'])
        expected_target = mountpoint / 'target' if case.startswith('new-filesystem') else executable
        if target != expected_target:
            raise ValueError('child selected an unexpected target')
        if Path(f'/proc/{child}/ns/mnt').stat().st_ino != ready['mount_namespace']:
            raise ValueError('child namespace handshake disagrees')
        if _identity(Path(f'/proc/{child}/root') / target.relative_to('/')) != ready['identity']:
            raise ValueError('child target handle handshake disagrees')
        if case == 'new-filesystem-explicit-mark':
            remote_mount = str(Path(f'/proc/{child}/root') / mountpoint.relative_to('/'))
            backends.append(('explicit-new-' + mark_scope, LinuxFanotifyBackend((remote_mount,), mark_scope=mark_scope)))
        os.write(commands_write, b'execute\n')
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            for mark, backend in backends:
                for event in backend.poll(20):
                    if event.overflow:
                        report['queue_overflows'] += 1
                        continue
                    try:
                        if event.mask != FAN_OPEN_EXEC_PERM:
                            raise ValueError('unexpected permission event mask')
                        if event.caller_tgid == child:
                            if len(report['events']) >= 64:
                                raise ValueError('target permission event bound exceeded')
                            report['events'].append(dict(caller_pid=child, mark=mark,
                                identity=asdict(measure_trusted_executable_handle(descriptor=event.descriptor))))
                        else:
                            report['unrelated_events'] += 1
                    except Exception as exc:
                        report['errors'].append(type(exc).__name__ + ': ' + str(exc))
                    finally:
                        try:
                            backend.respond(event.descriptor, allow=True)
                        except Exception as exc:
                            report['errors'].append('permission response failed: ' + str(exc))
                        finally:
                            try:
                                backend.close_event(event.descriptor)
                            except OSError as exc:
                                report['errors'].append('event close failed: ' + str(exc))
            waited, status = os.waitpid(child, os.WNOHANG)
            if waited == child:
                reaped = True
                report['target_exit_code'] = os.waitstatus_to_exitcode(status)
                break
        if not reaped:
            raise TimeoutError('target execution timed out')
        if _identity(executable) != report['host_identity']:
            raise ValueError('host executable changed during diagnostic')
        if _mount_namespace() != report['parent_mount_namespace'] or os.path.ismount(mountpoint):
            raise ValueError('parent mount boundary changed')
    except Exception as exc:
        report['errors'].append(type(exc).__name__ + ': ' + str(exc))
    finally:
        for _mark, backend in backends:
            try:
                backend.close()
            except OSError as exc:
                report['errors'].append('backend close failed: ' + str(exc))
        os.close(commands_write)
        os.close(reports_read)
        if not reaped:
            try:
                os.kill(child, signal.SIGKILL)
            except ProcessLookupError:
                pass
            os.waitpid(child, 0)
    report['outcome'] = assess_case(report)
    return report


def run(*, executable: Path, executable_sha256: str, runtime: Path,
        runtime_sha256: str, output: Path, mark_scope: str) -> dict:
    """Run the finite diagnostic from pinned root-owned Linux inputs."""
    if sys.platform != 'linux' or os.geteuid() != 0:
        raise ValueError('mount diagnostic requires trusted Linux root execution')
    if mark_scope not in ('mount', 'filesystem'):
        raise ValueError('unknown diagnostic watch scope')
    from .production_native_run_evidence_cli import require_pinned_runtime
    require_pinned_runtime(runtime, runtime_sha256)
    for path, pin in ((executable, executable_sha256), (runtime, runtime_sha256)):
        metadata = path.lstat()
        if (not path.is_absolute() or not stat.S_ISREG(metadata.st_mode) or metadata.st_uid != 0
                or metadata.st_mode & 0o022 or metadata.st_nlink != 1 or metadata.st_size > 16 * 1024 * 1024):
            raise ValueError('diagnostic input is unsafe or exceeds the size bound')
        if _identity(path)['executable_sha256'] != pin:
            raise ValueError('diagnostic input digest disagrees')
    if executable != Path('/usr/bin/true'):
        raise ValueError('diagnostic target must be the pinned no-op executable')
    if not output.is_absolute() or output.exists() or output.is_symlink():
        raise ValueError('diagnostic output must be a fresh absolute directory')
    parent = output.parent.lstat()
    if not stat.S_ISDIR(parent.st_mode) or parent.st_uid != 0 or parent.st_mode & 0o022:
        raise ValueError('diagnostic output parent must be private and root-owned')
    executable_bytes = executable.read_bytes()
    if hashlib.sha256(executable_bytes).hexdigest() != executable_sha256:
        raise ValueError('diagnostic executable bytes changed')
    output.mkdir(mode=0o700)
    cells = []
    for case in CASES:
        value = run_case(case, executable, executable_bytes, output / case, mark_scope=mark_scope)
        cells.append(value)
        path = output / (case + '.json')
        with path.open('x') as stream:
            json.dump(value, stream, sort_keys=True)
            stream.write('\n')
        path.chmod(0o400)
    report = dict(assess_matrix(cells, mark_scope=mark_scope), cells=cells, runtime_sha256=runtime_sha256,
                  executable_sha256=executable_sha256, kernel=os.uname().release,
                  verification='diagnostic-completed')
    if _identity(runtime)['executable_sha256'] != runtime_sha256:
        raise ValueError('diagnostic runtime changed')
    path = output / 'report.json'
    with path.open('x') as stream:
        json.dump(report, stream, sort_keys=True)
        stream.write('\n')
    path.chmod(0o400)
    manifest = output / 'SHA256SUMS'
    with manifest.open('x') as stream:
        for member in sorted(output.glob('*.json')):
            stream.write(hashlib.sha256(member.read_bytes()).hexdigest() + '  ' + member.name + '\n')
    manifest.chmod(0o400)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog='ambit-executable-mount-coverage-diagnostic')
    parser.add_argument('--executable', type=Path, required=True)
    parser.add_argument('--executable-sha256', required=True)
    parser.add_argument('--runtime', type=Path, required=True)
    parser.add_argument('--runtime-sha256', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--mark-scope', choices=('mount', 'filesystem'), required=True)
    args = parser.parse_args(argv)
    try:
        report = run(**vars(args))
        print(json.dumps(report, sort_keys=True))
        return 0 if report['assessment'] != 'inconclusive' else 2
    except (ValueError, OSError) as exc:
        print(f'ambit-executable-mount-coverage-diagnostic: {exc}', file=sys.stderr)
        return 65


if __name__ == '__main__':
    raise SystemExit(main())
