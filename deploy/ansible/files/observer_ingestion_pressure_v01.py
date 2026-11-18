"""Administrative filesystem-pressure controls; never launches an HPC workflow.

Run only from the source-pinned Ansible wrapper. Each case owns a fresh cgroup,
load children, collectors and storage namespace. There are no Slurm, SPANK,
Apptainer or cluster-service operations. The injected ledger lock belongs solely
to this diagnostic; it is never applied to an existing capture.
"""
from __future__ import annotations

from contextlib import nullcontext
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid


CASES = ('direct-file', 'segmented', 'segmented-deferred-delivery', 'segmented-ledger-contention')
WORKER = r'''
import json,os,sys,time
cgroup,fixture,count=sys.argv[1:]
with open(cgroup+'/cgroup.procs','w',encoding='ascii') as stream:
    stream.write(str(os.getpid()))
started=time.monotonic_ns();cpu_started=time.process_time_ns()
for ordinal in range(int(count)):
    descriptor=os.open(fixture,os.O_RDONLY|os.O_NOFOLLOW)
    os.close(descriptor)
print(json.dumps(dict(pid=os.getpid(),opens=int(count),elapsed_nanoseconds=time.monotonic_ns()-started,process_cpu_nanoseconds=time.process_time_ns()-cpu_started)))
'''


def validate_request(value: dict) -> None:
    required = {'probe_id', 'output_parent', 'archive_parent', 'profile'}
    if (not isinstance(value, dict) or set(value) not in (required, required | {'collector_candidate'})
            or not isinstance(value['probe_id'], str)
            or re.fullmatch(r'obs-pressure-[a-z0-9-]{1,35}', value['probe_id']) is None):
        raise ValueError('invalid pressure probe request')
    for name in ('output_parent', 'archive_parent'):
        path = value[name]
        if (not isinstance(path, str) or not path.startswith('/') or path == '/'
                or str(Path(path)) != path or '..' in Path(path).parts):
            raise ValueError('invalid pressure probe parent')
    left, right = Path(value['output_parent']), Path(value['archive_parent'])
    if left == right or left in right.parents or right in left.parents:
        raise ValueError('pressure probe local/archive parents overlap')
    if 'collector_candidate' in value:
        candidate = value['collector_candidate']
        if (not isinstance(candidate, dict) or set(candidate) != {'path', 'sha256'}
                or not isinstance(candidate['path'], str)
                or not candidate['path'].startswith('/')
                or str(Path(candidate['path'])) != candidate['path']
                or '..' in Path(candidate['path']).parts
                or not isinstance(candidate['sha256'], str)
                or re.fullmatch('[0-9a-f]{64}', candidate['sha256']) is None):
            raise ValueError('invalid collector candidate')


def candidate_profile(profile: dict, candidate: dict | None, trusted_uid: int = 0) -> dict:
    """Derive a private diagnostic profile; never edit the installed release."""
    from src.ambit.slurm_observer_capture import _file
    result = json.loads(json.dumps(profile))
    if candidate is not None:
        path = Path(candidate['path'])
        if _file(path, trusted_uid) != candidate['sha256'] or not os.access(path, os.X_OK):
            raise ValueError('collector candidate pin or executable mode disagrees')
        result['filesystem_collector'] = str(path)
        result['filesystem_collector_sha256'] = candidate['sha256']
    return result


def summarize(cases: list[dict]) -> dict:
    if [case.get('case') for case in cases] != list(CASES):
        raise ValueError('pressure probe cases are incomplete or reordered')
    return dict(schema_version='ambit.observer-ingestion-pressure/v0.2', cases=cases,
        verification='pressure-diagnostic-complete',
        original_capture_loss_cause_established=False, scientific_measurement=False,
        full_workflow_qualified=False, workflow_jobs_submitted=0,
        scope='private-cgroup-filesystem-ingestion-only')


def read_cgroup_identity(executable: Path, target: Path) -> int:
    """Use the existing native helper contract rather than copying its CLI."""
    from src.ambit.filesystem_channel_runtime_linux import (
        FilesystemChannelLinuxSystem, FilesystemChannelLinuxSystemConfiguration,
    )
    return FilesystemChannelLinuxSystem(
        FilesystemChannelLinuxSystemConfiguration(executable)).cgroup_id(target)


def parse_cpu_stat(text: str, expected_pid: int) -> dict:
    left, right = text.find(' ('), text.rfind(') ')
    if left < 0 or right < left or int(text[:left]) != expected_pid:
        raise ValueError('owned process stat identity disagrees')
    fields = text[right + 2:].split()
    if len(fields) < 20:
        raise ValueError('owned process stat is truncated')
    user, system, started = (int(fields[index]) for index in (11, 12, 19))
    if min(user, system) < 0 or started <= 0:
        raise ValueError('owned process stat has invalid counters')
    return dict(pid=expected_pid, user_ticks=user, system_ticks=system, started_ticks=started)


def owned_usage(handle: subprocess.Popen) -> dict:
    """Read cumulative counters only for a child handle created by this probe."""
    if handle.poll() is not None:
        return dict(available=False, pid=handle.pid, reason='owned helper already exited')
    try:
        start = time.monotonic_ns()
        root = Path('/proc') / str(handle.pid)
        cpu = parse_cpu_stat((root / 'stat').read_text(), handle.pid)
        io = {}
        for line in (root / 'io').read_text().splitlines():
            name, value = line.split(':', 1)
            if name in ('rchar', 'wchar', 'syscr', 'syscw', 'read_bytes', 'write_bytes'):
                io[name] = int(value)
        scheduler = scheduler_snapshot(root)
        again = parse_cpu_stat((root / 'stat').read_text(), handle.pid)
        if again['started_ticks'] != cpu['started_ticks'] or handle.poll() is not None:
            raise ValueError('owned helper changed during counter inspection')
        return dict(cpu, available=True, io=io, scheduler=scheduler, inspected_from_monotonic_ns=start,
            inspected_until_monotonic_ns=time.monotonic_ns())
    except (OSError, ValueError) as error:
        return dict(available=False, pid=handle.pid, reason=str(error))


def usage_delta(before: dict, after: dict, ticks_per_second: int) -> dict:
    if not before.get('available') or not after.get('available'):
        return dict(available=False, before=before, after=after)
    if any(before[key] != after[key] for key in ('pid', 'started_ticks')):
        raise ValueError('owned helper lifetime changed')
    user = after['user_ticks'] - before['user_ticks']
    system = after['system_ticks'] - before['system_ticks']
    io = {key: after['io'][key] - value for key, value in before['io'].items()}
    if min(user, system, *io.values()) < 0 or ticks_per_second <= 0:
        raise ValueError('owned helper counters moved backwards')
    return dict(available=True, pid=before['pid'], started_ticks=before['started_ticks'],
        user_ticks=user, system_ticks=system, clock_ticks_per_second=ticks_per_second,
        cpu_nanoseconds=(user + system) * 1000000000 // ticks_per_second, io=io,
        scheduler=scheduler_delta(before.get('scheduler', {}), after.get('scheduler', {})))


def scheduler_snapshot(process: Path, setting: Path = Path('/proc/sys/kernel/sched_schedstats')) -> dict:
    """Read only; never enable kernel statistics or infer disabled zeroes as data."""
    try:
        enabled = setting.read_text().strip()
        fields = (process / 'schedstat').read_text().split()
        if enabled not in ('0', '1') or len(fields) != 3 or any(
                re.fullmatch('[0-9]+', field) is None for field in fields):
            raise ValueError('unsupported scheduler counters or enable setting')
        counters = dict(zip(('running_nanoseconds', 'runnable_wait_nanoseconds', 'timeslices'),
                            map(int, fields)))
        return dict(available=enabled == '1', enabled=enabled == '1', raw_counters=counters,
            scope='owned-main-thread-only', reason=None if enabled == '1' else 'kernel statistics disabled')
    except (OSError, ValueError) as error:
        return dict(available=False, scope='owned-main-thread-only', reason=str(error))


def scheduler_delta(before: dict, after: dict) -> dict:
    if not before.get('available') or not after.get('available'):
        return dict(available=False, before=before, after=after, scope='owned-main-thread-only')
    delta = {key: after['raw_counters'][key] - before['raw_counters'][key]
             for key in ('running_nanoseconds', 'runnable_wait_nanoseconds', 'timeslices')}
    if min(delta.values()) < 0:
        raise ValueError('scheduler counters moved backwards')
    return dict(available=True, scope='owned-main-thread-only', **delta)


def decode_write_timing(payload: bytes) -> dict:
    prefix = b'AMBIT_FILESYSTEM_WRITE_TIMING_V01 '
    lines = [line[len(prefix):] for line in payload.splitlines() if line.startswith(prefix)]
    if not lines:
        return dict(available=False, reason='selected binary did not emit write timing')
    if len(lines) != 1:
        raise ValueError('multiple native write timing reports')
    value = json.loads(lines[0])
    numeric = {'write_calls', 'timed_calls', 'clock_errors', 'completed_bytes',
        'wall_nanoseconds', 'cpu_nanoseconds', 'maximum_write_wall_nanoseconds',
        'cpu_nanoseconds_of_longest_write', 'calls_over_one_millisecond'}
    numeric |= {'wall_clock_resolution_nanoseconds', 'cpu_clock_resolution_nanoseconds',
                'resolution_limited_calls'}
    if (not isinstance(value, dict) or set(value) != numeric | {
            'schema_version', 'scope', 'timing_may_perturb_scheduling', 'clock_resolution_available'}
            or value['schema_version'] != 'ambit.filesystem-write-timing/v0.1'
            or value['scope'] != 'all-native-record-output-write-calls'
            or value['timing_may_perturb_scheduling'] is not True
            or type(value['clock_resolution_available']) is not bool
            or any(type(value[key]) is not int or value[key] < 0 for key in numeric)
            or value['timed_calls'] + value['clock_errors'] != value['write_calls']
            or value['cpu_nanoseconds'] > value['wall_nanoseconds'] + value['timed_calls'] * (
                value['wall_clock_resolution_nanoseconds'] + value['cpu_clock_resolution_nanoseconds'])
            or value['maximum_write_wall_nanoseconds'] > value['wall_nanoseconds']
            or value['cpu_nanoseconds_of_longest_write'] > value['cpu_nanoseconds']
            or value['cpu_nanoseconds_of_longest_write'] > value['maximum_write_wall_nanoseconds'] + (
                value['wall_clock_resolution_nanoseconds'] + value['cpu_clock_resolution_nanoseconds'])
            or value['resolution_limited_calls'] > value['timed_calls']
            or value['calls_over_one_millisecond'] > value['timed_calls']):
        raise ValueError('invalid native write timing report')
    available = value['clock_errors'] == 0 and value['timed_calls'] > 0 and value['clock_resolution_available']
    return dict(available=available,
        counters=value, reason=None if available else 'clock failure, unknown resolution or no timed output calls',
        off_cpu_interpretation='includes blocking and runnable scheduling delay; not separated')


def seal_case(directory: Path) -> str:
    """Bind the closed diagnostic's complete metadata/raw inventory, streaming."""
    from src.ambit.observer_storage_io import open_regular, write_new
    from src.ambit.slurm_observer_capture import _members
    from src.ambit.slurm_observer_service import _identity
    manifest = bytearray()
    for path in sorted(_members(directory, os.geteuid())):
        if path.name == 'SHA256SUMS' and path.parent == directory:
            raise FileExistsError('pressure case is already sealed')
        fd = open_regular(path, os.geteuid())
        try:
            os.fchmod(fd, 0o400)
            before = os.fstat(fd)
            digest = hashlib.sha256()
            with os.fdopen(os.dup(fd), 'rb') as stream:
                for block in iter(lambda: stream.read(1024 * 1024), b''):
                    digest.update(block)
            if _identity(before) != _identity(os.fstat(fd)):
                raise ValueError('pressure case changed during sealing')
            manifest.extend((digest.hexdigest() + '  ' + path.relative_to(directory).as_posix() + '\n').encode())
        finally:
            os.close(fd)
    write_new(directory / 'SHA256SUMS', bytes(manifest))
    return hashlib.sha256(manifest).hexdigest()


def run_case(root: Path, archive_parent: Path, selected: dict, *, label: str,
             session: str) -> dict:
    from src.ambit.filesystem_channel_runtime import (
        FilesystemChannelRuntimeConfiguration, _context, _runtime_provenance,
    )
    from src.ambit.filesystem_channel_runtime_linux import (
        FilesystemChannelLinuxSystem, FilesystemChannelLinuxSystemConfiguration,
    )
    from src.ambit.observer_capture_storage import CaptureStorage, _stop_owned
    from src.ambit.observer_storage_io import read_bytes, write_new
    from src.ambit.process_channel_runtime_linux import _read_ready
    from src.ambit.slurm_observer_capture import collector_commands, filesystem_ring_capacity
    from src.ambit.slurm_observer_service import _canonical
    from src.ambit.storage.jsonl_filesystem_sensor_records import encode_filesystem_sensor_record

    directory = root / label
    directory.mkdir(mode=0o700)
    native = directory / 'filesystem'
    native.mkdir(mode=0o700)
    cgroup = Path('/sys/fs/cgroup') / ('ambit-' + session + '-' + label)
    # mkdir is exclusive. Never reuse or move existing workloads into this group.
    cgroup.mkdir(mode=0o755)
    children = []
    collector = None
    storage = None
    storage_finish_attempted = False
    reader = producer = ready_reader = ready_writer = None
    try:
        profile = json.loads(json.dumps(selected))
        profile['capture_cgroup'] = str(cgroup)
        profile['storage']['spool'] = str(root / (label + '-spool'))
        profile['storage']['archive'] = str(archive_parent / (session + '-' + label + '-' + os.uname().nodename))
        # A fresh namespace is required even though the original data are untouched.
        for path in (profile['storage']['spool'], profile['storage']['archive']):
            if os.path.lexists(path):
                raise FileExistsError('pressure probe refuses existing storage')
        platform = FilesystemChannelLinuxSystem(FilesystemChannelLinuxSystemConfiguration(
            Path(profile['cgroup_probe']))).platform_identity()
        target_id = read_cgroup_identity(Path(profile['cgroup_probe']), cgroup)
        binding = dict(session_id=session, source_host=os.uname().nodename,
            boot_id=platform.boot_id, producer_instance_id=str(uuid.uuid4()),
            target_cgroup_id=target_id)
        configuration = FilesystemChannelRuntimeConfiguration(run_id=session,
            output_directory=native, cluster_name=profile['cluster_name'],
            target_cgroup=cgroup, target_cgroup_id=binding['target_cgroup_id'],
            collector=Path(profile['filesystem_collector']), bpf_object=Path(profile['filesystem_bpf']),
            ring_capacity_bytes=filesystem_ring_capacity(profile))
        configuration.validate_observer_candidate()
        write_new(native / 'runtime-provenance.json', _runtime_provenance(configuration))
        write_new(directory / 'profile.json', _canonical(profile))
        if label != 'direct-file':
            storage = CaptureStorage(profile, directory, binding, trusted_uid=0,
                defer_delivery_until_finish=(label == 'segmented-deferred-delivery'))
            reader, producer = os.pipe()
            os.set_blocking(reader, False)
        ready_reader, ready_writer = os.pipe()
        command = collector_commands(profile, binding, directory, ready_writer)['filesystem']
        if producer is not None:
            command += ['--record-output-fd', str(producer)]
        started_at = datetime.now(timezone.utc)
        started_boot = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
        with (native / 'collector.stdout').open('xb') as out, (native / 'collector.stderr').open('xb') as err:
            collector = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                pass_fds=tuple(fd for fd in (ready_writer, producer) if fd is not None),
                env={'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8'}, close_fds=True)
        os.close(ready_writer)
        ready_writer = None
        if producer is not None:
            os.close(producer)
            producer = None
        context = _context(configuration, collector.pid, started_at, started_boot, platform)
        write_new(native / 'context.jsonl', encode_filesystem_sensor_record(context))
        if storage is not None:
            storage.start_reader('filesystem', reader, collector.pid, progress_check=lambda: None)
            os.close(reader)
            reader = None
        owned_ready = ready_reader
        ready_reader = None
        token = _read_ready(owned_ready, profile['readiness_timeout_seconds'])
        if token != b'1' or collector.poll() is not None:
            raise ValueError('pressure collector was not ready')
        fixture = directory / 'fixture'
        write_new(fixture, b'fixed diagnostic open target\n')
        helpers = {'collector': collector}
        if storage is not None:
            helpers.update(recording=storage.readers['filesystem'])
            helpers.update({f'delivery-{index}': handle for index, handle in enumerate(storage.workers)})
        delivery_workers_during_load = sum(name.startswith('delivery-') for name in helpers)
        if label == 'segmented-deferred-delivery' and delivery_workers_during_load != 0:
            raise ValueError('deferred diagnostic started delivery during capture')
        usage_before = {name: owned_usage(handle) for name, handle in helpers.items()}
        locked_ns = 0
        with (storage.store.connection() if label == 'segmented-ledger-contention' else nullcontext()) as lock:
            if lock is not None:
                lock.execute('BEGIN IMMEDIATE')
                lock_started = time.monotonic_ns()
            for rank in range(4):
                with (directory / f'load-{rank}.stdout').open('xb') as out, (directory / f'load-{rank}.stderr').open('xb') as err:
                    children.append(subprocess.Popen([sys.executable, '-I', '-S', '-c', WORKER,
                        str(cgroup), str(fixture), '25000'], stdin=subprocess.DEVNULL, stdout=out,
                        stderr=err, close_fds=True, env={'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8'}))
            if lock is not None:
                # Positive control only: deliberately contend this probe's own
                # ledger, never the live observer or a measured workflow.
                time.sleep(1)
                lock.execute('ROLLBACK')
                locked_ns = time.monotonic_ns() - lock_started
        deadline = time.monotonic() + 45
        for child in children:
            if child.wait(timeout=max(.001, deadline - time.monotonic())) != 0:
                raise ValueError('private pressure load failed')
        usage_after = {name: owned_usage(handle) for name, handle in helpers.items()}
        activity = {name: usage_delta(usage_before[name], usage_after[name], os.sysconf('SC_CLK_TCK'))
            for name in helpers}
        collector.terminate()
        code = collector.wait(timeout=profile['stop_timeout_seconds'])
        if code not in (0, 1):
            raise ValueError('pressure collector failed rather than reporting native health')
        terminal = json.loads(read_bytes(native / 'collector-terminal.json', 0))
        write_timing = decode_write_timing(read_bytes(native / 'collector.stdout', 0))
        if (write_timing.get('counters') and terminal['userspace_write_failures'] == 0
                and write_timing['counters']['completed_bytes'] != terminal['events_written'] * 672):
            raise ValueError('native write timing and complete output bytes disagree')
        storage_report = None
        if storage is not None:
            storage_finish_attempted = True
            storage_report = storage.finish()
        storage = None
        if storage_report is not None and (storage_report['errors']
                or not storage_report['archive_publication_complete_for_closed_streams']):
            raise ValueError('pressure source storage did not close/archive completely')
        checkpoint_pin = None
        if label == 'segmented-deferred-delivery':
            checkpoint_bytes = read_bytes(directory / 'storage-deferred-delivery-checkpoint.json', 0)
            checkpoint = json.loads(checkpoint_bytes)
            if (checkpoint['event'] != 'delivery-start-request-after-local-closure'
                    or checkpoint['recording_readers']['filesystem']['returncode'] != 0
                    or checkpoint['recording_readers']['filesystem']['recording_report_sha256']
                    != hashlib.sha256(read_bytes(native / 'recording-report.json', 0)).hexdigest()
                    or len(storage_report['delivery_workers']) != profile['storage']['workers']):
                raise ValueError('deferred delivery closure checkpoint disagrees')
            checkpoint_pin = hashlib.sha256(checkpoint_bytes).hexdigest()
        loads = [json.loads(read_bytes(directory / f'load-{rank}.stdout', 0)) for rank in range(4)]
        if any(load['opens'] != 25000 or load['pid'] != child.pid
               or load['process_cpu_nanoseconds'] < 0 for load, child in zip(loads, children)):
            raise ValueError('pressure workload did not perform the declared operations')
        pressure = None if storage_report is None else storage_report['streams']['filesystem']['storage_pressure']
        result = dict(case=label, expected_fixture_opens=100000, loads=loads,
            filesystem_collector_sha256=profile['filesystem_collector_sha256'],
            filesystem_bpf_sha256=profile['filesystem_bpf_sha256'],
            host_cpu_count=os.cpu_count(), owner_affinity_cpus=sorted(os.sched_getaffinity(0)),
            owned_helper_activity=activity,
            collector_write_timing=write_timing,
            delivery_workers_during_load=delivery_workers_during_load,
            deferred_delivery_checkpoint_sha256=checkpoint_pin,
            delivery_start_phase=('not-applicable' if label == 'direct-file' else
                'after-local-source-closure' if label == 'segmented-deferred-delivery' else 'before-capture'),
            helper_counter_window='post-ready to load-child exit; includes injected hold, excludes final drain/closure',
            owned_helper_counters_before=usage_before, owned_helper_counters_after=usage_after,
            native_terminal=terminal, collector_returncode=code, storage_pressure=pressure,
            expected_operations_accounted=(terminal['kernel_operations_observed'] == 100000
                and terminal['ring_events_submitted'] + terminal['ring_reservation_failures'] == 100000),
            injected_ledger_hold_nanoseconds=locked_ns,
            ring_capacity_bytes=configuration.ring_capacity_bytes,
            private_cgroup=str(cgroup), native_source_semantics_replayed=False,
            measurement_complete=False)
        write_new(directory / 'result.json', _canonical(result))
        return dict(result, case_manifest_sha256=seal_case(directory))
    finally:
        # Only handles created above may be signalled. Original evidence and
        # cluster services are never inspected as possible cleanup targets.
        for child in children:
            if child.poll() is None:
                _stop_owned(child, 5)
        if collector is not None and collector.poll() is None:
            _stop_owned(collector, 15)
        for fd in (reader, producer, ready_reader, ready_writer):
            if fd is not None:
                os.close(fd)
        if storage is not None:
            if not storage_finish_attempted:
                storage.finish()
            else:
                # finish already attempted startup/closure. Reap only handles
                # still owned; never retry delivery startup after an error.
                for handle in (*storage.readers.values(), *storage.workers):
                    if handle.poll() is None:
                        _stop_owned(handle, 5)
        # rmdir can succeed only for this empty private group. Never recursive.
        cgroup.rmdir()


def run(value: dict) -> dict:
    from src.ambit.observer_storage_io import write_new
    from src.ambit.slurm_observer_capture import decode_capture_profile, _check_artifacts
    from src.ambit.slurm_observer_service import _canonical, _directory

    validate_request(value)
    if sys.platform != 'linux' or os.geteuid() != 0:
        raise ValueError('pressure probe requires the trusted Linux administrator')
    profile = decode_capture_profile(_canonical(value['profile']))
    if profile['schema_version'] != 'ambit.slurm-observer-capture-profile/v0.4':
        raise ValueError('pressure probe needs an explicitly continuous profile')
    _check_artifacts(profile, 0)
    profile = candidate_profile(profile, value.get('collector_candidate'))
    _check_artifacts(profile, 0)
    for name in ('output_parent', 'archive_parent'):
        path = Path(value[name])
        fd = _directory(path, 0)
        os.close(fd)
        space = os.statvfs(path)
        if space.f_bavail * space.f_frsize < 2 * 1024**3:
            raise ValueError('pressure probe requires two GiB free on both filesystems')
    root = Path(value['output_parent']) / value['probe_id']
    root.mkdir(mode=0o700)
    write_new(root / 'request.json', _canonical(value))
    cases = [run_case(root, Path(value['archive_parent']), profile,
        label=label, session=value['probe_id']) for label in CASES]
    report = summarize(cases)
    write_new(root / 'report.json', _canonical(report))
    return report


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--configuration', type=Path, required=True)
    parser.add_argument('--configuration-sha256', required=True)
    args = parser.parse_args()
    from src.ambit.observer_storage_io import read_bytes
    payload = read_bytes(args.configuration, 0)
    if hashlib.sha256(payload).hexdigest() != args.configuration_sha256:
        raise ValueError('pressure request pin disagrees')
    print(json.dumps(run(json.loads(payload)), sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
