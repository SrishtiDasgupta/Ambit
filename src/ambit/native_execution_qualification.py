"""Bounded two-collector controls; no permission producer or execution tracing.

This is a qualification harness, not the production workflow launcher. Observer
health never cancels a released subject. Only its declared deadline does so.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import signal
import socket
import subprocess
import sys
import time
from typing import Callable
import uuid

from .controller_capture import _canonical
from .native_execution_join import join_native_executions
from .process_channel_runtime_linux import _read_ready, _READY_TOKEN
from .schemas.process_sensor_records import ProcessEventKind, ProcessLifecycleEvent, ProcessSensorStatus
from .storage.jsonl_process_sensor_records import decode_process_sensor_stream
from .storage.json_trusted_successful_exec import decode_trusted_successful_exec_stream

SCHEMA = 'ambit.native-execution-qualification/v0.1'
CASES = ('host', 'apptainer', 'collector-failure')


def monitor_subject(subject: subprocess.Popen, observers: dict, *, deadline: float,
                    populated: Callable[[], bool], cancel: Callable[[], None],
                    interrupt: str | None = None, interrupt_ready: Callable[[], bool] = lambda: False) -> dict:
    """Wait for the actual subject despite collector exits or status-read errors."""
    result = dict(root_exit_code=None, timed_out=False, fault_injected=False,
                  subject_running_at_injection=False, observer_exits={}, observer_errors=[])
    errors = set()
    while True:
        code = subject.poll()
        for name, observer in observers.items():
            try:
                observed = observer.poll()
                if observed is not None:
                    result['observer_exits'][name] = observed
            except Exception as exc:
                errors.add(name + ': ' + type(exc).__name__ + ': ' + str(exc))
        if interrupt is not None and not result['fault_injected'] and code is None:
            try:
                if interrupt_ready() and observers[interrupt].poll() is None:
                    observers[interrupt].kill()
                    result['fault_injected'] = True
                    result['subject_running_at_injection'] = True
            except Exception as exc:
                errors.add('fault injection: ' + type(exc).__name__ + ': ' + str(exc))
        try:
            empty = not populated()
        except Exception as exc:
            errors.add('subject scope: ' + type(exc).__name__ + ': ' + str(exc))
            empty = False
        if code is not None and empty:
            result['root_exit_code'] = code
            break
        if time.monotonic() >= deadline:
            result['timed_out'] = True
            cancel()
            result['root_exit_code'] = subject.wait(timeout=5)
            break
        time.sleep(.01)
    result['observer_errors'] = sorted(errors)
    return result


def collector_commands(config: dict, context: dict, root: Path, ready_fds: tuple[int, int]) -> tuple[list[str], list[str]]:
    """Use existing collector CLIs with an identical exact cgroup scope."""
    common = ['--target-cgroup', context['target_cgroup_path'], '--scope', 'exact',
              '--ring-capacity-bytes', '4194304']
    output = ['--partial-name', 'events.jsonl.partial', '--final-name', 'events.jsonl']
    process = [config['process_collector'], '--bpf-object', config['process_bpf'], '--cluster', 'white-lion',
        *common, '--drain-interval-us', '1000', '--ready-fd', str(ready_fds[0]),
        '--output-directory', str(root / 'process'), *output]
    success = [config['successful_exec'], '--bpf-object', config['successful_exec_bpf'],
        '--run-id', context['run_id'], '--source-host', context['source_host'], '--boot-id', context['boot_id'],
        '--producer-instance-id', context['producer_instance_id'], *common, '--poll-ms', '10',
        '--ready-fd', str(ready_fds[1]), '--output-directory', str(root / 'success'), *output]
    return process, success


def assess_cell(root: Path, receipt: dict, *, case: str) -> dict:
    """Recompute evidence validity separately from the independently waited exit."""
    if case not in CASES:
        raise ValueError('unsupported native execution control')
    result = dict(passed=False, task_exit_code=receipt.get('root_exit_code'), measurement_complete=False,
        matched_exec_count=0, unresolved_lifecycle_count=None, unmatched_success_count=None,
        content_identity_established=False, image_identity_established=False, error=None)
    complete = False
    process_clean = False
    try:
        process = decode_process_sensor_stream((root / 'process/events.jsonl').read_bytes())
        pc, terminal = process[0], process[-1]
        if (pc.node_name != receipt['source_host'] or pc.boot_id != receipt['boot_id']
                or pc.sensor_binary_sha256 != receipt['process_binary_sha256']
                or pc.target_cgroup_id != receipt['target_cgroup_id']
                or pc.target_cgroup_path != receipt['target_cgroup_path']
                or pc.scope_match.value != 'exact' or receipt['scope_match'] != 'exact'):
            raise ValueError('process control context disagrees')
        process_clean = bool(terminal.status is ProcessSensorStatus.STOPPED
            and not any(getattr(terminal, key) for key in
                        ('ring_reservation_failures', 'abi_records_rejected', 'userspace_write_failures'))
            and terminal.kernel_events_observed == terminal.ring_events_submitted
                == terminal.userspace_events_received == terminal.events_written
            and any(isinstance(r, ProcessLifecycleEvent) and r.event_kind is ProcessEventKind.EXEC
                    and r.event.pid == receipt['root_pid'] for r in process)
            and receipt['collector_exit_codes'].get('process') == 0)
        success = decode_trusted_successful_exec_stream((root / 'success/events.jsonl').read_bytes())
        context = success[0]
        for field in ('run_id', 'source_host', 'boot_id', 'producer_instance_id',
                      'target_cgroup_id', 'target_cgroup_path', 'scope_match'):
            if getattr(context, field) != receipt[field]:
                raise ValueError('native control context disagrees')
        joined = join_native_executions(run_id=receipt['run_id'], process_records=process,
                                       successful_exec_records=success)
        result.update(matched_exec_count=len(joined.matches), unresolved_lifecycle_count=len(joined.unresolved_lifecycle),
                      unmatched_success_count=len(joined.unmatched_successes))
        complete = bool(joined.matches and not joined.unresolved_lifecycle and not joined.unmatched_successes
                        and all(r.observed_argv is not None for _, r in joined.matches)
                        and receipt['collector_exit_codes'] == {'process': 0, 'success': 0}
                        and not receipt['observer_exits'] and not receipt['observer_errors'])
        if not any(r.exec_pid == receipt['root_pid'] for _, r in joined.matches):
            complete = False
        # Names identify the declared control target only, never image/content identity.
        if case == 'host' and not any(r.exec_pid == receipt['root_pid'] and r.filename == b'/usr/bin/true'
                                     for _, r in joined.matches):
            complete = False
        if case == 'apptainer' and not any(r.filename == b'/bin/true' for _, r in joined.matches):
            complete = False
    except (ValueError, OSError, KeyError, TypeError) as exc:
        # The sealed assessment must replay at the exported local path as well.
        detail = 'errno=' + str(exc.errno) if isinstance(exc, OSError) else str(exc)
        result['error'] = type(exc).__name__ + ': ' + detail
    result['measurement_complete'] = complete
    outcome = (receipt.get('root_exit_code') == 0 and receipt.get('timed_out') is False
               and receipt.get('cleanup_complete') is True and not receipt.get('errors'))
    if case == 'collector-failure':
        result['passed'] = bool(outcome and process_clean and not complete and receipt.get('fault_injected') is True
            and receipt.get('subject_running_at_injection') is True
            and receipt.get('observer_exits') == {'success': -signal.SIGKILL}
            and not receipt.get('observer_errors')
            and receipt.get('collector_exit_codes', {}).get('success') == -signal.SIGKILL
            and (root / 'stdout.raw').is_file()
            and (root / 'stdout.raw').read_bytes() == b'before\nafter\n')
    else:
        result['passed'] = bool(outcome and complete and not receipt.get('fault_injected'))
    return result


def run_cell(config: dict, root: Path, *, case: str) -> dict:
    """Own fresh controls and collectors separately; never attach to an existing PID."""
    if case not in CASES:
        raise ValueError('unsupported native execution control')
    account = pwd.getpwnam(config['account'])
    if account.pw_uid == 0:
        raise ValueError('qualification subject must be unprivileged')
    root.mkdir(mode=0o700)
    cgroup = Path('/sys/fs/cgroup') / ('ambit-native-qualification-' + uuid.uuid4().hex)
    cgroup.mkdir()
    receipt = dict(run_id='native-' + uuid.uuid4().hex, source_host=socket.gethostname(),
        boot_id=Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
        producer_instance_id=str(uuid.uuid4()), target_cgroup_path=str(cgroup), scope_match='exact',
        process_binary_sha256=config['process_collector_sha256'],
        root_pid=None, root_exit_code=None, timed_out=False, fault_injected=False,
        subject_running_at_injection=False, observer_exits={}, observer_errors=[],
        collector_exit_codes={}, cleanup_complete=False, errors=[], declared_timeout_seconds=30)
    observers = {}
    subject = None
    deadline = None
    def populated():
        return 'populated 1' in (cgroup / 'cgroup.events').read_text()
    def cancel():
        (cgroup / 'cgroup.kill').write_text('1')
    try:
        if not (cgroup / 'cgroup.kill').is_file():
            raise ValueError('owned deadline cleanup unavailable')
        probe = subprocess.run([config['cgroup_probe'], '--cgroup', str(cgroup)],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=5, check=True)
        match = re.fullmatch(rb'ambit-cgroup-id-v0\.1 ([1-9][0-9]*)\n', probe.stdout)
        if match is None or probe.stderr:
            raise ValueError('invalid cgroup identity')
        receipt['target_cgroup_id'] = int(match[1])
        for index, name in enumerate(('process', 'success')):
            (root / name).mkdir(mode=0o700)
            read_fd, write_fd = os.pipe()
            try:
                commands = collector_commands(config, receipt, root, (write_fd, write_fd))
                with (root / name / 'stderr.raw').open('xb') as stderr:
                    observers[name] = subprocess.Popen(commands[index], stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL, stderr=stderr, pass_fds=(write_fd,))
            except BaseException:
                os.close(read_fd)
                raise
            finally:
                os.close(write_fd)
            token = _READY_TOKEN if name == 'process' else b'ready\n'
            if _read_ready(read_fd, 15) != token or observers[name].poll() is not None:
                raise ValueError(name + ' collector readiness failed')
        def prepare_subject():
            (cgroup / 'cgroup.procs').write_text(str(os.getpid()))
            os.initgroups(account.pw_name, account.pw_gid)
            os.setresgid(account.pw_gid, account.pw_gid, account.pw_gid)
            os.setresuid(account.pw_uid, account.pw_uid, account.pw_uid)
            os.chdir(account.pw_dir)
        command = ([config['true']] if case == 'host' else
            [config['apptainer'], 'exec', config['image'], '/bin/true'] if case == 'apptainer' else
            [sys.executable, '-I', '-S', '-c', "import os,time; os.write(1,b'before\\n'); time.sleep(2); os.write(1,b'after\\n')"])
        receipt['command'] = command
        with (root / 'stdout.raw').open('xb') as stdout, (root / 'stderr.raw').open('xb') as stderr:
            deadline = time.monotonic() + receipt['declared_timeout_seconds']
            subject = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr,
                preexec_fn=prepare_subject, env={'PATH': '/usr/bin:/bin', 'HOME': account.pw_dir,
                    'USER': account.pw_name, 'LOGNAME': account.pw_name, 'LANG': 'C'})
            receipt['root_pid'] = subject.pid
            receipt.update(monitor_subject(subject, observers, deadline=deadline, populated=populated, cancel=cancel,
                interrupt='success' if case == 'collector-failure' else None,
                interrupt_ready=lambda: (root / 'stdout.raw').read_bytes() == b'before\n'))
    except (KeyboardInterrupt, SystemExit):
        receipt['errors'].append('explicit-harness-cancellation')
        if subject is not None:
            cancel()
            receipt['root_exit_code'] = subject.wait(timeout=5)
    except Exception as exc:
        receipt['errors'].append(type(exc).__name__ + ': ' + str(exc))
    finally:
        # Even a post-release harness error waits to the original deadline.
        # Observer trouble is never a reason for early subject termination.
        if subject is not None:
            try:
                if subject.poll() is None or populated():
                    final = monitor_subject(subject, observers, deadline=deadline, populated=populated, cancel=cancel)
                    receipt['root_exit_code'] = final['root_exit_code']
                    receipt['timed_out'] = receipt['timed_out'] or final['timed_out']
                    receipt['observer_exits'].update(final['observer_exits'])
                    receipt['observer_errors'].extend(final['observer_errors'])
            except Exception as exc:
                receipt['errors'].append('subject finalization: ' + str(exc))
        # Stop success first: all its timestamps must be inside process capture.
        for name in ('success', 'process'):
            observer = observers.get(name)
            if observer is None:
                continue
            if observer.poll() is None:
                observer.terminate()
            try:
                receipt['collector_exit_codes'][name] = observer.wait(timeout=15)
            except subprocess.TimeoutExpired:
                observer.kill()
                receipt['collector_exit_codes'][name] = observer.wait(timeout=5)
                receipt['errors'].append(name + '-shutdown-timeout')
        try:
            # No subject exists if setup failed; no cgroup.kill on this path.
            cgroup.rmdir()
            receipt['cleanup_complete'] = True
        except OSError as exc:
            receipt['errors'].append('cleanup: ' + str(exc))
    (root / 'receipt.json').write_bytes(_canonical(receipt))
    return receipt


def _manifest(root: Path) -> bytes:
    rows = []
    for path in sorted(root.rglob('*')):
        if path.is_symlink():
            raise ValueError('linked qualification evidence')
        if path.is_file() and path != root / 'SHA256SUMS':
            if path.stat().st_size > 32 * 1024 * 1024:
                raise ValueError('oversized qualification evidence')
            rows.append(hashlib.sha256(path.read_bytes()).hexdigest() + '  ' + path.relative_to(root).as_posix() + '\n')
    return ''.join(rows).encode('ascii')


def verify(directory: Path, manifest_sha256: str) -> dict:
    """Recompute every control assessment from retained raw files and receipts."""
    if directory.is_symlink():
        raise ValueError('linked qualification root')
    marker = (directory / 'SHA256SUMS').read_bytes()
    if hashlib.sha256(marker).hexdigest() != manifest_sha256 or marker != _manifest(directory):
        raise ValueError('qualification manifest disagrees')
    report = json.loads((directory / 'report.json').read_bytes())
    cases = {case: assess_cell(directory / case, json.loads((directory / case / 'receipt.json').read_bytes()), case=case)
             for case in CASES}
    if report != _report(cases):
        raise ValueError('qualification semantic replay disagrees')
    if _manifest(directory) != marker:
        raise ValueError('qualification changed during replay')
    return {**report, 'manifest_sha256': manifest_sha256}


def _report(cases: dict) -> dict:
    if set(cases) != set(CASES):
        raise ValueError('qualification control set incomplete')
    return dict(schema_version=SCHEMA, scope='host-apptainer-two-source-and-collector-failure-controls',
        measurement_scope='paired-exec-occurrences-and-recorded-arguments-only',
        cases=cases, verification='pass' if all(v['passed'] for v in cases.values()) else 'fail',
        full_workflow_qualified=False, scientific_measurement=False, complete_G_established=False,
        production_failure_isolation_qualified=False, content_identity_established=False, image_identity_established=False)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest='action', required=True)
    run = actions.add_parser('run')
    run.add_argument('--configuration', type=Path, required=True)
    run.add_argument('--configuration-sha256', required=True)
    run.add_argument('--output', type=Path, required=True)
    replay = actions.add_parser('verify')
    replay.add_argument('--directory', type=Path, required=True)
    replay.add_argument('--manifest-sha256', required=True)
    args = parser.parse_args(argv)
    try:
        if args.action == 'verify':
            result = verify(args.directory, args.manifest_sha256)
        else:
            from .executable_exec_stop_diagnostic import _pinned
            from .production_native_run_evidence_cli import require_pinned_runtime
            if sys.platform != 'linux' or os.geteuid() != 0:
                raise ValueError('qualification requires trusted Linux administration')
            os.umask(0o077)
            payload = args.configuration.read_bytes()
            if hashlib.sha256(payload).hexdigest() != args.configuration_sha256:
                raise ValueError('qualification configuration digest disagrees')
            config = json.loads(payload)
            roles = ('runtime', 'python', 'process_collector', 'process_bpf', 'successful_exec',
                     'successful_exec_bpf', 'cgroup_probe', 'true', 'apptainer', 'starter')
            if set(config) != {'account', 'image', 'image_sha256', *roles, *(r + '_sha256' for r in roles)}:
                raise ValueError('qualification configuration fields disagree')
            require_pinned_runtime(Path(config['runtime']), config['runtime_sha256'])
            if Path(config['python']).resolve() != Path(sys.executable).resolve():
                raise ValueError('qualification interpreter disagrees')
            def pins():
                for role in roles:
                    _pinned(Path(config[role]), config[role + '_sha256'],
                            executable=role not in {'runtime', 'process_bpf', 'successful_exec_bpf'})
                if Path('/usr/libexec/apptainer/bin/starter-suid').exists():
                    raise ValueError('privileged starter outside control scope')
                image = subprocess.run(['/usr/sbin/runuser', '-u', config['account'], '--', '/usr/bin/sha256sum', '--', config['image']],
                    stdin=subprocess.DEVNULL, capture_output=True, timeout=90, check=True)
                if image.stderr or image.stdout.decode().split()[0] != config['image_sha256']:
                    raise ValueError('image pin disagrees')
            pins()
            if not args.output.is_absolute() or args.output.exists() or args.output.is_symlink():
                raise ValueError('fresh absolute qualification destination required')
            args.output.mkdir(mode=0o700)
            (args.output / 'configuration.json').write_bytes(payload)
            cases = {}
            for case in CASES:
                receipt = run_cell(config, args.output / case, case=case)
                cases[case] = assess_cell(args.output / case, receipt, case=case)
                if not receipt['cleanup_complete']:
                    raise ValueError('owned cleanup incomplete; remaining controls not started')
            pins()
            report = _report(cases)
            (args.output / 'report.json').write_bytes(_canonical(report))
            marker = _manifest(args.output)
            (args.output / 'SHA256SUMS').write_bytes(marker)
            for path in args.output.rglob('*'):
                if path.is_file(): path.chmod(0o400)
            result = verify(args.output, hashlib.sha256(marker).hexdigest())
        print(json.dumps(result, sort_keys=True))
        return 0 if result['verification'] == 'pass' else 2
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError) as exc:
        print('ambit-native-execution-qualification: ' + type(exc).__name__ + ': ' + str(exc), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
