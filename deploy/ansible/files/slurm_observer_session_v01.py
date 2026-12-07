"""Administrator-owned passive session setup; no workload execution interface.

Run from the documented Mac playbook. The separately pinned installed archive
supplies existing capture/release implementations. This driver is not put into
the measured policy environment and never accepts a task PID or job to cancel.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import runpy
import stat
import subprocess
import sys
import tempfile
import time


SESSION_PARENT = Path('/var/lib/ambit/observer-sessions')
SOCKET_PARENT = Path('/run/ambit-slurm-observer')
STACK = Path('/etc/slurm/plugstack.conf')
LEGACY = '2394e611361525af2b206d78ddb73f70b9f5e1562fe768713d9519e41f38ff57'


def canonical(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False) + '\n').encode()


def session_plan(session_id: str, release: dict) -> dict:
    if not isinstance(session_id, str) or re.fullmatch(r'obs-live-[a-z0-9-]{1,36}', session_id) is None:
        raise ValueError('invalid observer session ID')
    release_id = release['release_id']
    if not isinstance(release_id, str) or re.fullmatch('[0-9a-f]{64}', release_id) is None:
        raise ValueError('invalid observer release ID')
    root = SESSION_PARENT / session_id
    installed = Path('/opt/ambit/slurm-observer') / release_id
    profile = installed / 'capture-profile.json'
    pin = hashlib.sha256(canonical(release['capture_profile'])).hexdigest()
    # Each of the six existing sources has its own graceful wait and, on
    # timeout, a bounded final reap. Preserve room for final evidence closure.
    stop_grace = 6 * (release['capture_profile']['stop_timeout_seconds'] + 5) + 30
    runtime_max = 7500
    if release['capture_profile']['schema_version'] == 'ambit.slurm-observer-capture-profile/v0.4':
        policy = release['capture_profile']['storage']
        stop_grace += (6 * (release['capture_profile']['stop_timeout_seconds'] + policy['worker_stop_seconds'] + 5)
            + policy['delivery_grace_seconds'] + policy['workers'] * (policy['worker_stop_seconds'] + 5))
        runtime_max = release['capture_profile']['maximum_seconds'] + stop_grace + 60
    bootstrap = 'import runpy,sys; sys.path.insert(0,sys.argv.pop(1)); runpy.run_module(sys.argv.pop(1),run_name="__main__")'
    prefix = ['/usr/bin/python3.10', '-I', '-S', '-c', bootstrap, str(installed / 'runtime.pyz')]
    notice_seconds = 7200
    if release['capture_profile'].get('source_selection') == 'filesystem-attribution-v1':
        notice_seconds = max(notice_seconds, release['capture_profile']['maximum_seconds'])
    commands = {
        'capture': prefix + ['src.ambit.slurm_observer_capture', '--profile', str(profile),
            '--profile-sha256', pin, '--session-id', session_id, '--output', str(root / 'capture')],
        'notices': prefix + ['src.ambit.slurm_observer_service', '--socket', str(SOCKET_PARENT / 's'),
            '--output', str(root / 'notices'), '--maximum-bytes', '67108864', '--maximum-seconds', str(notice_seconds)],
    }
    if 'observed_cgroup' in release['capture_profile']:
        from src.ambit.observed_cgroup_scope import notice_job_filter
        job = notice_job_filter(release['capture_profile']['observed_cgroup'])
        commands['notices'].extend(('--observed-job-id', str(job)))
    if session_id.startswith('obs-live-e2-p100-'):
        adapter_root = Path(__file__).resolve().parent
        for name in ('isc_poll100.py', 'poll100.so'):
            safe_read(adapter_root/name)
        commands['capture'] = ['/usr/bin/python3.10', '-I', '-S', '-B', str(adapter_root/'isc_poll100.py'),
                               str(installed/'runtime.pyz'), *commands['capture'][7:]]
    def quote(value):
        if '\n' in value or '\0' in value:
            raise ValueError('invalid service argument')
        return '"' + value.replace('\\', '\\\\').replace('"', '\\"').replace('%', '%%') + '"'
    units = {}
    recording = release['capture_profile'].get('recording_policy')
    cpu_setting = ''
    if recording is not None:
        from src.ambit.observer_capture_storage import decode_recording_policy
        recording = decode_recording_policy(recording)
        cpu_setting = 'CPUAffinity=' + ' '.join(map(str, recording['cpu_affinity'])) + '\n'
    for role, command in commands.items():
        units[role] = ('[Unit]\nDescription=AMBIT independent observer ' + role + '\n'
            '[Service]\nType=simple\nUser=root\nGroup=root\nUMask=0077\n'
            # TERM goes only to the owner, which closes its six children in
            # order. Systemd may KILL remaining observer children after the
            # complete bounded owner cleanup allowance; work is in other units.
            'Restart=no\nKillMode=mixed\nTimeoutStopSec=' + str(stop_grace) + '\nRuntimeMaxSec=' + str(runtime_max) + '\n'
            + cpu_setting +
            'StandardOutput=append:' + str(root / (role + '-owner.log')) + '\n'
            'StandardError=append:' + str(root / (role + '-owner.stderr')) + '\n'
            'ExecStart=' + ' '.join(quote(item) for item in command) + '\n')
    result = dict(session_id=session_id, release_id=release_id, root=str(root), commands=commands,
        units=units, unit_names={role: 'ambit-' + session_id + '-' + role + '.service' for role in units},
        candidate=release['plugstack'], stop_timeout_seconds=stop_grace, scientific_measurement=False)
    if session_id.startswith('obs-live-e2-p100-'):
        result['storage_prefix'] = prefix
        channel = runpy.run_path(str(adapter_root/'isc_poll100.py'))['source_override'](session_id)
        if channel is not None:
            result['only_source'] = channel
    if release['capture_profile']['schema_version'] == 'ambit.slurm-observer-capture-profile/v0.4':
        result['setup_timeout_seconds'] = 12 * release['capture_profile']['readiness_timeout_seconds'] + 30
    return result


def safe_read(path: Path, *, maximum: int = 67108864) -> bytes:
    """Bootstrap reads need root custody before importing the installed archive."""
    if not path.is_absolute() or '..' in path.parts:
        raise ValueError('invalid protected path')
    parent = os.open('/', os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    fd = -1
    try:
        for part in path.parts[1:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
            os.close(parent); parent = child
            info = os.fstat(parent)
            if info.st_uid != 0 or info.st_mode & 0o022:
                raise ValueError('unsafe observer ancestry')
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        before = os.fstat(fd)
        if (not stat.S_ISREG(before.st_mode) or before.st_uid != 0 or before.st_nlink != 1
                or before.st_mode & 0o022 or not 0 <= before.st_size <= maximum):
            raise ValueError('unsafe observer file')
        with os.fdopen(os.dup(fd), 'rb') as stream:
            result = stream.read(maximum + 1)
        def identity(info):
            return (info.st_dev, info.st_ino, info.st_size, info.st_mode, info.st_uid,
                    info.st_nlink, info.st_mtime_ns, info.st_ctime_ns)
        if (identity(before) != identity(os.fstat(fd)) or
                identity(before) != identity(os.stat(path.name, dir_fd=parent, follow_symlinks=False))
                or len(result) != before.st_size):
            raise ValueError('observer file changed during read')
        return result
    finally:
        if fd >= 0:
            os.close(fd)
        os.close(parent)


def write_new(path: Path, payload: bytes, mode: int = 0o400) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(payload); stream.flush()
        os.fchmod(stream.fileno(), mode); os.fsync(stream.fileno())


def replace_stack(path: Path, expected: bytes, replacement: bytes, *, trusted_uid: int = 0,
                  service_owner: tuple[int, int] | None = None) -> None:
    from src.ambit.slurm_observer_deployment import read_active_stack
    def read():
        return read_active_stack(path, trusted_uid=trusted_uid, service_directory_owner=service_owner)
    if read() != expected:
        raise ValueError('managed stack changed; refusing overwrite')
    if expected == replacement:
        return
    fd, name = tempfile.mkstemp(prefix='.ambit-observer-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(replacement); stream.flush()
            os.fchmod(stream.fileno(), 0o444); os.fsync(stream.fileno())
        if read() != expected:
            raise ValueError('managed stack changed during switch')
        os.replace(name, path)
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
        if read() != replacement:
            raise ValueError('managed stack switch verification failed')
    finally:
        if os.path.lexists(name):
            os.unlink(name)


def command(argv: list[str], *, timeout: int = 15) -> str:
    result = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                            timeout=timeout, env={'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8'})
    if result.returncode:
        raise ValueError('administrative command failed: ' + argv[0] + ' ' + result.stderr[:1024])
    return result.stdout


def require_active(properties: dict) -> int:
    if properties.get('ActiveState') != 'active':
        raise ValueError('observer service is not active')
    pid = int(properties.get('MainPID', '0'))
    if pid <= 1:
        raise ValueError('observer service has no live owner')
    return pid


def owner_pid(plan: dict, role: str) -> int:
    output = command(['/usr/bin/systemctl', 'show', plan['unit_names'][role],
                      '--property=ActiveState,MainPID'])
    pid = require_active(dict(line.split('=', 1) for line in output.splitlines() if '=' in line))
    actual = Path('/proc/' + str(pid) + '/cmdline').read_bytes().rstrip(b'\0').split(b'\0')
    if actual != [os.fsencode(value) for value in plan['commands'][role]]:
        raise ValueError('observer unit owner command disagrees')
    return pid


def check_ready(plan: dict, release: dict) -> dict:
    root = Path(plan['root'])
    owners = {role: owner_pid(plan, role) for role in plan['units']}
    continuous = release['capture_profile']['schema_version'] == 'ambit.slurm-observer-capture-profile/v0.4'
    # The atomic v0.4 ready checkpoint follows all startup checks. Binding-file
    # publication alone is an earlier checkpoint and must never release work.
    storage_ready = (json.loads(safe_read(root / 'capture/capture-ready.json', maximum=65536))
        if continuous else None)
    binding = json.loads(safe_read(root / 'capture/binding.json', maximum=65536))
    all_roles = {'process': 'process_collector', 'success': 'successful_exec_collector',
             'filesystem': 'filesystem_collector', 'network-dns': 'network_dns_collector',
             'network-connect': 'network_connect_shutdown_collector',
             'network-transfer': 'network_lifecycle_transfer_collector'}
    channels = tuple(all_roles)
    if 'source_selection' in release['capture_profile']:
        from src.ambit.slurm_observer_capture import capture_channels
        channels = capture_channels(release['capture_profile'])
    if (channel := plan.get('only_source')) is not None:
        if channel not in channels:
            raise ValueError('single source is outside the pinned release')
        channels = (channel,)
    roles = {channel: all_roles[channel] for channel in channels}
    if (binding['session_id'] != plan['session_id'] or binding['source_host'] != os.uname().nodename
            or binding['boot_id'] != Path('/proc/sys/kernel/random/boot_id').read_text().strip()
            or binding['capture_cgroup'] != release['capture_profile']['capture_cgroup']
            or set(binding['collector_pids']) != set(roles)
            or len(set(binding['collector_pids'].values())) != len(roles)
            or (root / 'capture/terminal.json').exists()):
        raise ValueError('observer live binding disagrees')
    if 'observed_cgroup' in release['capture_profile']:
        from src.ambit.observed_cgroup_scope import verify_scope
        verify_scope(release['capture_profile']['observed_cgroup'],path=binding['capture_cgroup'],
                     host=binding['source_host'],boot_id=binding['boot_id'],cgroup_id=binding['target_cgroup_id'])
    children = {}
    for channel, role in roles.items():
        pid = binding['collector_pids'][channel]
        if type(pid) is not int or pid <= 1:
            raise ValueError('invalid owned collector PID')
        proc = Path('/proc') / str(pid)
        before = (proc / 'stat').read_text()
        fields = before[before.rindex(')') + 2:].split()
        actual = (proc / 'exe').stat()
        expected = Path(release['capture_profile'][role]).stat()
        if (int(fields[1]) != owners['capture'] or fields[0] in ('Z', 'X')
                or (actual.st_dev, actual.st_ino) != (expected.st_dev, expected.st_ino)
                or before.rsplit(') ', 1)[1].split()[19] !=
                   (proc / 'stat').read_text().rsplit(') ', 1)[1].split()[19]):
            raise ValueError('native collector ownership disagrees')
        children[channel] = dict(pid=pid, start_ticks=int(fields[19]))
    endpoint = (SOCKET_PARENT / 's').lstat()
    if not stat.S_ISSOCK(endpoint.st_mode) or endpoint.st_uid != 0 or stat.S_IMODE(endpoint.st_mode) != 0o600:
        raise ValueError('observer notice endpoint is unavailable')
    if continuous:
        verify_storage_ready(plan, release, binding, storage_ready, owners['capture'])
    recording = release['capture_profile'].get('recording_policy')
    if recording is not None:
        desired = recording['cpu_affinity']
        if binding.get('observer_cpu_affinity') != desired or binding.get('observer_cpu_affinity_source') != 'live-linux':
            raise ValueError('observer CPU allowance binding disagrees')
        for pid in (*owners.values(), *binding['collector_pids'].values()):
            if sorted(os.sched_getaffinity(pid)) != desired:
                raise ValueError('observer owner or collector CPU allowance disagrees')
    result = dict(session_id=plan['session_id'], owners=owners, collectors=children,
                verification='setup-ready-not-source-semantic-qualification',
                scientific_measurement=False)
    if 'source_selection' in release['capture_profile']:
        excluded = tuple(channel for channel in all_roles if channel not in roles)
        executables = {Path(release['capture_profile'][all_roles[channel]]).name for channel in excluded}
        for path in Path('/proc').glob('[0-9]*/exe'):
            try:
                executable = Path(os.readlink(path)).name.removesuffix(' (deleted)')
            except (FileNotFoundError, ProcessLookupError, PermissionError):
                continue
            if executable in executables:
                raise ValueError('excluded network collector is live on the host')
        result.update(enabled_sources=list(channels), disabled_sources=list(excluded), excluded_network_collectors_live=False)
    return result


def verify_storage_ready(plan: dict, release: dict, binding: dict, checkpoint: dict, owner: int) -> None:
    """Recheck only owned observer actors, never a Slurm job or workflow."""
    profile = release['capture_profile']
    if (channel := plan.get('only_source')) is not None:
        profile = dict(profile, source_selection=f'd3d-only-{channel}-v1')
    if (checkpoint.get('schema_version') != 'ambit.slurm-observer-capture-ready/v0.1'
            or binding.get('schema_version') != 'ambit.slurm-observer-capture-session/v0.4'
            or checkpoint.get('capture_owner_pid') != owner
            or checkpoint.get('binding_sha256') != hashlib.sha256(canonical(binding)).hexdigest()
            or checkpoint.get('profile_sha256') != hashlib.sha256(canonical(profile)).hexdigest()
            or checkpoint.get('measurement_complete') is not False
            or set(checkpoint.get('recording_readers', {})) != set(binding['collector_pids'])
            or len(checkpoint.get('delivery_workers', [])) != profile['storage']['workers']):
        raise ValueError('continuous storage readiness binding disagrees')
    root = Path(plan['root']) / 'capture'
    actors = [(actor, 'src.ambit.observer_recording_worker', root / channel / 'recording-configuration.json')
        for channel, actor in checkpoint['recording_readers'].items()]
    actors += [(actor, 'src.ambit.observer_delivery_worker', root / 'storage-delivery-configuration.json')
        for actor in checkpoint['delivery_workers']]
    seen = set(binding['collector_pids'].values()) | {owner}
    storage_prefix = plan.get('storage_prefix', plan['commands']['capture'][:6])
    for actor, module, configuration in actors:
        pid, argv = actor['pid'], actor['command']
        if (type(pid) is not int or pid <= 1 or pid in seen or not isinstance(argv, list)
                or argv[:6] != storage_prefix or argv[6:7] != [module]):
            raise ValueError('invalid storage actor identity or command')
        seen.add(pid)
        tail = argv[7:]
        if len(tail) % 2 or len(set(tail[::2])) != len(tail[::2]):
            raise ValueError('invalid storage actor arguments')
        options = dict(zip(tail[::2], tail[1::2]))
        expected = {'--configuration', '--configuration-sha256', '--trusted-uid'}
        expected |= {'--record-fd', '--ready-fd'} if 'recording_worker' in module else {'--report'}
        if 'delivery_worker' in module and '--ready-fd' in options:
            expected.add('--ready-fd')
        if 'delivery_worker' in module and '--new-streams-after' in options:
            expected.add('--new-streams-after')
            boundary = options['--new-streams-after']
            if not re.fullmatch(r'(?:0|[1-9][0-9]{0,18})', boundary) or int(boundary) >= 2**63:
                raise ValueError('invalid storage actor stream boundary')
        recording = profile.get('recording_policy')
        if ('recording_worker' in module and configuration.parent.name == 'filesystem'
                and recording is not None and recording['filesystem_prefetch_bytes'] == 0):
            expected.add('--prefetch-bytes')
            if options.get('--prefetch-bytes') != '0':
                raise ValueError('filesystem recording prefetch disagrees with operator policy')
        if '--ready-fd' in options and (not options['--ready-fd'].isdigit() or int(options['--ready-fd']) < 3):
            raise ValueError('invalid storage readiness descriptor')
        if (set(options) != expected or options['--configuration'] != str(configuration)
                or options['--configuration-sha256'] != hashlib.sha256(safe_read(configuration)).hexdigest()
                or options['--trusted-uid'] != '0'):
            raise ValueError('storage actor configuration disagrees')
        proc = Path('/proc') / str(pid)
        before = (proc / 'stat').read_text()
        fields = before[before.rindex(')') + 2:].split()
        actual = (proc / 'exe').stat()
        python = Path(plan['commands']['capture'][0]).stat()
        command_line = (proc / 'cmdline').read_bytes().rstrip(b'\0').split(b'\0')
        if (int(fields[1]) != owner or fields[0] in ('Z', 'X')
                or (actual.st_dev, actual.st_ino) != (python.st_dev, python.st_ino)
                or command_line != [os.fsencode(value) for value in argv]
                or before.rsplit(') ', 1)[1].split()[19] !=
                    (proc / 'stat').read_text().rsplit(') ', 1)[1].split()[19]):
            raise ValueError('storage actor is not the live owned process')
        if recording is not None and sorted(os.sched_getaffinity(pid)) != recording['cpu_affinity']:
            raise ValueError('storage actor CPU allowance disagrees')


def require_reviewed_stack(original: bytes, plan: dict, *, previous_release: dict | None = None) -> None:
    """Previous manifests must first be root-verified by the operator entry point."""
    from src.ambit.slurm_observer_deployment import optional_stack
    from src.ambit.observed_cgroup_scope import notice_job_filter
    if previous_release is not None:
        previous_id=previous_release.get('release_id')
        if (not isinstance(previous_id,str) or re.fullmatch('[0-9a-f]{64}',previous_id) is None
                or previous_release.get('schema_version') not in
                    ('ambit.slurm-observer-release/v0.1', 'ambit.slurm-observer-release/v0.2')):
            raise ValueError('invalid reviewed previous release')
        job = notice_job_filter(previous_release.get('capture_profile', {}).get('observed_cgroup'))
        expected=optional_stack(Path('/opt/ambit/slurm-observer')/previous_id/'observer.so', observed_job_id=job)
        if previous_release.get('plugstack')!=expected.decode() or original!=expected:
            raise ValueError('installed configuration disagrees with reviewed previous release')
    elif hashlib.sha256(original).hexdigest()!=LEGACY and original!=plan['candidate'].encode():
        raise ValueError('unreviewed installed AMBIT configuration')


def prepare(plan: dict, release: dict, service_owner: tuple[int, int], *, previous_release: dict | None = None) -> dict:
    from src.ambit.slurm_observer_deployment import read_active_stack
    from src.ambit.slurm_observer_service import _directory
    for parent in (SESSION_PARENT, SOCKET_PARENT, Path('/etc/systemd/system')):
        fd = _directory(parent, 0); os.close(fd)
    if stat.S_IMODE(SOCKET_PARENT.stat().st_mode) != 0o700:
        raise ValueError('observer endpoint directory must be private')
    original = read_active_stack(STACK, service_directory_owner=service_owner)
    require_reviewed_stack(original,plan,previous_release=previous_release)
    if os.path.lexists(SOCKET_PARENT / 's'):
        raise ValueError('another notice receiver already owns the endpoint')
    root = Path(plan['root'])
    root.mkdir(mode=0o700)
    write_new(root / 'plan.json', canonical(plan))
    write_new(root / 'original-plugstack.conf', original)
    if previous_release is not None:
        write_new(root/'previous-release.json',canonical(previous_release))
    write_new(SOCKET_PARENT / 'owner.json', canonical({'session_id': plan['session_id']}))
    for role, payload in plan['units'].items():
        write_new(Path('/etc/systemd/system') / plan['unit_names'][role], payload.encode(), 0o444)
    return dict(session_id=plan['session_id'], verification='prepared-not-activated',
                previous_release_id=None if previous_release is None else previous_release['release_id'])


def cleanup(plan: dict, service_owner: tuple[int, int], *, restore: bool) -> dict:
    from src.ambit.slurm_observer_deployment import read_active_stack
    root = Path(plan['root'])
    if not (root / 'plan.json').exists():
        return dict(session_id=plan['session_id'], verification='no-prepared-session')
    if safe_read(root / 'plan.json', maximum=65536) != canonical(plan):
        raise ValueError('session plan changed; refusing cleanup')
    if restore and (root / 'original-plugstack.conf').exists():
        original = safe_read(root / 'original-plugstack.conf', maximum=65536)
        current = read_active_stack(STACK, service_directory_owner=service_owner)
        if current != original:
            replace_stack(STACK, plan['candidate'].encode(), original, service_owner=service_owner)
    for role, name in plan['unit_names'].items():
        unit = Path('/etc/systemd/system') / name
        if not unit.exists():
            continue
        if safe_read(unit, maximum=65536) != plan['units'][role].encode():
            raise ValueError('unit configuration changed; refusing stop')
        output = command(['/usr/bin/systemctl', 'show', name, '--property=MainPID'])
        pid = int(output.strip().partition('=')[2] or '0')
        if pid:
            owner_pid(plan, role)
        command(['/usr/bin/systemctl', 'stop', name], timeout=plan['stop_timeout_seconds'] + 15)
    owner = SOCKET_PARENT / 'owner.json'
    if owner.exists() and safe_read(owner, maximum=4096) == canonical({'session_id': plan['session_id']}):
        if os.path.lexists(SOCKET_PARENT / 's'):
            raise ValueError('notice endpoint still exists; ownership retained')
        owner.unlink()
    return dict(session_id=plan['session_id'], verification='owned-observers-stopped',
                restored=restore, workload_signals_sent=0, evidence_retained=True)


def verified_previous_release(root: Path, runtime_pin: str) -> dict:
    archive = root / 'runtime.pyz'
    if hashlib.sha256(safe_read(archive)).hexdigest() != runtime_pin:
        raise ValueError('reviewed previous runtime pin disagrees')
    # Releases can differ in their capture-profile formats. Use the reviewed
    # verifier that published this manifest in a fresh interpreter.
    verify = ('import json,sys; from pathlib import Path; sys.path.insert(0,sys.argv[1]); '
              'from src.ambit.slurm_observer_release import verify_release; '
              'print(json.dumps(verify_release(Path(sys.argv[2]))))')
    result = json.loads(subprocess.check_output(
        [sys.executable, '-I', '-S', '-B', '-c', verify, str(archive), str(root)], timeout=60))
    if result['release_id'] != root.name or result['artifacts']['runtime.pyz'] != runtime_pin:
        raise ValueError('reviewed previous release identity disagrees')
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('prepare', 'ready', 'check', 'activate', 'rollback', 'stop'))
    parser.add_argument('--session-id', required=True)
    parser.add_argument('--release-id', required=True)
    parser.add_argument('--runtime-sha256', required=True)
    parser.add_argument('--previous-release-id')
    parser.add_argument('--previous-runtime-sha256')
    args = parser.parse_args(argv)
    if os.geteuid() != 0 or sys.platform != 'linux':
        parser.error('Linux root operator required')
    if not re.fullmatch('[0-9a-f]{64}', args.release_id) or not re.fullmatch('[0-9a-f]{64}', args.runtime_sha256):
        parser.error('exact release/runtime pins required')
    if (bool(args.previous_release_id)!=bool(args.previous_runtime_sha256)
            or (args.previous_release_id is not None and
                (args.action!='prepare' or re.fullmatch('[0-9a-f]{64}',args.previous_release_id) is None
                 or re.fullmatch('[0-9a-f]{64}',args.previous_runtime_sha256) is None))):
        parser.error('prepare upgrades require both exact previous release/runtime pins')
    installed = Path('/opt/ambit/slurm-observer') / args.release_id
    if hashlib.sha256(safe_read(installed / 'runtime.pyz')).hexdigest() != args.runtime_sha256:
        raise ValueError('installed runtime pin disagrees')
    sys.path.insert(0, str(installed / 'runtime.pyz'))
    from src.ambit.slurm_observer_release import verify_release
    release = verify_release(installed)
    plan = session_plan(args.session_id, release)
    slurm = pwd.getpwnam('slurm')
    service_owner = (slurm.pw_uid, slurm.pw_gid)
    if service_owner != (128, 128):
        raise ValueError('reviewed Slurm directory owner changed')
    if args.action == 'prepare':
        previous=None
        if args.previous_release_id is not None:
            previous_root=Path('/opt/ambit/slurm-observer')/args.previous_release_id
            previous=verified_previous_release(previous_root, args.previous_runtime_sha256)
        result = prepare(plan, release, service_owner,previous_release=previous)
    else:
        root = Path(plan['root'])
        if args.action in ('rollback', 'stop'):
            result = cleanup(plan, service_owner, restore=args.action == 'rollback')
        else:
            if safe_read(root / 'plan.json', maximum=65536) != canonical(plan):
                raise ValueError('session plan changed')
            if args.action == 'check':
                from src.ambit.slurm_observer_deployment import read_active_stack
                if read_active_stack(STACK, service_directory_owner=service_owner) != plan['candidate'].encode():
                    raise ValueError('optional hook is not the selected installed configuration')
                result = check_ready(plan, release)
            elif args.action == 'ready':
                deadline = time.monotonic() + plan.get('setup_timeout_seconds', 225)
                while True:
                    try:
                        result = check_ready(plan, release)
                        break
                    except FileNotFoundError:
                        if time.monotonic() >= deadline:
                            raise ValueError('observer setup readiness timed out')
                        time.sleep(0.25)
                write_new(root / 'ready.json', canonical(result))
            else:
                check_ready(plan, release)
                # This is an operator deployment check before release, never
                # a prerequisite attached to ordinary Slurm submissions.
                if command(['/usr/bin/squeue', '--noheader', '--format=%i']).strip():
                    raise ValueError('Slurm work is queued/running; refusing configuration switch')
                original = safe_read(root / 'original-plugstack.conf', maximum=65536)
                replace_stack(STACK, original, plan['candidate'].encode(), service_owner=service_owner)
                result = dict(session_id=args.session_id, verification='optional-hook-selected',
                              scientific_measurement=False, workload_signals_sent=0)
                write_new(root / 'activated.json', canonical(result))
    result['operator_driver_sha256'] = hashlib.sha256(safe_read(Path(__file__))).hexdigest()
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
