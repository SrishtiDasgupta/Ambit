"""White Lion native hook controls, with exact temporary configuration rollback.

This is an administrative qualification driver, never a workload launcher API.
It owns one exclusive bounded allocation and receiver children. It does not arm
kernel collectors, change worker environments or establish full graph coverage.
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
        '/bin/true')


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


def check_work(output: str, job: int, host: str) -> set[tuple[int, int]]:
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
                  *, job: int) -> int:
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
        if notice['argv_status'] != 'complete' or notice['argv_hex'] != [x.encode().hex() for x in ['/bin/sh', '-c', WORK]]:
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


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--id', required=True)
    parser.add_argument('--plugin', type=Path, required=True)
    parser.add_argument('--plugin-sha256', required=True)
    parser.add_argument('--runtime', type=Path, required=True)
    parser.add_argument('--runtime-sha256', required=True)
    parser.add_argument('--slurm-config-uid', required=True, type=int)
    parser.add_argument('--slurm-config-gid', required=True, type=int)
    args = parser.parse_args()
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
    current = LEGACY_STACK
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
    result['original_plugstack_sha256'] = LEGACY_SHA256
    result['reviewed_slurm_config_directory'] = {'path': str(stack.parent),
        'uid': args.slurm_config_uid, 'gid': args.slurm_config_gid, 'mode': '0755'}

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
        if read_stack(stack) != LEGACY_STACK or hashlib.sha256(LEGACY_STACK).hexdigest() != LEGACY_SHA256:
            raise ValueError('installed plugstack is not the exact reviewed AMBIT-only file')
        (root / 'plugstack.before').write_bytes(LEGACY_STACK)
        rc, _, _ = command('slurm-version', ['/usr/bin/srun', '--version'])
        if rc:
            raise ValueError('installed Slurm version is unavailable')
        rc, _, _ = command('slurm-configuration', ['/usr/bin/scontrol', 'show', 'config'])
        if rc:
            raise ValueError('installed Slurm configuration is unavailable')
        rc, queue, _ = command('initial-queue', ['/usr/bin/squeue', '--noheader', '--nodelist=' + host, '--format=%i'])
        if rc or queue.strip():
            raise ValueError('node is busy; no configuration change permitted')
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
                rc, output, _ = command(case, ['/usr/bin/srun', '--jobid=' + str(job), '--nodes=1',
                    '--ntasks=2', '--mpi=none', '--time=00:00:30', '--chdir=/',
                    '/bin/sh', '-c', WORK], user=True, timeout=45)
                rows = check_work(output, job, host)
                if rc:
                    raise ValueError('native work failed; observer continuation not qualified')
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
                        entry_count = audit_entries(records, rows, host, boot, job=job)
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
        rc, _, _ = command('declared-work-failure', ['/usr/bin/srun', '--jobid=' + str(job), '--nodes=1',
            '--ntasks=2', '--mpi=none', '--time=00:00:30', '--chdir=/', '/bin/sh', '-c', 'exit 7'], user=True, timeout=45)
        if rc != 7:
            raise ValueError('declared native failure was not preserved')
        result['declared_work_failure_returncode'] = rc
        successful_steps = {case['step_id'] for case in result['cases']}
        if len(successful_steps) != 6:
            raise ValueError('native control step identities were reused')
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
        try:
            if current != LEGACY_STACK:
                replace_stack(stack, current, LEGACY_STACK, trusted_parents=trusted_parents)
            result['plugstack_restored'] = read_stack(stack) == LEGACY_STACK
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
        save(root / 'qualification.json', result)
        seal_controls(root)
        os.close(lock)
    print(json.dumps(result, sort_keys=True))
    return 0 if result['verification'] == 'pass' else 65


if __name__ == '__main__':
    raise SystemExit(main())
