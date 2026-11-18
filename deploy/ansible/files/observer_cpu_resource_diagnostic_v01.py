"""Bounded read-only host/probe resource snapshot; not live collector attribution."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import time


def read_file(path: Path, maximum: int = 65536) -> dict:
    descriptor = None
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise ValueError('resource is not a regular or kernel pseudo-file')
        with os.fdopen(os.dup(descriptor), 'rb') as stream:
            payload = stream.read(maximum + 1)
        if len(payload) > maximum:
            raise ValueError('resource snapshot exceeds its bound')
        return dict(available=True, text=payload.decode('utf-8'))
    except (OSError, ValueError) as error:
        return dict(available=False, reason=str(error))
    finally:
        if descriptor is not None:
            os.close(descriptor)


def cpu_ids(value: str) -> list[int]:
    result = set()
    value = value.strip()
    if not value:
        return []
    for item in value.split(','):
        if re.fullmatch('[0-9]+(?:-[0-9]+)?', item) is None:
            raise ValueError('unsupported CPU mask')
        bounds = list(map(int, item.split('-')))
        first, last = bounds[0], bounds[-1]
        if last < first or last > 1048575 or last - first >= 4096:
            raise ValueError('CPU mask exceeds supported diagnostic range')
        added = set(range(first, last + 1))
        if result & added or len(result | added) > 4096:
            raise ValueError('duplicate or excessive CPU mask')
        result.update(added)
    return sorted(result)


def cgroup_ancestry(membership: str, mountinfo: str) -> list[str]:
    paths = [line[3:] for line in membership.splitlines() if line.startswith('0::')]
    mounts = []
    for line in mountinfo.splitlines():
        fields = line.split()
        if ' - cgroup2 ' in line and len(fields) >= 7:
            mounts.append((fields[3], fields[4]))
    if len(paths) != 1 or mounts != [('/', '/sys/fs/cgroup')]:
        raise ValueError('unsupported or non-root cgroup-v2 mount view')
    path = paths[0]
    parts = path.split('/')[1:]
    if (not path.startswith('/') or '\x00' in path or len(parts) > 64
            or (path != '/' and any(part in ('', '.', '..') for part in parts))):
        raise ValueError('unsupported cgroup membership path')
    current, root = Path('/sys/fs/cgroup') / path.lstrip('/'), Path('/sys/fs/cgroup')
    return [str(current), *[str(parent) for parent in current.parents if parent == root or root in parent.parents]]


def pressure_snapshot() -> dict:
    return dict(monotonic_nanoseconds=time.monotonic_ns(),
        proc_stat=read_file(Path('/proc/stat'), 1048576),
        pressure={role: read_file(Path('/proc/pressure') / role) for role in ('cpu', 'io', 'memory')})


def collect(host: str, diagnostic_id: str, source_sha256: str) -> dict:
    started = pressure_snapshot()
    process = Path('/proc') / str(os.getpid())
    membership, mounts = read_file(process / 'cgroup'), read_file(process / 'mountinfo', 1048576)
    hierarchy = dict(available=False, reason='cgroup membership or mount view unavailable')
    if membership['available'] and mounts['available']:
        try:
            paths = cgroup_ancestry(membership['text'], mounts['text'])
            hierarchy = dict(available=True, ancestry_complete=True, groups=[dict(path=path,
                controls={name: read_file(Path(path) / name) for name in (
                    'cpu.max', 'cpu.stat', 'cpu.weight', 'cpu.pressure',
                    'cpuset.cpus', 'cpuset.cpus.effective', 'cpuset.cpus.partition')}) for path in paths])
        except ValueError as error:
            hierarchy = dict(available=False, reason=str(error))
    online = read_file(Path('/sys/devices/system/cpu/online'))
    topology = dict(available=False, reason='online CPU list unavailable')
    if online['available']:
        try:
            ids = cpu_ids(online['text'])
            topology = dict(available=True, scope='guest-visible-logical-CPU-topology-only', cpus=[dict(
                cpu=cpu, values={name: read_file(Path(f'/sys/devices/system/cpu/cpu{cpu}/topology') / name)
                    for name in ('physical_package_id', 'core_id', 'thread_siblings_list')}) for cpu in ids])
        except ValueError as error:
            topology = dict(available=False, reason=str(error))
    space = os.statvfs('/')
    # One bounded baseline interval. It is not a replay of prior capture pressure.
    time.sleep(1)
    return dict(schema_version='ambit.observer-cpu-resource-diagnostic/v0.1',
        diagnostic_id=diagnostic_id, host=host, source_sha256=source_sha256,
        boot_id=read_file(Path('/proc/sys/kernel/random/boot_id')),
        kernel_release=os.uname().release, logical_cpu_count=os.cpu_count(),
        probe_affinity_cpus=sorted(os.sched_getaffinity(0)),
        probe_cgroup_membership=membership, probe_cgroup_hierarchy=hierarchy,
        topology=topology, virtualization={name: read_file(Path('/sys/class/dmi/id') / name)
            for name in ('sys_vendor', 'product_name')},
        root_available_bytes=space.f_bavail * space.f_frsize,
        baseline_before=started, baseline_after=pressure_snapshot(),
        limits=['probe resource settings are not historical or live collector settings',
                'guest-visible topology does not establish physical host CPU exclusivity',
                'one-second baseline cannot diagnose past capture stalls'],
        verification='read-only-diagnostic', scientific_measurement=False,
        workflow_jobs_submitted=0, resource_settings_changed=False)


def main() -> int:
    host, label, pin = sys.argv[1:]
    if (sys.platform != 'linux' or os.geteuid() != 0 or os.uname().nodename != host
            or host not in ('white-lion-login', *(f'white-lion-node{i}' for i in range(4, 8)))
            or re.fullmatch('obs-cpu-[a-z0-9-]{1,40}', label) is None):
        raise ValueError('diagnostic host, owner or ID disagrees')
    original = sys.orig_argv
    actual = original[original.index('-c') + 1].encode('utf-8')
    if re.fullmatch('[0-9a-f]{64}', pin) is None or hashlib.sha256(actual).hexdigest() != pin:
        raise ValueError('diagnostic source pin disagrees')
    print(json.dumps(collect(host, label, pin), sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
