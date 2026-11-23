"""Administrative filesystem-pressure controls; never launches an HPC workflow.

Run only from the source-pinned Ansible wrapper. Each case owns a fresh cgroup,
load children, collectors and storage namespace. There are no Slurm, SPANK,
Apptainer or cluster-service operations. The injected ledger lock belongs solely
to this diagnostic; it is never applied to an existing capture.
"""
from __future__ import annotations

from collections.abc import Callable
from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone
import hashlib
from collections import Counter
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid


CASES = ('direct-file', 'segmented', 'segmented-deferred-delivery', 'segmented-ledger-contention')
RING_COMPARISON = (4_194_304, 16_777_216, 16_777_216, 4_194_304)
SCOPE_COMPARISON = ('root', 'narrow', 'narrow', 'root')
WORKER = r'''
import json,os,sys,time
cgroup,fixture,count=sys.argv[1:4]
if len(sys.argv)>=5 and sys.argv[4]:
    cpus={int(cpu) for cpu in sys.argv[4].split(',')}
    os.sched_setaffinity(0,cpus)
    if os.sched_getaffinity(0)!=cpus: raise ValueError('load CPU placement disagrees')
with open(cgroup+'/cgroup.procs','w',encoding='ascii') as stream:
    stream.write(str(os.getpid()))
if len(sys.argv)==6 and os.read(int(sys.argv[5]), 1)!=b'1':
    raise ValueError('load gate closed')
started=time.monotonic_ns();cpu_started=time.process_time_ns()
for ordinal in range(int(count)):
    descriptor=os.open(fixture,os.O_RDONLY|os.O_NOFOLLOW)
    os.close(descriptor)
finished=time.monotonic_ns()
print(json.dumps(dict(pid=os.getpid(),opens=int(count),elapsed_nanoseconds=finished-started,
    process_cpu_nanoseconds=time.process_time_ns()-cpu_started,
    started_monotonic_nanoseconds=started,finished_monotonic_nanoseconds=finished,
    affinity_cpus=sorted(os.sched_getaffinity(0)) if hasattr(os,'sched_getaffinity') else None)))
'''


def validate_request(value: dict) -> None:
    required = {'probe_id', 'output_parent', 'archive_parent', 'profile'}
    if (not isinstance(value, dict) or not required <= set(value)
            or set(value) - required - {'collector_candidate', 'cpu_placement_comparison',
                'cpu_capacity_comparison', 'native_handoff_candidate', 'delivery_priority_comparison',
                'ring_capacity_comparison', 'filesystem_scope_comparison'}
            or not isinstance(value['probe_id'], str)
            or re.fullmatch(r'obs-pressure-[a-z0-9-]{1,35}', value['probe_id']) is None):
        raise ValueError('invalid pressure probe request')
    if 'ring_capacity_comparison' in value and (
            value['ring_capacity_comparison'] is not True
            or set(value) != required | {'ring_capacity_comparison'}):
        raise ValueError('ring comparison changes only the filesystem ring capacity')
    if 'filesystem_scope_comparison' in value and (
            value['filesystem_scope_comparison'] is not True
            or set(value) != required | {'filesystem_scope_comparison'}):
        raise ValueError('scope comparison changes only the filesystem capture scope')
    if 'delivery_priority_comparison' in value and (
            value['delivery_priority_comparison'] is not True
            or 'cpu_placement_comparison' in value or 'cpu_capacity_comparison' in value):
        raise ValueError('delivery priority requires explicit true selection without CPU placement changes')
    if 'native_handoff_candidate' in value and (value['native_handoff_candidate'] is not True
            or 'collector_candidate' not in value):
        raise ValueError('native handoff requires explicit true selection and a pinned collector candidate')
    if 'cpu_placement_comparison' in value and 'cpu_capacity_comparison' in value:
        raise ValueError('select only one CPU comparison')
    if 'cpu_capacity_comparison' in value:
        control = value['cpu_capacity_comparison']
        if (not isinstance(control, dict) or set(control) != {'producer_cpus', 'observer_cpus'}
                or any(not isinstance(mask, list) or len(mask) < 2
                    or any(type(cpu) is not int or not 0 <= cpu <= 1048575 for cpu in mask)
                    or mask != sorted(set(mask)) for mask in control.values())
                or len(control['producer_cpus']) != 2
                or set(control['producer_cpus']) & set(control['observer_cpus'])):
            raise ValueError('invalid CPU capacity comparison')
    if 'cpu_placement_comparison' in value:
        placement = value['cpu_placement_comparison']
        if (not isinstance(placement, dict) or set(placement) != {'producer_cpu', 'other_cpu'}
                or any(type(cpu) is not int or cpu < 0 or cpu > 1048575 for cpu in placement.values())
                or placement['producer_cpu'] == placement['other_cpu']):
            raise ValueError('invalid CPU placement comparison')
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


def delivery_priority_cells() -> list[dict]:
    return [dict(cell=name, delivery_nice=nice) for name, nice in
            (('ordinary-1', 0), ('lower-delivery-1', 10),
             ('lower-delivery-2', 10), ('ordinary-2', 0))]


def summarize_delivery_priority(cases: list[dict]) -> dict:
    cells = delivery_priority_cells()
    if (len(cases) != len(cells) or any(case.get('case') != 'segmented'
            or case.get('delivery_priority') != cell for case, cell in zip(cases, cells))):
        raise ValueError('delivery priority cases disagree or are reordered')
    return dict(schema_version='ambit.observer-delivery-priority-comparison/v0.1',
        cases=cases, verification='priority-diagnostic-complete', scientific_measurement=False,
        all_final_helper_snapshots_available=all(bool(case.get('owned_helper_scheduling_after'))
            and all(facts.get('available') is True for facts in case['owned_helper_scheduling_after'].values())
            for case in cases),
        full_workflow_qualified=False, original_capture_loss_cause_established=False,
        workflow_jobs_submitted=0, scope='owned-archive-workers-relative-CPU-priority-only',
        limits=['nice is relative CPU scheduling weight, not a CPU quota or reservation',
                'I/O service and unrelated system/hypervisor work remain uncontrolled',
                'unpaced producers do not guarantee identical event arrival timing',
                'no measured workflow or installed service priority is changed'])


def owned_scheduling(handle: subprocess.Popen) -> dict:
    before = owned_usage(handle)
    if not before['available']:
        raise ValueError('owned scheduling identity unavailable')
    root = Path('/proc') / str(handle.pid)
    task_ids = sorted(int(path.name) for path in (root / 'task').iterdir())
    nice = os.getpriority(os.PRIO_PROCESS, handle.pid)
    tasks = [dict(tid=tid, nice=os.getpriority(os.PRIO_PROCESS, tid),
                  policy=os.sched_getscheduler(tid)) for tid in task_ids]
    cgroup = (root / 'cgroup').read_text()
    try:
        autogroup = (root / 'autogroup').read_text().strip()
    except FileNotFoundError:
        autogroup = None
    after = owned_usage(handle)
    if (not after['available'] or before['started_ticks'] != after['started_ticks']
            or task_ids != sorted(int(path.name) for path in (root / 'task').iterdir())):
        raise ValueError('owned scheduling identity changed')
    return dict(pid=handle.pid, started_ticks=before['started_ticks'], nice=nice,
        tasks=tasks, cgroup=cgroup, autogroup=autogroup,
        affinity_cpus=sorted(os.sched_getaffinity(handle.pid)))


def lower_owned_delivery_priority(handle: subprocess.Popen, nice: int) -> dict:
    if type(nice) is not int or nice not in (0, 10):
        raise ValueError('unsupported delivery nice value')
    before = owned_scheduling(handle)
    if (before['nice'] != 0 or len(before['tasks']) != 1
            or before['tasks'][0]['policy'] != os.SCHED_OTHER):
        raise ValueError('delivery priority requires an ordinary single-threaded child')
    os.setpriority(os.PRIO_PROCESS, handle.pid, nice)
    after = owned_scheduling(handle)
    if (after['started_ticks'] != before['started_ticks'] or after['nice'] != nice
            or after['tasks'] != [dict(tid=handle.pid, nice=nice, policy=os.SCHED_OTHER)]
            or any(after[key] != before[key] for key in ('cgroup', 'autogroup', 'affinity_cpus'))):
        raise ValueError('delivery priority readback disagrees')
    return after


def placement_cells(placement: dict, available: set[int]) -> list[dict]:
    producer, other = placement['producer_cpu'], placement['other_cpu']
    if not {producer, other} <= available:
        raise ValueError('CPU placement requires two currently available CPUs')
    return [dict(cell=cell, producer_cpu=producer, observer_cpu=cpu)
        for cell, cpu in (('shared-1', producer), ('split-1', other),
                         ('split-2', other), ('shared-2', producer))]


def capacity_cells(control: dict, available: set[int]) -> list[dict]:
    producer, observer = control['producer_cpus'], control['observer_cpus']
    if not set(producer + observer) <= available:
        raise ValueError('CPU capacity comparison requires all requested CPUs; no smaller-host fallback')
    return [dict(cell=cell, producer_cpus=list(producer), observer_cpus=list(mask))
        for cell, mask in (('shared-1', producer), ('split-1', observer),
                          ('split-2', observer), ('shared-2', producer))]


def placement_role(placement: dict, role: str) -> list[int]:
    return placement[role + '_cpus'] if role + '_cpus' in placement else [placement[role + '_cpu']]


def summarize_placement(cases: list[dict], cells: list[dict], *, capacity: bool = False) -> dict:
    if (len(cases) != 4 or len(cells) != 4
            or any(case.get('case') != 'segmented' or case.get('cpu_placement') != cell
                   for case, cell in zip(cases, cells))):
        raise ValueError('CPU placement cases disagree or are reordered')
    return dict(schema_version=('ambit.observer-cpu-capacity-control/v0.1' if capacity else
        'ambit.observer-cpu-placement/v0.1'), cases=cases,
        all_final_helper_snapshots_available=all(bool(case.get('owned_helper_placement_after'))
            and all(facts.get('available') is True for facts in case['owned_helper_placement_after'].values())
            for case in cases),
        verification='placement-diagnostic-complete', scientific_measurement=False,
        original_capture_loss_cause_established=False, full_workflow_qualified=False,
        workflow_jobs_submitted=0, additional_cpu_capacity_tested=False,
        additional_cpu_availability_tested=capacity,
        physical_cpu_exclusivity_established=False,
        scope='owned-diagnostic-process-placement-only',
        limits=[('shared control has two-CPU generators and observers on the same guest; '
                 'it is not a replay of the historical two-vCPU guest' if capacity else
                 'artificial shared-CPU control is not the previous unrestricted baseline'),
                'fixed producer affinity does not guarantee identical event arrival timing',
                'affinity does not exclude unrelated system work or hypervisor contention'])


@contextmanager
def own_cpu_placement(cpu: int | list[int]):
    """Constrain only this single-threaded probe; its future children inherit."""
    previous = os.sched_getaffinity(0)
    desired = set(cpu) if isinstance(cpu, list) else {cpu}
    if not desired or not desired <= previous or len(list(Path('/proc/self/task').iterdir())) != 1:
        raise ValueError('CPU placement requires an available CPU and a single-threaded owner')
    try:
        os.sched_setaffinity(0, desired)
        if os.sched_getaffinity(0) != desired:
            raise ValueError('owner CPU placement disagrees')
        yield
    finally:
        os.sched_setaffinity(0, previous)
        if os.sched_getaffinity(0) != previous:
            raise ValueError('owner CPU affinity restoration disagrees')


def owned_placement(handle: subprocess.Popen, cpu: int | list[int]) -> dict:
    """Verify a retained child identity and its current main-thread affinity."""
    before = owned_usage(handle)
    if not before['available']:
        raise ValueError('owned CPU placement identity unavailable')
    actual = sorted(os.sched_getaffinity(handle.pid))
    desired = sorted(cpu) if isinstance(cpu, list) else [cpu]
    after = owned_usage(handle)
    if (not after['available'] or before['started_ticks'] != after['started_ticks']
            or actual != desired):
        raise ValueError('owned CPU placement identity or affinity disagrees')
    return dict(pid=handle.pid, started_ticks=before['started_ticks'], affinity_cpus=actual,
        scope='owned-main-thread-snapshot', inspected_monotonic_nanoseconds=time.monotonic_ns())


def final_owned_snapshot(handle: subprocess.Popen, initial: dict, inspect: Callable[[], dict]) -> dict:
    """An exited child has no final live attributes; retain its exit and source health."""
    if (initial.get('pid') != handle.pid or type(initial.get('started_ticks')) is not int
            or initial['started_ticks'] <= 0):
        raise ValueError('initial helper identity disagrees')

    def exited(error: Exception | None = None) -> dict:
        result = dict(available=False, pid=handle.pid,
            initial_started_ticks=initial['started_ticks'], returncode=handle.returncode,
            final_attributes_verified=False, reason='owned helper exited before final inspection')
        if error is not None:
            result['inspection_error'] = f'{type(error).__name__}: {error}'
        return result

    if handle.poll() is not None:
        return exited()
    try:
        facts = inspect()
    except (OSError, ValueError) as error:
        if handle.poll() is not None:
            return exited(error)
        raise
    # A successfully observed different lifetime is an error even if it exits later.
    if facts.get('pid') != initial['pid'] or facts.get('started_ticks') != initial['started_ticks']:
        raise ValueError('final helper lifetime disagrees')
    return dict(facts, available=True)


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
    """Read task sched_info counters; the auxiliary SCHEDSTATS knob is not their gate."""
    try:
        fields = (process / 'schedstat').read_text().split()
        if len(fields) != 3 or any(
                re.fullmatch('[0-9]+', field) is None for field in fields):
            raise ValueError('unsupported scheduler counters')
        counters = dict(zip(('running_nanoseconds', 'runnable_wait_nanoseconds', 'timeslices'),
                            map(int, fields)))
        try:
            enabled = setting.read_text().strip()
            auxiliary = enabled == '1' if enabled in ('0', '1') else None
        except OSError:
            auxiliary = None
        return dict(available=True, auxiliary_schedstats_enabled=auxiliary, raw_counters=counters,
            scope='owned-main-thread-only', reason=None)
    except (OSError, ValueError) as error:
        return dict(available=False, scope='owned-main-thread-only', reason=str(error))


def scheduler_delta(before: dict, after: dict) -> dict:
    # Retained012 snapshots contain valid raw counters despite a mistaken
    # available=False label based on the unrelated auxiliary stats switch.
    keys = {'running_nanoseconds', 'runnable_wait_nanoseconds', 'timeslices'}
    if 'raw_counters' not in before or 'raw_counters' not in after:
        return dict(available=False, before=before, after=after, scope='owned-main-thread-only')
    for snapshot in (before, after):
        values = snapshot['raw_counters']
        if (not isinstance(values, dict) or set(values) != keys
                or any(type(value) is not int or value < 0 for value in values.values())):
            raise ValueError('invalid scheduler counters')
    delta = {key: after['raw_counters'][key] - before['raw_counters'][key]
             for key in ('running_nanoseconds', 'runnable_wait_nanoseconds', 'timeslices')}
    if min(delta.values()) < 0:
        raise ValueError('scheduler counters moved backwards')
    if delta['running_nanoseconds'] == 0 and delta['timeslices'] == 0:
        return dict(available=False, reason='counter collection activity not established',
                    before=before, after=after, scope='owned-main-thread-only')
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


def decode_async_output(payload: bytes) -> dict:
    prefix = b'AMBIT_FILESYSTEM_ASYNC_OUTPUT_V01 '
    reports = [line[len(prefix):] for line in payload.splitlines() if line.startswith(prefix)]
    if not reports:
        return dict(available=False, counters=None)
    if len(reports) != 1:
        raise ValueError('duplicate native async output metadata')
    value = json.loads(reports[0])
    numeric = {'capacity_bytes', 'accepted_bytes', 'written_bytes', 'maximum_queued_bytes',
        'overflow_failures', 'write_failed', 'shutdown_timeouts', 'shutdown_milliseconds',
        'poll_wait_calls', 'poll_wait_nanoseconds', 'poll_clock_errors'}
    if (not isinstance(value, dict)
            or set(value) != numeric | {'schema_version', 'memory_bytes_are_durable'}
            or value['schema_version'] != 'ambit.filesystem-async-output/v0.1'
            or value['memory_bytes_are_durable'] is not False
            or any(type(value[name]) is not int or value[name] < 0 for name in numeric)
            or not 1 <= value['capacity_bytes'] <= 16 * 1024**2
            or value['written_bytes'] > value['accepted_bytes']
            or value['accepted_bytes'] % 672
            or value['maximum_queued_bytes'] > value['capacity_bytes']
            or value['maximum_queued_bytes'] > value['accepted_bytes']
            or value['write_failed'] not in (0, 1)
            or (value['write_failed'] == 0 and value['written_bytes'] != value['accepted_bytes'])
            or (value['shutdown_timeouts'] > 0 and value['write_failed'] == 0)
            or value['poll_clock_errors'] > value['poll_wait_calls']
            or not 1 <= value['shutdown_milliseconds'] <= 5000):
        raise ValueError('invalid native async output metadata')
    return dict(available=True, counters=value)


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


def replay_scope_load(profile: dict, storage_report: dict, storage_root: Path,
                      jobs: list, loads: list, terminal: dict) -> dict:
    from src.ambit.filesystem_sensor_abi import decode_filesystem_open_record
    from src.ambit.observer_segment_storage import FilesystemArchive, iter_archive_records

    summary = storage_report['streams']['filesystem']
    receipt = storage_report['archive_terminal_receipts']['filesystem']
    archive = FilesystemArchive(Path(profile['storage']['archive']), create=False)
    records = iter_archive_records(archive, summary['stream_id'], expected_terminal_sha256=receipt['terminal_sha256'])
    expected, observed = Counter(), Counter()
    known = {load['pid']: job for load, job in zip(loads, jobs)}
    for role, _, _, _, attempts in jobs:
        expected[role] += attempts
    seen = 0
    for raw in records:
        record = decode_filesystem_open_record(raw)
        seen += 1
        job = known.get(record.tgid)
        if job is None or record.input_path != os.fsencode(job[3]):
            continue
        role, _, cgroup_id, _, _ = job
        if record.cgroup_id != cgroup_id or record.result < 0 or not record.object_enriched:
            raise ValueError('retained fixture operation does not match the known cgroup and successful open')
        observed[role] += 1
    if seen != terminal['events_written'] or any(observed[key] > count for key, count in expected.items()):
        raise ValueError('scope probe replay and reported event accounting disagree')
    return dict(archive=str(archive.root), terminal_sha256=receipt['terminal_sha256'],
        stream_id=summary['stream_id'], recording_report=str(storage_root / 'filesystem/recording-report.json'),
        other_observed=seen - sum(observed.values()), roles={
            key: dict(expected=count, archived=observed[key]) for key, count in expected.items()})


def run_case(root: Path, archive_parent: Path, selected: dict, *, label: str,
             session: str, placement: dict | None = None, native_handoff: bool = False,
             delivery_priority: dict | None = None, filesystem_scope: str | None = None) -> dict:
    from src.ambit.filesystem_channel_runtime import (
        FilesystemChannelRuntimeConfiguration, _context, _runtime_provenance,
    )
    from src.ambit.filesystem_channel_runtime_linux import (
        FilesystemChannelLinuxSystem, FilesystemChannelLinuxSystemConfiguration,
    )
    from src.ambit.observer_capture_storage import CaptureStorage, _stop_owned
    from src.ambit.observer_pipe_buffer import DEFAULT_PREFETCH_BYTES
    from src.ambit.observer_storage_io import read_bytes, write_new
    from src.ambit.process_channel_runtime_linux import _read_ready
    from src.ambit.slurm_observer_capture import collector_commands, filesystem_ring_capacity, source_capture_scope
    from src.ambit.slurm_observer_service import _canonical
    from src.ambit.storage.jsonl_filesystem_sensor_records import encode_filesystem_sensor_record

    directory = root / label
    directory.mkdir(mode=0o700)
    native = directory / 'filesystem'
    native.mkdir(mode=0o700)
    cgroup = Path('/sys/fs/cgroup') / ('ambit-' + session + '-' + label)
    # mkdir is exclusive. Never reuse or move existing workloads into this group.
    cgroup.mkdir(mode=0o755)
    private_groups = [cgroup]
    children = []
    collector = None
    storage = None
    storage_finish_attempted = False
    reader = producer = ready_reader = ready_writer = None
    try:
        profile = json.loads(json.dumps(selected))
        if filesystem_scope is None:
            profile['capture_cgroup'] = str(cgroup)
        else:
            profile['filesystem_ring_capacity_bytes'] = 16_777_216
            workflow = cgroup / 'workflow'
            if filesystem_scope == 'narrow':
                profile['filesystem_capture_cgroup'] = str(workflow)
            for group in (workflow, *(workflow / name for name in ('controller', 'preparation', 'worker')),
                          cgroup / 'background'):
                group.mkdir()
                private_groups.append(group)
        profile['storage']['spool'] = str(root / (label + '-spool'))
        profile['storage']['archive'] = str(archive_parent / (session + '-' + label + '-' + os.uname().nodename))
        # A fresh namespace is required even though the original data are untouched.
        for path in (profile['storage']['spool'], profile['storage']['archive']):
            if os.path.lexists(path):
                raise FileExistsError('pressure probe refuses existing storage')
        platform = FilesystemChannelLinuxSystem(FilesystemChannelLinuxSystemConfiguration(
            Path(profile['cgroup_probe']))).platform_identity()
        cgroup_probe = Path(profile['cgroup_probe'])
        target_id = read_cgroup_identity(cgroup_probe, Path(profile['capture_cgroup']))
        binding = dict(session_id=session, source_host=os.uname().nodename,
            boot_id=platform.boot_id, producer_instance_id=str(uuid.uuid4()),
            target_cgroup_id=target_id)
        if filesystem_scope == 'narrow':
            binding['filesystem_target_cgroup_id'] = read_cgroup_identity(cgroup_probe, workflow)
        target_path, filesystem_id = source_capture_scope(profile, binding, 'filesystem')
        configuration = FilesystemChannelRuntimeConfiguration(run_id=session,
            output_directory=native, cluster_name=profile['cluster_name'],
            target_cgroup=Path(target_path), target_cgroup_id=filesystem_id,
            collector=Path(profile['filesystem_collector']), bpf_object=Path(profile['filesystem_bpf']),
            ring_capacity_bytes=filesystem_ring_capacity(profile))
        configuration.validate_observer_candidate()
        write_new(native / 'runtime-provenance.json', _runtime_provenance(configuration))
        write_new(directory / 'profile.json', _canonical(profile))
        if label != 'direct-file':
            storage = CaptureStorage(profile, directory, binding, trusted_uid=0,
                defer_delivery_until_finish=(label == 'segmented-deferred-delivery'),
                prefetch_bytes=0 if native_handoff else DEFAULT_PREFETCH_BYTES)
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
        if filesystem_scope is None:
            fixture = directory / 'fixture'
            write_new(fixture, b'fixed diagnostic open target\n')
            jobs = [('fixture', cgroup, target_id, fixture, 25000)] * 4
        else:
            jobs = []
            for role in ('controller', 'preparation', 'worker', 'background'):
                group = cgroup / role if role == 'background' else workflow / role
                fixture = directory / f'fixture-{role}'
                write_new(fixture, b'fixed diagnostic open target\n')
                job = (role, group, read_cgroup_identity(cgroup_probe, group), fixture,
                       25000 if role == 'background' else 1000)
                jobs.extend([job] * (4 if role == 'background' else 1))
        helpers = {'collector': collector}
        if storage is not None:
            helpers.update(recording=storage.readers['filesystem'])
            helpers.update({f'delivery-{index}': handle for index, handle in enumerate(storage.workers)})
        delivery_workers_during_load = sum(name.startswith('delivery-') for name in helpers)
        if label == 'segmented-deferred-delivery' and delivery_workers_during_load != 0:
            raise ValueError('deferred diagnostic started delivery during capture')
        scheduling = None
        if delivery_priority is not None:
            if label != 'segmented' or delivery_workers_during_load != profile['storage']['workers']:
                raise ValueError('delivery priority requires all continuous delivery workers')
            scheduling = {name: owned_scheduling(handle) for name, handle in helpers.items()}
            baseline = scheduling['recording']
            if any(facts['nice'] != 0
                    or facts['cgroup'] != baseline['cgroup']
                    or facts['autogroup'] != baseline['autogroup']
                    or any(task['nice'] != 0 or task['policy'] != os.SCHED_OTHER
                           for task in facts['tasks']) for facts in scheduling.values()):
                raise ValueError('priority comparison requires shared scheduling groups and ordinary helpers')
            for name, handle in helpers.items():
                if name.startswith('delivery-'):
                    scheduling[name] = lower_owned_delivery_priority(handle, delivery_priority['delivery_nice'])
        usage_before = {name: owned_usage(handle) for name, handle in helpers.items()}
        placement_before = None if placement is None else {
            name: owned_placement(handle, placement_role(placement, 'observer')) for name, handle in helpers.items()}
        locked_ns = 0
        with (storage.store.connection() if label == 'segmented-ledger-contention' else nullcontext()) as lock:
            if lock is not None:
                lock.execute('BEGIN IMMEDIATE')
                lock_started = time.monotonic_ns()
            gate = os.pipe() if filesystem_scope is not None else None
            try:
                for rank, (_, group, _, fixture, attempts) in enumerate(jobs):
                    with (directory / f'load-{rank}.stdout').open('xb') as out, (directory / f'load-{rank}.stderr').open('xb') as err:
                        load_command = [sys.executable, '-I', '-S', '-c', WORKER,
                            str(group), str(fixture), str(attempts)]
                        if placement is not None:
                            load_command.append(','.join(map(str, placement_role(placement, 'producer'))))
                        if gate is not None:
                            load_command.extend(['', str(gate[0])])
                        children.append(subprocess.Popen(load_command, stdin=subprocess.DEVNULL, stdout=out,
                            stderr=err, pass_fds=(gate[0],) if gate else (), close_fds=True,
                            env={'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8'}))
                if gate is not None:
                    os.write(gate[1], b'1' * len(jobs))
            finally:
                if gate is not None:
                    for fd in gate:
                        os.close(fd)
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
        scheduling_after = None if scheduling is None else {
            name: final_owned_snapshot(handle, scheduling[name],
                lambda h=handle: owned_scheduling(h))
            for name, handle in helpers.items()}
        placement_after = None if placement is None else {
            name: final_owned_snapshot(handle, placement_before[name],
                lambda h=handle: owned_placement(h, placement_role(placement, 'observer')))
            for name, handle in helpers.items()}
        helper_exits = {name: handle.poll() for name, handle in helpers.items()}
        activity = {name: usage_delta(usage_before[name], usage_after[name], os.sysconf('SC_CLK_TCK'))
            for name in helpers}
        collector.terminate()
        code = collector.wait(timeout=profile['stop_timeout_seconds'])
        if code not in (0, 1):
            raise ValueError('pressure collector failed rather than reporting native health')
        terminal = json.loads(read_bytes(native / 'collector-terminal.json', 0))
        write_timing = decode_write_timing(read_bytes(native / 'collector.stdout', 0))
        async_output = decode_async_output(read_bytes(native / 'collector.stdout', 0))
        if async_output['available'] and not native_handoff:
            raise ValueError('native handoff requires explicit memory relocation selection')
        if native_handoff and label != 'direct-file' and not async_output['available']:
            raise ValueError('native handoff candidate did not report its queue')
        if async_output['available'] and (
                async_output['counters']['written_bytes'] // 672 != terminal['events_written']
                or (terminal['userspace_write_failures'] == 0 and (
                    async_output['counters']['written_bytes'] != terminal['events_written'] * 672
                    or async_output['counters']['accepted_bytes'] != terminal['events_written'] * 672
                    or async_output['counters']['write_failed'] != 0
                    or async_output['counters']['overflow_failures'] != 0
                    or async_output['counters']['shutdown_timeouts'] != 0))):
            raise ValueError('native handoff and terminal accounting disagree')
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
        loads = [json.loads(read_bytes(directory / f'load-{rank}.stdout', 0)) for rank in range(len(jobs))]
        if any(load['opens'] != job[-1] or load['pid'] != child.pid
               or load['process_cpu_nanoseconds'] < 0 for load, child, job in zip(loads, children, jobs)):
            raise ValueError('pressure workload did not perform the declared operations')
        if placement is not None and any(load['affinity_cpus'] != placement_role(placement, 'producer')
                for load in loads):
            raise ValueError('load CPU placement disagrees')
        pressure = None if storage_report is None else storage_report['streams']['filesystem']['storage_pressure']
        if native_handoff and pressure is not None and (
                pressure['pipe_buffer'] is not None
                or storage_report['streams']['filesystem'].get('prefetch_capacity_bytes') != 0):
            raise ValueError('native handoff comparison retained the downstream prefetch queue')
        expected = sum(job[-1] for job in jobs)
        result = dict(case=label, expected_fixture_opens=expected, loads=loads,
            owned_helper_returncodes_after_load=helper_exits,
            delivery_priority=delivery_priority, owned_helper_scheduling_before=scheduling,
            owned_helper_scheduling_after=scheduling_after,
            cpu_placement=placement, owned_helper_placement_before=placement_before,
            owned_helper_placement_after=placement_after,
            filesystem_collector_sha256=profile['filesystem_collector_sha256'],
            filesystem_bpf_sha256=profile['filesystem_bpf_sha256'],
            host_cpu_count=os.cpu_count(), owner_affinity_cpus=sorted(os.sched_getaffinity(0)),
            owned_helper_activity=activity,
            collector_write_timing=write_timing,
            native_async_output=async_output,
            recorder_prefetch_bytes=(None if storage_report is None else
                0 if native_handoff else DEFAULT_PREFETCH_BYTES),
            delivery_workers_during_load=delivery_workers_during_load,
            deferred_delivery_checkpoint_sha256=checkpoint_pin,
            delivery_start_phase=('not-applicable' if label == 'direct-file' else
                'after-local-source-closure' if label == 'segmented-deferred-delivery' else 'before-capture'),
            helper_counter_window='post-ready to load-child exit; includes injected hold, excludes final drain/closure',
            owned_helper_counters_before=usage_before, owned_helper_counters_after=usage_after,
            native_terminal=terminal, collector_returncode=code, storage_pressure=pressure,
            expected_operations_accounted=(terminal['kernel_operations_observed'] == expected
                and terminal['ring_events_submitted'] + terminal['ring_reservation_failures'] == expected),
            injected_ledger_hold_nanoseconds=locked_ns,
            ring_capacity_bytes=configuration.ring_capacity_bytes,
            private_cgroup=str(cgroup), native_source_semantics_replayed=False,
            measurement_complete=False)
        if filesystem_scope is not None:
            result.update(filesystem_scope=filesystem_scope, capture_cgroup=target_path, target_cgroup_id=filesystem_id,
                fixture_replay=replay_scope_load(profile, storage_report, directory, jobs, loads, terminal))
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
        for group in reversed(private_groups):
            group.rmdir()


def run(value: dict) -> dict:
    from src.ambit.observer_storage_io import write_new
    from src.ambit.slurm_observer_capture import decode_capture_profile, _check_artifacts
    from src.ambit.slurm_observer_service import _canonical, _directory

    validate_request(value)
    if sys.platform != 'linux' or os.geteuid() != 0:
        raise ValueError('pressure probe requires the trusted Linux administrator')
    if value.get('delivery_priority_comparison', False) and (
            os.getpriority(os.PRIO_PROCESS, 0) != 0 or os.sched_getscheduler(0) != os.SCHED_OTHER):
        raise ValueError('delivery priority comparison requires an ordinary nice-0 owner')
    initial_affinity = os.sched_getaffinity(0)
    cells = None if 'cpu_placement_comparison' not in value else placement_cells(
        value['cpu_placement_comparison'], initial_affinity)
    capacity = 'cpu_capacity_comparison' in value
    if capacity:
        cells = capacity_cells(value['cpu_capacity_comparison'], initial_affinity)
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
    if value.get('filesystem_scope_comparison', False):
        cases = []
        native_handoff = profile.get('recording_policy', {}).get('filesystem_output_mode') == 'native-async-v0.1'
        for index, scope in enumerate(SCOPE_COMPARISON, 1):
            directory = root / f'scope-{index}'
            directory.mkdir(mode=0o700)
            cases.append(run_case(directory, Path(value['archive_parent']), profile, label='segmented',
                session=value['probe_id'] + f'-s{index}', filesystem_scope=scope, native_handoff=native_handoff))
        report = dict(schema_version='ambit.filesystem-capture-scope-comparison/v0.1', cases=cases,
            host=os.uname().nodename, workflow_jobs_submitted=0, scientific_measurement=False)
    elif value.get('ring_capacity_comparison', False):
        cases = []
        for index, ring in enumerate(RING_COMPARISON, 1):
            directory = root / f'ring-{index}'
            directory.mkdir(mode=0o700)
            cases.append(run_case(directory, Path(value['archive_parent']),
                {**profile, 'filesystem_ring_capacity_bytes': ring},
                label='segmented', session=value['probe_id'] + f'-r{index}'))
        report = dict(schema_version='ambit.filesystem-ring-capacity-comparison/v0.1',
            cases=cases, host=os.uname().nodename, scope='private-four-producer-openat-bursts',
            workflow_jobs_submitted=0, scientific_measurement=False)
    elif value.get('delivery_priority_comparison', False):
        cases = []
        for index, cell in enumerate(delivery_priority_cells()):
            directory = root / cell['cell']
            directory.mkdir(mode=0o700)
            cases.append(run_case(directory, Path(value['archive_parent']), profile,
                label='segmented', session=value['probe_id'] + f'-n{index + 1}',
                native_handoff=value.get('native_handoff_candidate', False), delivery_priority=cell))
        report = summarize_delivery_priority(cases)
    elif cells is None:
        cases = [run_case(root, Path(value['archive_parent']), profile,
            label=label, session=value['probe_id'],
            native_handoff=value.get('native_handoff_candidate', False)) for label in CASES]
        report = summarize(cases)
    else:
        cases = []
        for index, cell in enumerate(cells):
            directory = root / cell['cell']
            directory.mkdir(mode=0o700)
            with own_cpu_placement(placement_role(cell, 'observer')):
                cases.append(run_case(directory, Path(value['archive_parent']), profile,
                    label='segmented', session=value['probe_id'] + f'-p{index + 1}', placement=cell,
                    native_handoff=value.get('native_handoff_candidate', False)))
        report = summarize_placement(cases, cells, capacity=capacity)
        restored_affinity = os.sched_getaffinity(0)
        if restored_affinity != initial_affinity:
            raise ValueError('CPU placement comparison did not restore owner affinity')
        report.update(owner_affinity_before=sorted(initial_affinity),
            owner_affinity_after=sorted(restored_affinity))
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
