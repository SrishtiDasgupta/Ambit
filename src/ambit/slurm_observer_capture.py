"""Pre-armed observer-owned process, successful-exec and filesystem collectors.

The capture scope is an explicit existing cgroup subtree, not an inferred job.
This owner has no workload handle, launch callback, rank-notice dependency,
permission producer, cgroup mutation or job cancellation interface. Raw source
schemas stay unchanged; their run_id labels the capture session, not a workflow.
"""
from __future__ import annotations

import argparse
from collections.abc import Callable
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import sys
import time
import uuid

from .process_channel_runtime_linux import _read_ready, _READY_TOKEN
from .slurm_observer_service import ObserverNoticeStorageError, _directory, _canonical
from .filesystem_channel_runtime import (
    FilesystemChannelCollectorLaunchRequest, FilesystemChannelRuntimeConfiguration,
    FilesystemChannelPlatformIdentity, _context as filesystem_context,
    _runtime_provenance as filesystem_provenance, _publish as publish_filesystem_metadata,
)
from .filesystem_channel_runtime_linux import (
    collector_command as filesystem_collector_command,
    FilesystemChannelLinuxSystem, FilesystemChannelLinuxSystemConfiguration,
)
from .storage.jsonl_filesystem_sensor_records import encode_filesystem_sensor_record


PROFILE = 'ambit.slurm-observer-capture-profile/v0.2'
SCHEMA = 'ambit.slurm-observer-capture-session/v0.2'
READY = b'ambit-slurm-observer-capture-ready-v0.2\n'
_ROLES = ('process_collector', 'process_bpf', 'successful_exec_collector',
          'successful_exec_bpf', 'filesystem_collector', 'filesystem_bpf', 'cgroup_probe')
_CHANNELS = ('process', 'success', 'filesystem')
_READY_TOKENS = {'process': _READY_TOKEN, 'success': b'ready\n', 'filesystem': b'1'}
_BOUNDS = {'maximum_seconds': (1, 86400), 'maximum_output_bytes': (1, 268435456),
           'readiness_timeout_seconds': (1, 60), 'stop_timeout_seconds': (1, 60)}


def decode_capture_profile(payload: bytes) -> dict[str, object]:
    """Decode a closed operator profile, never workflow-provided configuration."""
    try:
        value = json.loads(payload)
    except (ValueError, UnicodeError) as error:
        raise ValueError('invalid passive capture profile') from error
    keys = {'schema_version', 'cluster_name', 'capture_cgroup', *_BOUNDS, *_ROLES,
            *(role + '_sha256' for role in _ROLES)}
    if (not isinstance(value, dict) or set(value) != keys or _canonical(value) != payload
            or value['schema_version'] != PROFILE):
        raise ValueError('invalid passive capture profile schema or encoding')
    if not isinstance(value['cluster_name'], str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,127}', value['cluster_name']):
        raise ValueError('invalid passive capture cluster')
    for name in ('capture_cgroup', *_ROLES):
        path = value[name]
        if (not isinstance(path, str) or not path.startswith('/') or '\0' in path
                or str(Path(path)) != path or '..' in Path(path).parts or path == '/'):
            raise ValueError('invalid passive capture artifact or cgroup path')
    for role in _ROLES:
        if not isinstance(value[role + '_sha256'], str) or not re.fullmatch('[0-9a-f]{64}', value[role + '_sha256']):
            raise ValueError('invalid passive capture artifact pin')
    for name, (minimum, maximum) in _BOUNDS.items():
        if type(value[name]) is not int or not minimum <= value[name] <= maximum:
            raise ValueError('invalid passive capture operating bound')
    return value


def _file(path: Path, uid: int, *, maximum: int = 67108864, read: bool = False,
          allow_empty: bool = False) -> bytes | str:
    parent = _directory(path.parent, uid)
    fd = -1
    try:
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent)
        before = os.fstat(fd)
        if (not stat.S_ISREG(before.st_mode) or before.st_uid != uid or before.st_nlink != 1
                or before.st_mode & 0o022 or not (0 if allow_empty else 1) <= before.st_size <= maximum):
            raise ValueError('unsafe passive capture artifact or profile')
        digest = hashlib.sha256()
        chunks = []
        while True:
            block = os.read(fd, 1048576)
            if not block:
                break
            digest.update(block)
            if read:
                chunks.append(block)
        def identity(info):
            return (info.st_dev, info.st_ino, info.st_uid, info.st_gid, info.st_mode,
                    info.st_nlink, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
        if identity(before) != identity(os.fstat(fd)) or identity(before) != identity(os.stat(path.name, dir_fd=parent, follow_symlinks=False)):
            raise ValueError('passive capture artifact changed during read')
        return b''.join(chunks) if read else digest.hexdigest()
    finally:
        if fd >= 0:
            os.close(fd)
        os.close(parent)


def _check_artifacts(profile: dict[str, object], uid: int) -> None:
    for role in _ROLES:
        path = Path(profile[role])
        if (_file(path, uid) != profile[role + '_sha256']
                or (not role.endswith('_bpf') and not os.access(path, os.X_OK))):
            raise ValueError('passive capture artifact changed or is not executable')


def collector_commands(profile: dict[str, object], binding: dict[str, object], root: Path,
                       ready_fd: int) -> dict[str, list[str]]:
    """Use the existing descendant-scope CLIs, without any per-rank input."""
    common = ['--target-cgroup', str(profile['capture_cgroup']), '--scope', 'descendants',
              '--ring-capacity-bytes', '4194304', '--ready-fd', str(ready_fd),
              '--partial-name', 'events.jsonl.partial', '--final-name', 'events.jsonl']
    return {
        'process': [str(profile['process_collector']), '--bpf-object', str(profile['process_bpf']),
            '--cluster', str(profile['cluster_name']), '--drain-interval-us', '1000',
            '--output-directory', str(root / 'process'), *common],
        'success': [str(profile['successful_exec_collector']), '--bpf-object', str(profile['successful_exec_bpf']),
            '--run-id', str(binding['session_id']), '--source-host', str(binding['source_host']),
            '--boot-id', str(binding['boot_id']), '--producer-instance-id', str(binding['producer_instance_id']),
            '--poll-ms', '10', '--output-directory', str(root / 'success'), *common],
        'filesystem': list(filesystem_collector_command(FilesystemChannelCollectorLaunchRequest(
            executable=Path(profile['filesystem_collector']), bpf_object=Path(profile['filesystem_bpf']),
            target_cgroup=Path(profile['capture_cgroup']), target_cgroup_id=binding['target_cgroup_id'],
            ring_capacity_bytes=262144, drain_interval_microseconds=1000,
            raw_output=root / 'filesystem/filesystem.raw',
            terminal_output=root / 'filesystem/collector-terminal.json',
            stderr_output=root / 'filesystem/collector.stderr'), ready_fd)),
    }


def _write(path: Path, value: object) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(_canonical(value))
        stream.flush()
        os.fsync(stream.fileno())


def _members(root: Path, uid: int) -> list[Path]:
    paths = []
    for path in sorted(root.rglob('*')):
        info = path.lstat()
        if (info.st_uid != uid or info.st_mode & 0o022 or stat.S_ISLNK(info.st_mode)
                or not (stat.S_ISDIR(info.st_mode) or (stat.S_ISREG(info.st_mode) and info.st_nlink == 1))):
            raise ValueError('passive capture output changed or contains an unsafe member')
        if stat.S_ISREG(info.st_mode):
            paths.append(path)
    return paths


def run_passive_node_capture(
    profile: dict[str, object], destination: Path, *, session_id: str, trusted_uid: int = 0,
    stop_requested: Callable[[], bool] = lambda: False,
    on_ready: Callable[[dict[str, object]], None] = lambda _binding: None,
    filesystem_platform: FilesystemChannelPlatformIdentity | None = None,
) -> dict[str, object]:
    """Run a bounded observer session; control only owned collector processes.

    Readiness is pre-trial setup only. A collector exit after readiness is
    recorded, while its surviving peer continues to the independent session stop.
    Byte-budget polling is a soft limit; overshoot is measured, never hidden.
    A closed capture is not semantic source validation or workflow attribution.
    """
    if (type(trusted_uid) is not int or trusted_uid != os.geteuid()
            or not isinstance(session_id, str)
            or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,69}', session_id)):
        raise ValueError('invalid passive capture session identity')
    profile = decode_capture_profile(_canonical(profile))
    _check_artifacts(profile, trusted_uid)
    host = os.uname().nodename
    boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip() if sys.platform == 'linux' else None
    if sys.platform == 'linux' and str(uuid.UUID(boot)) != boot:
        raise ValueError('native observer boot identity is invalid')
    target = Path(profile['capture_cgroup'])
    cgroup_fd = _directory(target, trusted_uid)
    parent = -1
    try:
        if not destination.is_absolute() or '..' in destination.parts:
            raise ValueError('invalid passive capture output path')
        parent = _directory(destination.parent, trusted_uid)
        os.mkdir(destination.name, 0o700, dir_fd=parent)
    except BaseException:
        os.close(cgroup_fd)
        raise
    finally:
        if parent >= 0:
            os.close(parent)
    handles = {}
    failures = {}
    codes = {}
    binding = dict(schema_version=SCHEMA, session_id=session_id,
        source_host=host, boot_id=boot,
        host_identity_kind='linux-native' if sys.platform == 'linux' else 'portable-process-control-only',
        producer_instance_id=str(uuid.uuid4()), capture_cgroup=str(target),
        capture_scope='target_and_descendants', source_run_id_meaning='capture-session-not-workflow',
        collector_pids={}, workflow_attribution='not-established')
    ready = False
    reason = 'setup-failed'
    errors = []
    started = time.monotonic()
    observed_bytes = 0
    env = {'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8'}
    def check_output_allowance() -> None:
        if stop_requested():
            raise ValueError('passive capture setup was explicitly stopped')
        if any(handle.poll() is not None for handle in handles.values()):
            raise ValueError('passive collector exited during setup')
        if sum(path.lstat().st_size for path in _members(destination, trusted_uid)) > profile['maximum_output_bytes']:
            raise ValueError('passive capture output allowance exhausted before readiness')
    try:
        probe = subprocess.run([str(profile['cgroup_probe']), '--cgroup', str(target)],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=5, env=env)
        match = re.fullmatch(rb'ambit-cgroup-id-v0\.1 ([1-9][0-9]*)\n', probe.stdout)
        if probe.returncode or probe.stderr or match is None or int(match[1]) >= 1 << 64:
            raise ValueError('passive capture cgroup probe failed')
        binding['target_cgroup_id'] = int(match[1])
        _write(destination / 'profile.json', profile)
        for name in _CHANNELS:
            if stop_requested():
                raise ValueError('passive capture setup was explicitly stopped')
            directory = destination / name
            directory.mkdir(mode=0o700)
            if name == 'filesystem':
                platform = filesystem_platform
                if platform is None:
                    platform = FilesystemChannelLinuxSystem(FilesystemChannelLinuxSystemConfiguration(
                        Path(profile['cgroup_probe']))).platform_identity()
                if (platform.node_name != host or platform.effective_user_id != trusted_uid
                        or (sys.platform == 'linux' and platform.boot_id != boot)):
                    raise ValueError('filesystem platform context disagrees with capture owner')
                configuration = FilesystemChannelRuntimeConfiguration(
                    run_id=session_id, output_directory=directory, cluster_name=profile['cluster_name'],
                    target_cgroup=target, target_cgroup_id=binding['target_cgroup_id'],
                    collector=Path(profile['filesystem_collector']), bpf_object=Path(profile['filesystem_bpf']))
                configuration.validate()
                publish_filesystem_metadata(directory / 'runtime-provenance.json', filesystem_provenance(configuration))
                fs_started_at = datetime.now(timezone.utc)
                fs_started_boot_ns = (time.clock_gettime_ns(time.CLOCK_BOOTTIME)
                    if sys.platform == 'linux' else time.monotonic_ns())
            read_fd, write_fd = os.pipe()
            try:
                with (directory / 'collector.stderr').open('xb') as stderr:
                    handles[name] = subprocess.Popen(collector_commands(profile, binding, destination, write_fd)[name],
                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=stderr, pass_fds=(write_fd,),
                        env=env, close_fds=True)
            except BaseException:
                os.close(read_fd)
                raise
            finally:
                os.close(write_fd)
            if name == 'filesystem':
                try:
                    context = filesystem_context(configuration, handles[name].pid,
                        fs_started_at, fs_started_boot_ns, platform)
                    publish_filesystem_metadata(directory / 'context.jsonl', encode_filesystem_sensor_record(context))
                    binding['filesystem_sensor_instance_id'] = context.sensor_instance_id
                    binding['filesystem_platform_source'] = ('live-linux' if filesystem_platform is None
                                                              else 'explicit-test-context')
                except BaseException:
                    os.close(read_fd)
                    raise
            token = _read_ready(read_fd, profile['readiness_timeout_seconds'], progress_check=check_output_allowance)
            if token != _READY_TOKENS[name] or handles[name].poll() is not None:
                raise ValueError(name + ' passive collector readiness failed')
            binding['collector_pids'][name] = handles[name].pid
        binding['collectors_ready_boottime_ns'] = (time.clock_gettime_ns(time.CLOCK_BOOTTIME)
            if sys.platform == 'linux' else time.monotonic_ns())
        binding['ready_clock_kind'] = 'boottime' if sys.platform == 'linux' else 'monotonic-test-only'
        _write(destination / 'binding.json', binding)
        if any(handle.poll() is not None for handle in handles.values()):
            raise ValueError('passive collector exited before session readiness')
        check_output_allowance()
        ready = True
        reason = 'requested'
        started = time.monotonic()
        on_ready(binding)
        while not stop_requested():
            for name, handle in handles.items():
                code = handle.poll()
                if code is not None and name not in failures:
                    failures[name] = {'returncode': code, 'reason': 'collector-exited-before-session-stop'}
            if len(failures) == len(_CHANNELS):
                reason = 'all-collectors-exited'
                break
            observed_bytes = sum(path.lstat().st_size for path in _members(destination, trusted_uid))
            if observed_bytes > profile['maximum_output_bytes']:
                reason = 'capture-output-budget'
                break
            if time.monotonic() - started >= profile['maximum_seconds']:
                reason = 'observer-duration-limit'
                break
            time.sleep(0.02)
    except Exception as error:
        reason = 'observer-failed' if ready else 'setup-failed'
        errors.append({'error_type': type(error).__name__, 'detail': str(error)[:512]})
    finally:
        # Filesystem/success stop before process so their final events remain
        # within process capture. Never signal a group, cgroup, workload or Slurm.
        for name in ('filesystem', 'success', 'process'):
            handle = handles.get(name)
            if handle is None:
                continue
            before = handle.poll()
            if before is not None and name not in failures:
                failures[name] = {'returncode': before, 'reason': 'collector-exited-before-session-stop'}
            if before is None:
                handle.terminate()
            try:
                codes[name] = handle.wait(timeout=profile['stop_timeout_seconds'])
            except subprocess.TimeoutExpired:
                handle.kill()
                codes[name] = handle.wait(timeout=5)
                failures[name] = {'returncode': codes[name], 'reason': 'owned-collector-stop-timeout'}
        try:
            _check_artifacts(profile, trusted_uid)
            before = os.fstat(cgroup_fd)
            after = target.lstat()
            if (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino) or not stat.S_ISDIR(after.st_mode):
                raise ValueError('passive capture cgroup directory identity changed')
        except Exception as error:
            errors.append({'error_type': type(error).__name__, 'detail': str(error)[:512]})
        finally:
            os.close(cgroup_fd)
    observed_bytes = sum(path.lstat().st_size for path in _members(destination, trusted_uid))
    exceeded = observed_bytes > profile['maximum_output_bytes']
    raw_sources_finalized = all(
        (destination / name / 'events.jsonl').is_file()
        and (destination / name / 'events.jsonl').stat().st_size > 0
        and not (destination / name / 'events.jsonl.partial').exists()
        for name in ('process', 'success'))
    raw_sources_finalized = bool(raw_sources_finalized
        and (destination / 'filesystem/filesystem.raw').is_file()
        and all((destination / 'filesystem' / name).is_file()
                and (destination / 'filesystem' / name).stat().st_size > 0
                for name in ('collector-terminal.json', 'context.jsonl', 'runtime-provenance.json')))
    terminal = dict(schema_version=SCHEMA, session_id=session_id, source_host=binding['source_host'],
        boot_id=binding['boot_id'], stop_reason=reason, capture_scope='target_and_descendants',
        capture_cgroup=str(target), collector_exit_codes=codes, collector_failures=failures,
        setup_ready=ready, errors=errors, observed_output_bytes=observed_bytes,
        maximum_output_bytes=profile['maximum_output_bytes'], budget_exceeded=exceeded,
        budget_enforcement='observer-polled-soft-limit',
        raw_sources_finalized=raw_sources_finalized,
        capture_lifecycle_complete=bool(ready and raw_sources_finalized and not failures and not errors and not exceeded
            and codes == {name: 0 for name in _CHANNELS}
            and reason in ('requested', 'observer-duration-limit')),
        measurement_complete=False, source_semantic_verification='pending-independent-replay',
        workflow_attribution='not-established', permission_stream_required=False)
    _write(destination / 'terminal.json', terminal)
    members = _members(destination, trusted_uid)
    manifest = []
    for path in members:
        path.chmod(0o400)
        manifest.append(str(_file(path, trusted_uid, maximum=1073741824, allow_empty=True)) + '  ' + path.relative_to(destination).as_posix() + '\n')
    fd = os.open(destination / 'SHA256SUMS', os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(''.join(manifest).encode())
        stream.flush()
        os.fsync(stream.fileno())
    return terminal


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog='ambit-slurm-observer-capture-v01')
    parser.add_argument('--profile', required=True, type=Path)
    parser.add_argument('--profile-sha256', required=True)
    parser.add_argument('--session-id', required=True)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--ready-fd', type=int)
    args = parser.parse_args(argv)
    if os.geteuid() != 0 or sys.platform != 'linux':
        parser.error('Linux root observer identity required')
    if args.ready_fd is not None and (args.ready_fd < 3 or not stat.S_ISFIFO(os.fstat(args.ready_fd).st_mode)):
        parser.error('observer readiness descriptor must be an owned pipe')
    stopped = False
    def stop(_signum, _frame):
        nonlocal stopped
        stopped = True
    for signum in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signum, stop)
    def ready(binding):
        if args.ready_fd is not None:
            try:
                if os.write(args.ready_fd, READY) != len(READY):
                    raise ValueError('short observer readiness write')
            finally:
                os.close(args.ready_fd)
        else:
            print(json.dumps({'status': 'capture-ready', 'binding': binding}), flush=True)
    try:
        payload = _file(args.profile, 0, maximum=65536, read=True)
        if not re.fullmatch('[0-9a-f]{64}', args.profile_sha256) or hashlib.sha256(payload).hexdigest() != args.profile_sha256:
            raise ValueError('passive capture profile pin disagrees')
        result = run_passive_node_capture(decode_capture_profile(payload), args.output,
            session_id=args.session_id, stop_requested=lambda: stopped, on_ready=ready)
        print(json.dumps(result, sort_keys=True))
        return 0 if result['capture_lifecycle_complete'] else 65
    except (ValueError, OSError, ObserverNoticeStorageError) as error:
        print('ambit-slurm-observer-capture-v01: ' + type(error).__name__ + ': ' + str(error), file=sys.stderr)
        return 65


if __name__ == '__main__':
    raise SystemExit(main())
