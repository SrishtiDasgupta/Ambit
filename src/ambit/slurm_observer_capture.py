"""Pre-armed observer-owned process, executable, filesystem and network recording.

The capture scope is an explicit existing cgroup subtree, not an inferred job.
This owner has no workload handle, launch callback, rank-notice dependency,
permission producer, cgroup mutation or job cancellation interface. Raw source
schemas stay unchanged; their run_id labels the capture session, not a workflow.
"""
from __future__ import annotations

import argparse
from collections.abc import Callable
from contextlib import ExitStack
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
    OBSERVER_FILESYSTEM_RING_CAPACITIES,
    FilesystemChannelCollectorLaunchRequest, FilesystemChannelRuntimeConfiguration,
    FilesystemChannelPlatformIdentity, _context as filesystem_context,
    _runtime_provenance as filesystem_provenance, _publish as publish_filesystem_metadata,
)
from .filesystem_channel_runtime_linux import (
    collector_command as filesystem_collector_command,
    FilesystemChannelLinuxSystem, FilesystemChannelLinuxSystemConfiguration,
)
from .storage.jsonl_filesystem_sensor_records import encode_filesystem_sensor_record
from .network_dynamic_runtime_linux import (
    collector_command as network_collector_command, collector_context as network_collector_context,
    DynamicNetworkLinuxSystem, Handle as NetworkHandle,
)
from .storage.jsonl_network_sensor_records import encode_network_sensor_record
from .network_channel_dynamic_capture import DynamicNetworkComponent, build_dynamic_network_capture
from .network_dynamic_runtime import _context_matches as network_context_matches

from .observed_cgroup_scope import decode_scope, scope_path, verify_scope
from .isc_scope_admission import assess_binding

PROFILE = 'ambit.slurm-observer-capture-profile/v0.3'
SCHEMA = 'ambit.slurm-observer-capture-session/v0.3'
READY = b'ambit-slurm-observer-capture-ready-v0.3\n'
CONTINUOUS_PROFILE = 'ambit.slurm-observer-capture-profile/v0.4'
CONTINUOUS_SCHEMA = 'ambit.slurm-observer-capture-session/v0.4'
CONTINUOUS_READY = b'ambit-slurm-observer-capture-ready-v0.4\n'
_NETWORK = {'network-dns':('dns', 'network_dns'),
            'network-connect':('socket-connect-shutdown', 'network_connect_shutdown'),
            'network-transfer':('socket-lifecycle-transfer', 'network_lifecycle_transfer')}
_ROLES = ('process_collector', 'process_bpf', 'successful_exec_collector',
          'successful_exec_bpf', 'filesystem_collector', 'filesystem_bpf', 'cgroup_probe',
          *(prefix + suffix for _,prefix in _NETWORK.values() for suffix in ('_collector', '_bpf')))
_FILESYSTEM_ATTRIBUTION_CHANNELS = ('process', 'success', 'filesystem')
_CHANNELS = (*_FILESYSTEM_ATTRIBUTION_CHANNELS, *_NETWORK)
FILESYSTEM_ATTRIBUTION = 'filesystem-attribution-v1'
_SELECTED_CHANNELS = {
    FILESYSTEM_ATTRIBUTION: _FILESYSTEM_ATTRIBUTION_CHANNELS,
    'benchmark-minus-transfer-v1': (*_FILESYSTEM_ATTRIBUTION_CHANNELS, 'network-dns', 'network-connect'),
    'benchmark-minus-dns-v1': (*_FILESYSTEM_ATTRIBUTION_CHANNELS, 'network-connect', 'network-transfer'),
    'benchmark-attribution-core-v1': (*_FILESYSTEM_ATTRIBUTION_CHANNELS, 'network-connect'),
}
_READY_TOKENS = {'process': _READY_TOKEN, 'success': b'ready\n', 'filesystem': b'1',
                 **dict.fromkeys(_NETWORK, b'1')}
_BOUNDS = {'maximum_seconds': (1, 86400), 'maximum_output_bytes': (1, 268435456),
           'readiness_timeout_seconds': (1, 60), 'stop_timeout_seconds': (1, 60)}


def decode_capture_profile(payload: bytes) -> dict[str, object]:
    """Decode a closed operator profile, never workflow-provided configuration."""
    try:
        value = json.loads(payload)
    except (ValueError, UnicodeError) as error:
        raise ValueError('invalid passive capture profile') from error
    continuous = isinstance(value, dict) and value.get('schema_version') == CONTINUOUS_PROFILE
    bounds = {name: limits for name, limits in _BOUNDS.items() if not continuous or name != 'maximum_output_bytes'}
    keys = {'schema_version', 'cluster_name', 'capture_cgroup', 'dns_server_port', *bounds, *_ROLES,
            *(role + '_sha256' for role in _ROLES)}
    if continuous:
        keys.add('storage')
        from .nfs_open_identity import POLICY
        if POLICY in value:
            keys.add(POLICY)
            path = value[POLICY]
            if not isinstance(path, str) or not path.startswith('/') or str(Path(path)) != path or '..' in Path(path).parts:
                raise ValueError('invalid NFS mount to pin')
        if 'observed_cgroup' in value:
            keys.add('observed_cgroup')
            value['observed_cgroup'] = decode_scope(value['observed_cgroup'])
            if value.get('capture_cgroup') != scope_path(value['observed_cgroup']) or 'filesystem_capture_cgroup' in value:
                raise ValueError('observed cgroup must be the exact scope for every source')
        if 'recording_policy' in value:
            keys.add('recording_policy')
        # Absent means the historical 256KiB setting. Never rewrite old profiles.
        if 'filesystem_ring_capacity_bytes' in value:
            keys.add('filesystem_ring_capacity_bytes')
        if 'filesystem_capture_cgroup' in value:
            keys.add('filesystem_capture_cgroup')
        if 'source_selection' in value:
            keys.add('source_selection')
            capture_channels(value)
            if 'unix_socket_path_context' in value:
                raise ValueError('filesystem source selection cannot enable Unix socket capture options')
        if 'unix_socket_path_context' in value:
            keys.add('unix_socket_path_context')
            if value['unix_socket_path_context'] is not True:
                raise ValueError('invalid Unix socket path context selection')
    if (not isinstance(value, dict) or set(value) != keys or _canonical(value) != payload
            or value['schema_version'] != (CONTINUOUS_PROFILE if continuous else PROFILE)):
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
    for name, (minimum, maximum) in bounds.items():
        if type(value[name]) is not int or not minimum <= value[name] <= maximum:
            raise ValueError('invalid passive capture operating bound')
    if type(value['dns_server_port']) is not int or not 1 <= value['dns_server_port'] <= 65535:
        raise ValueError('invalid passive capture DNS port')
    if continuous:
        from .observer_capture_storage import decode_storage_policy
        value['storage'] = decode_storage_policy(value['storage'])
        filesystem_ring_capacity(value)
        filesystem_capture_target(value)
        if 'recording_policy' in value:
            from .observer_capture_storage import decode_recording_policy
            value['recording_policy'] = decode_recording_policy(value['recording_policy'])
    return value


def capture_channels(profile: dict[str, object]) -> tuple[str, ...]:
    """Select one reviewed operator source set, with the historical full set as default."""
    if 'source_selection' not in profile:
        return _CHANNELS
    selection = profile['source_selection']
    if (profile.get('schema_version') != CONTINUOUS_PROFILE or not isinstance(selection, str)
            or selection not in _SELECTED_CHANNELS):
        raise ValueError('invalid continuous observer source selection')
    return _SELECTED_CHANNELS[selection]


def filesystem_ring_capacity(profile: dict[str, object]) -> int:
    """Return the declared legacy or candidate ring size without claiming qualification."""
    capacity = profile.get('filesystem_ring_capacity_bytes', 262144)
    if (type(capacity) is not int or capacity not in OBSERVER_FILESYSTEM_RING_CAPACITIES
            or ('filesystem_ring_capacity_bytes' in profile
                and profile.get('schema_version') != CONTINUOUS_PROFILE)):
        raise ValueError('invalid observer filesystem ring capacity')
    return capacity


def filesystem_capture_target(profile: dict) -> Path:
    """The operator can select one strict descendant for the filesystem source."""
    general = Path(profile['capture_cgroup'])
    if 'filesystem_capture_cgroup' not in profile:
        return general
    value = profile['filesystem_capture_cgroup']
    if (profile['schema_version'] != CONTINUOUS_PROFILE or not isinstance(value, str)
            or '\0' in value or not Path(value).is_absolute() or str(Path(value)) != value
            or '..' in Path(value).parts or general not in Path(value).parents
            or Path('/sys/fs/cgroup') not in Path(value).parents):
        raise ValueError('invalid filesystem capture cgroup descendant')
    return Path(value)


def source_capture_scope(profile: dict, binding: dict, channel: str) -> tuple[str, int]:
    if channel == 'filesystem' and 'filesystem_capture_cgroup' in profile:
        target = str(filesystem_capture_target(profile))
        identity = binding.get('filesystem_target_cgroup_id')
        if type(identity) is not int or not 1 <= identity < 1 << 64 or identity == binding['target_cgroup_id']:
            raise ValueError('filesystem capture cgroup identity is unavailable or disagrees')
        return target, identity
    return profile['capture_cgroup'], binding['target_cgroup_id']


def network_configuration(profile: dict, binding: dict) -> dict:
    """Build producer command/context inputs without a workflow launch contract."""
    config = dict(cluster_name=profile['cluster_name'], target_cgroup=profile['capture_cgroup'],
        target_cgroup_id=binding['target_cgroup_id'], dns_server_port=profile['dns_server_port'],
        producers={role:dict(collector=profile[prefix + '_collector'],
            collector_sha256=profile[prefix + '_collector_sha256'],
            bpf_object=profile[prefix + '_bpf'], bpf_object_sha256=profile[prefix + '_bpf_sha256'])
            for role,prefix in _NETWORK.values()})
    if profile.get('unix_socket_path_context'):
        config['unix_socket_path_context'] = True
    return config


def replay_network_capture(profile: dict, binding: dict, terminal: dict,
                           components: tuple[DynamicNetworkComponent, ...]) -> dict:
    """Replay already custody-verified native inputs; never infer workflow membership.

    The caller must first verify the retained inventory and exact manifest pins.
    Lifecycle closure alone does not establish source health or attribution.
    """
    profile = decode_capture_profile(_canonical(profile))
    if profile['schema_version'] == CONTINUOUS_PROFILE:
        raise ValueError('continuous capture requires archived-source replay, not the legacy raw-file route')
    return _replay_network_sources(profile, binding, terminal, components, session_schema=SCHEMA)


def _replay_network_sources(profile: dict, binding: dict, terminal: dict,
                            components: tuple[DynamicNetworkComponent, ...], *, session_schema: str) -> dict:
    """Shared semantics after the caller has established source custody and schema."""
    if (binding.get('schema_version') != session_schema or binding.get('network_platform_source') != 'live-linux'
            or binding.get('capture_cgroup') != profile['capture_cgroup']
            or terminal.get('schema_version') != session_schema or terminal.get('session_id') != binding.get('session_id')
            or terminal.get('source_host') != binding.get('source_host') or terminal.get('boot_id') != binding.get('boot_id')
            or terminal.get('setup_ready') is not True or terminal.get('measurement_complete') is not False
            or terminal.get('errors') != [] or terminal.get('budget_exceeded') is not False):
        raise ValueError('observer network capture binding disagrees')
    config = network_configuration(profile, binding)
    from .network_channel_capture import NetworkChannelComponentRole
    selected = {channel: role for channel, (role, _) in _NETWORK.items()
                if channel in capture_channels(profile)}
    capture = build_dynamic_network_capture(components, expected_roles=frozenset(
        NetworkChannelComponentRole(role) for role in selected.values()))
    by_role = {source.role.value:source for source in capture.sources}
    pids = []
    for channel, role in selected.items():
        context = by_role[role].context
        network_context_matches(context, config, role, binding['collectors_ready_boottime_ns'])
        if (context.node_name != binding['source_host'] or context.boot_id != binding['boot_id']
                or context.collector_pid != binding['collector_pids'][channel]
                or context.sensor_instance_id != binding['network_sensor_instances'][channel]
                or terminal['collector_exit_codes'].get(channel) not in (0,1)
                or channel in terminal['collector_failures']):
            raise ValueError('observer network producer identity or lifecycle disagrees')
        pids.append(context.collector_pid)
    if len(set(pids)) != len(pids):
        raise ValueError('observer network collector PID roles overlap')
    stopped = terminal['capture_stopped_boottime_ns']
    if (type(stopped) is not int or stopped < binding['collectors_ready_boottime_ns']
            or any(item.event.common.boot_ns > stopped for item in capture.events)
            or (capture.dns is not None and any(item.response_boot_ns > stopped for item in capture.dns.records))):
        raise ValueError('observer network event exceeds capture interval')
    failed = sorted(set(role.value for role in capture.failed_roles) |
        {role for channel, role in selected.items() if terminal['collector_exit_codes'][channel] != 0})
    return dict(network_channel_clean=not failed, failed_roles=failed, event_count=len(capture.events),
        dns_wire_query_count=len(capture.dns.query_attempts) if capture.dns is not None else None,
        source_semantic_verification='replayed',
        workflow_attribution='not-established', measurement_complete=False,
        full_workflow_qualified=False, not_applicable_established=False, verification='pass')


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
    filesystem_target, filesystem_id = source_capture_scope(profile, binding, 'filesystem')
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
            target_cgroup=Path(filesystem_target), target_cgroup_id=filesystem_id,
            ring_capacity_bytes=filesystem_ring_capacity(profile), drain_interval_microseconds=1000,
            raw_output=root / 'filesystem/filesystem.raw',
            terminal_output=root / 'filesystem/collector-terminal.json',
            stderr_output=root / 'filesystem/collector.stderr'), ready_fd)),
        **{channel:list(network_collector_command(role, network_configuration(profile, binding), root / channel, ready_fd))
           for channel,(role,_) in _NETWORK.items() if channel in capture_channels(profile)},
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


def _await_native_exec(process: subprocess.Popen, timeout_seconds: int) -> None:
    # On a single CPU, procfs can still expose our interpreter after Popen
    # returns. Wait only for this fork/exec transition. The subsequent custody
    # snapshot checks UID and the actual executable digest independently.
    deadline = time.monotonic() + timeout_seconds
    child = Path('/proc') / str(process.pid) / 'exe'
    while os.path.samefile(child, '/proc/self/exe'):
        if process.poll() is not None or time.monotonic() >= deadline:
            raise ValueError('native collector did not complete exec')
        time.sleep(0.001)


def run_passive_node_capture(
    profile: dict[str, object], destination: Path, *, session_id: str, trusted_uid: int = 0,
    stop_requested: Callable[[], bool] = lambda: False,
    on_ready: Callable[[dict[str, object]], None] = lambda _binding: None,
    platform_fixture: FilesystemChannelPlatformIdentity | None = None,
) -> dict[str, object]:
    """Run a bounded observer session; control only owned collector processes.

    Readiness is pre-trial setup only. A collector exit after readiness is
    recorded, while its surviving peer continues to the independent session stop.
    Byte-budget polling is a soft limit; overshoot is measured, never hidden.
    A closed capture is not semantic source validation or workflow attribution.
    platform_fixture supplies explicit test-only host facts for subprocess tests;
    the production CLI always obtains live Linux facts and producer identity.
    """
    if (type(trusted_uid) is not int or trusted_uid != os.geteuid()
            or not isinstance(session_id, str)
            or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,69}', session_id)):
        raise ValueError('invalid passive capture session identity')
    profile = decode_capture_profile(_canonical(profile))
    continuous = profile['schema_version'] == CONTINUOUS_PROFILE
    channels = capture_channels(profile)
    network_channels = tuple(channel for channel in channels if channel in _NETWORK)
    recording_policy = profile.get('recording_policy')
    observer_cpus = None
    if recording_policy is not None:
        if sys.platform == 'linux':
            observer_cpus = sorted(os.sched_getaffinity(0))
            if observer_cpus != recording_policy['cpu_affinity']:
                raise ValueError('observer CPU allowance differs from operator recording policy')
        elif platform_fixture is None:
            raise ValueError('operator CPU allowance requires live Linux')
    _check_artifacts(profile, trusted_uid)
    host = os.uname().nodename
    boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip() if sys.platform == 'linux' else None
    if continuous and sys.platform != 'linux' and platform_fixture is not None:
        boot = platform_fixture.boot_id
    if sys.platform == 'linux' and str(uuid.UUID(boot)) != boot:
        raise ValueError('native observer boot identity is invalid')
    target = Path(profile['capture_cgroup'])
    scoped_job = profile.get('observed_cgroup', {}).get('kind') == 'slurm-job'
    boot_now = (lambda: time.clock_gettime_ns(time.CLOCK_BOOTTIME)) if sys.platform == 'linux' else time.monotonic_ns
    scope_started = boot_now() if scoped_job else None
    cgroup_initially_absent = scoped_job and not target.is_dir()
    scope_seen = None if cgroup_initially_absent else scope_started
    cgroup_fd = -1 if scoped_job else _directory(target, trusted_uid)
    parent = -1
    try:
        if not destination.is_absolute() or '..' in destination.parts:
            raise ValueError('invalid passive capture output path')
        parent = _directory(destination.parent, trusted_uid)
        os.mkdir(destination.name, 0o700, dir_fd=parent)
    except BaseException:
        if cgroup_fd >= 0:
            os.close(cgroup_fd)
        raise
    finally:
        if parent >= 0:
            os.close(parent)
    nfs_mount_fd = None
    handles = {}
    storage = None
    storage_result = None
    record_descriptors = []
    failures = {}
    codes = {}
    session_schema = CONTINUOUS_SCHEMA if continuous else SCHEMA
    binding = dict(schema_version=session_schema, session_id=session_id,
        source_host=host, boot_id=boot,
        host_identity_kind='linux-native' if sys.platform == 'linux' else 'portable-process-control-only',
        producer_instance_id=str(uuid.uuid4()), capture_cgroup=str(target),
        capture_scope='target_and_descendants', source_run_id_meaning='capture-session-not-workflow',
        collector_pids={}, workflow_attribution='not-established')
    if recording_policy is not None:
        binding['observer_cpu_affinity'] = observer_cpus
        binding['observer_cpu_affinity_source'] = ('live-linux' if observer_cpus is not None
            else 'test-only-platform-fixture')
    ready = False
    cgroup_retired = False
    reason = 'setup-failed'
    errors = []
    started = time.monotonic()
    observed_bytes = 0
    env = {'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8'}
    def probe_cgroup(path: Path) -> int:
        probe = subprocess.run([str(profile['cgroup_probe']), '--cgroup', str(path)],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=5, env=env)
        match = re.fullmatch(rb'ambit-cgroup-id-v0\.1 ([1-9][0-9]*)\n', probe.stdout)
        if probe.returncode or probe.stderr or match is None or int(match[1]) >= 1 << 64:
            raise ValueError('passive capture cgroup probe failed')
        return int(match[1])

    def check_output_allowance() -> None:
        if stop_requested():
            raise ValueError('passive capture setup was explicitly stopped')
        if any(handle.poll() is not None for handle in handles.values()):
            raise ValueError('passive collector exited during setup')
        if not continuous and sum(path.lstat().st_size for path in _members(destination, trusted_uid)) > profile['maximum_output_bytes']:
            raise ValueError('passive capture output allowance exhausted before readiness')
    try:
        if scoped_job:
            deadline = time.monotonic() + profile['readiness_timeout_seconds']
            while not target.is_dir() and time.monotonic() < deadline and not stop_requested():
                time.sleep(.025)
            cgroup_fd = _directory(target, trusted_uid)
            if scope_seen is None:
                scope_seen = boot_now()
        binding['target_cgroup_id'] = probe_cgroup(target)
        if 'observed_cgroup' in profile:
            verify_scope(profile['observed_cgroup'],path=str(target),host=host,boot_id=boot,
                         cgroup_id=binding['target_cgroup_id'])
        filesystem_target = filesystem_capture_target(profile)
        if filesystem_target != target:
            filesystem_fd = _directory(filesystem_target, trusted_uid)
            try:
                binding['filesystem_target_cgroup_id'] = probe_cgroup(filesystem_target)
            finally:
                os.close(filesystem_fd)
        _, filesystem_id = source_capture_scope(profile, binding, 'filesystem')
        _write(destination / 'profile.json', profile)
        if continuous:
            from .observer_capture_storage import CaptureStorage
            storage = CaptureStorage(profile, destination, binding, trusted_uid=trusted_uid,
                prefetch_by_channel=({'filesystem': recording_policy['filesystem_prefetch_bytes']}
                    if recording_policy is not None else None))
        for name in channels:
            if stop_requested():
                raise ValueError('passive capture setup was explicitly stopped')
            directory = destination / name
            directory.mkdir(mode=0o700)
            collector_env = env
            if name == 'filesystem':
                from .nfs_open_identity import POLICY, DOMAIN, SIDECAR, mount_domain
                if POLICY in profile:
                    nfs_mount_fd = os.open(profile[POLICY], os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
                    _write(destination / DOMAIN, mount_domain(nfs_mount_fd, host, boot))
                    collector_env = dict(env, AMBIT_NFS_FH_OUTPUT=str(destination / SIDECAR))
                platform = platform_fixture
                if platform is None:
                    platform = FilesystemChannelLinuxSystem(FilesystemChannelLinuxSystemConfiguration(
                        Path(profile['cgroup_probe']))).platform_identity()
                if (platform.node_name != host or platform.effective_user_id != trusted_uid
                        or (sys.platform == 'linux' and platform.boot_id != boot)):
                    raise ValueError('filesystem platform context disagrees with capture owner')
                configuration = FilesystemChannelRuntimeConfiguration(
                    run_id=session_id, output_directory=directory, cluster_name=profile['cluster_name'],
                    target_cgroup=filesystem_target, target_cgroup_id=filesystem_id,
                    collector=Path(profile['filesystem_collector']), bpf_object=Path(profile['filesystem_bpf']),
                    ring_capacity_bytes=filesystem_ring_capacity(profile))
                if continuous:
                    configuration.validate_observer_candidate()
                else:
                    configuration.validate()
                publish_filesystem_metadata(directory / 'runtime-provenance.json', filesystem_provenance(configuration))
                fs_started_at = datetime.now(timezone.utc)
                fs_started_boot_ns = (time.clock_gettime_ns(time.CLOCK_BOOTTIME)
                    if sys.platform == 'linux' else time.monotonic_ns())
            read_fd, write_fd = os.pipe()
            record_read = record_write = None
            if continuous:
                record_read, record_write = os.pipe()
                os.set_blocking(record_read, False)
                record_descriptors.append(record_read)
            producer_started = (time.clock_gettime_ns(time.CLOCK_BOOTTIME)
                if sys.platform == 'linux' else time.monotonic_ns())
            try:
                with ExitStack() as files:
                    stderr = files.enter_context((directory / 'collector.stderr').open('xb'))
                    stdout = (files.enter_context((directory / 'collector.stdout').open('xb'))
                        if recording_policy is not None and name == 'filesystem' else subprocess.DEVNULL)
                    command = collector_commands(profile, binding, destination, write_fd)[name]
                    if continuous:
                        command += ['--record-output-fd', str(record_write)]
                    handles[name] = subprocess.Popen(command,
                        stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr,
                        pass_fds=(write_fd, record_write) if continuous else (write_fd,),
                        env=collector_env, close_fds=True)
            except BaseException:
                os.close(read_fd)
                raise
            finally:
                os.close(write_fd)
                if record_write is not None:
                    os.close(record_write)
            if name == 'filesystem':
                try:
                    context = filesystem_context(configuration, handles[name].pid,
                        fs_started_at, fs_started_boot_ns, platform)
                    publish_filesystem_metadata(directory / 'context.jsonl', encode_filesystem_sensor_record(context))
                    binding['filesystem_sensor_instance_id'] = context.sensor_instance_id
                    binding['filesystem_platform_source'] = ('live-linux' if platform_fixture is None
                                                              else 'explicit-test-context')
                except BaseException:
                    os.close(read_fd)
                    raise
            if name in _NETWORK:
                try:
                    role, prefix = _NETWORK[name]
                    config = network_configuration(profile, binding)
                    if platform_fixture is None:
                        _await_native_exec(handles[name], profile['readiness_timeout_seconds'])
                        context = DynamicNetworkLinuxSystem(cluster_name=profile['cluster_name']).context(
                            NetworkHandle(role, handles[name], None, profile[prefix + '_collector_sha256']), config, producer_started)
                    else:
                        context = network_collector_context(role, config, pid=handles[name].pid,
                            uid=platform_fixture.effective_user_id, node_name=platform_fixture.node_name,
                            boot_id=platform_fixture.boot_id, kernel_release=platform_fixture.kernel_release,
                            btf_sha256=platform_fixture.btf_sha256, started=producer_started)
                    if (context.node_name != host or context.collector_euid != trusted_uid
                            or (sys.platform == 'linux' and context.boot_id != boot)):
                        raise ValueError('network platform context disagrees with capture owner')
                    publish_filesystem_metadata(directory / 'context.jsonl', encode_network_sensor_record(context))
                    binding.setdefault('network_sensor_instances', {})[name] = context.sensor_instance_id
                    binding['network_platform_source'] = ('live-linux' if platform_fixture is None else 'explicit-test-context')
                except BaseException:
                    os.close(read_fd)
                    raise
            if continuous:
                try:
                    storage.start_reader(name, record_read, handles[name].pid, progress_check=check_output_allowance)
                except BaseException:
                    os.close(read_fd)
                    raise
                finally:
                    os.close(record_read)
                    record_descriptors.remove(record_read)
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
        if continuous:
            progress = storage.progress()
            if (any(code is not None for code in progress['recording_readers'].values())
                    or not any(code is None for code in progress['delivery_workers'])):
                raise ValueError('continuous storage owner unavailable before readiness')
            from .trusted_control_publication import publish_trusted_control
            publish_trusted_control(destination / 'capture-ready.json', _canonical(storage.ready_snapshot()),
                trusted_uid=trusted_uid)
        ready = True
        reason = 'requested'
        started = time.monotonic()
        on_ready(binding)
        while not stop_requested():
            if continuous:
                for name, code in storage.progress()['recording_readers'].items():
                    if code is not None and name not in failures:
                        failures[name] = dict(returncode=code, reason='recording-reader-exited-before-session-stop')
            for name, handle in handles.items():
                code = handle.poll()
                if code is not None and name not in failures:
                    failures[name] = {'returncode': code, 'reason': 'collector-exited-before-session-stop'}
            if len(failures) == len(channels):
                reason = 'all-collectors-exited'
                break
            observed_bytes = sum(path.lstat().st_size for path in _members(destination, trusted_uid)) if not continuous else 0
            if not continuous and observed_bytes > profile['maximum_output_bytes']:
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
        # Network/filesystem/success stop before process so final events remain
        # within process capture. Never signal a group, cgroup, workload or Slurm.
        for name in reversed(channels):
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
                try:
                    codes[name] = handle.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    if not continuous:
                        raise
                    codes[name] = None
                failures[name] = {'returncode': codes[name], 'reason': 'owned-collector-stop-timeout'}
        if nfs_mount_fd is not None:
            os.close(nfs_mount_fd)
            if not (destination / SIDECAR).is_file():
                errors.append({'error_type': 'MissingNFSHandleStream', 'detail': SIDECAR})
        for descriptor in record_descriptors:
            os.close(descriptor)
        if storage is not None:
            try:
                storage_result = storage.finish()
            except Exception as error:
                errors.append({'error_type': type(error).__name__, 'detail': str(error)[:512]})
        if cgroup_fd >= 0:
            try:
                _check_artifacts(profile, trusted_uid)
                before = os.fstat(cgroup_fd)
                try:
                    after = target.lstat()
                except FileNotFoundError:
                    # The verified directory can retire before archive delivery.
                    # Run admission must independently verify the Slurm terminal.
                    if not (scoped_job and ready):
                        raise
                    cgroup_retired = True
                else:
                    if (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino) or not stat.S_ISDIR(after.st_mode):
                        raise ValueError('passive capture cgroup directory identity changed')
            except Exception as error:
                errors.append({'error_type': type(error).__name__, 'detail': str(error)[:512]})
            finally:
                os.close(cgroup_fd)
    if continuous and (any(handle.poll() is None for handle in handles.values())
            or (storage is not None and not storage.all_stopped())):
        raise ValueError('owned observer process remains unreaped; capture metadata stays unpublished')
    filesystem_output_health = None
    if recording_policy is not None and 'filesystem' in handles:
        try:
            from .observer_capture_storage import decode_filesystem_queue_health
            fd = os.open(destination / 'filesystem/collector.stdout', os.O_WRONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
            stdout = _file(destination / 'filesystem/collector.stdout', trusted_uid, maximum=1048576,
                           read=True, allow_empty=recording_policy['filesystem_output_mode'] == 'synchronous-v0.1')
            if recording_policy['filesystem_output_mode'] == 'native-async-v0.1':
                native_terminal = _file(destination / 'filesystem/collector-terminal.json', trusted_uid,
                    maximum=1048576, read=True)
                filesystem_output_health = decode_filesystem_queue_health(stdout,
                    events_written=json.loads(native_terminal)['events_written'], ring_bytes=filesystem_ring_capacity(profile))
                filesystem_output_health.update(collector_stdout_sha256=hashlib.sha256(stdout).hexdigest(),
                    collector_terminal_sha256=hashlib.sha256(native_terminal).hexdigest())
                _write(destination / 'filesystem/collector-output-health.json', filesystem_output_health)
                if not filesystem_output_health['clean']:
                    failures.setdefault('filesystem', dict(returncode=codes.get('filesystem'),
                        reason='filesystem-output-queue-not-clean'))
            elif any(line.startswith(b'AMBIT_FILESYSTEM_ASYNC_OUTPUT_V01 ') for line in stdout.splitlines()):
                raise ValueError('filesystem output mode disagrees with operator recording policy')
        except (OSError, ValueError, KeyError) as error:
            errors.append(dict(error_type=type(error).__name__, detail='filesystem queue health: ' + str(error)[:450]))
    observed_bytes = sum(path.lstat().st_size for path in _members(destination, trusted_uid))
    exceeded = not continuous and observed_bytes > profile['maximum_output_bytes']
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
    raw_sources_finalized = bool(raw_sources_finalized and all(
        (destination / channel / 'events.raw').is_file()
        and all((destination / channel / name).is_file() and (destination / channel / name).stat().st_size > 0
                for name in ('terminal.json', 'context.jsonl')) for channel in network_channels))
    if continuous:
        raw_sources_finalized = bool(storage_result is not None
            and not storage_result['errors'] and set(storage_result['streams']) == set(channels)
            and all(value['returncode'] == 0 and not value['forced']
                for value in storage_result['recording_readers'].values())
            and all((destination / channel / name).is_file()
                for channel, names in {'filesystem': ('collector-terminal.json', 'context.jsonl', 'runtime-provenance.json'),
                    **{channel: ('terminal.json', 'context.jsonl') for channel in network_channels}}.items() for name in names))
    terminal = dict(schema_version=session_schema, session_id=session_id, source_host=binding['source_host'],
        boot_id=binding['boot_id'], stop_reason=reason, capture_scope='target_and_descendants',
        capture_cgroup=str(target), collector_exit_codes=codes, collector_failures=failures,
        setup_ready=ready, errors=errors, observed_output_bytes=observed_bytes,
        maximum_output_bytes=profile.get('maximum_output_bytes'), budget_exceeded=exceeded,
        budget_enforcement='segment-rollover-no-cumulative-cutoff' if continuous else 'observer-polled-soft-limit',
        raw_sources_finalized=raw_sources_finalized,
        capture_lifecycle_complete=bool(ready and raw_sources_finalized and not failures and not errors and not exceeded
            and codes == {name: 0 for name in channels}
            and reason in ('requested', 'observer-duration-limit')),
        measurement_complete=False, source_semantic_verification='pending-independent-replay',
        workflow_attribution='not-established', permission_stream_required=False)
    if continuous:
        terminal['storage'] = storage_result
        terminal['observed_output_bytes_basis'] = 'capture-metadata-only; native-segment-counters-in-storage-report'
    if scoped_job:
        terminal['cgroup_retired_before_close'] = cgroup_retired
        terminal['binding_coverage'] = assess_binding(
            capture_started_ns=scope_started, cgroup_first_seen_ns=scope_seen,
            cgroup_absent_at_start=cgroup_initially_absent,
            binding_ready_ns=binding['collectors_ready_boottime_ns'] if ready else None,
            event_times_ns=())
    if recording_policy is not None:
        terminal['filesystem_output_health'] = filesystem_output_health
    terminal['capture_stopped_boottime_ns'] = (time.clock_gettime_ns(time.CLOCK_BOOTTIME)
        if sys.platform == 'linux' else time.monotonic_ns())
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
                token = CONTINUOUS_READY if binding['schema_version'] == CONTINUOUS_SCHEMA else READY
                if os.write(args.ready_fd, token) != len(token):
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
