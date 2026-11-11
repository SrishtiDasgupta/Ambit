"""Read-only service implementation probe, never an authority/qualification source.

Standalone standard-library entry point for a source-pinned administrative probe.
Two snapshots expose changes; agreement does not prove continuity between them.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import stat
import subprocess
import time

SCHEMA = 'ambit.service-runtime-diagnostic/v0.1'
_PROPERTIES = ('MainPID', 'InvocationID', 'ActiveState', 'SubState', 'ControlGroup',
               'FragmentPath', 'ExecMainStartTimestampMonotonic')


def parse_process_stat(raw: str, *, expected_pid: int) -> dict[str, int]:
    """Read PID and start ticks without splitting a parenthesized comm field."""
    match = re.fullmatch(r'([0-9]+) \(.*\) (.*)\n?', raw, re.DOTALL)
    if match is None or int(match[1]) != expected_pid:
        raise ValueError('service process stat identity disagrees')
    fields = match[2].split()
    if len(fields) < 20 or not fields[19].isdigit() or int(fields[19]) <= 0:
        raise ValueError('service process start time is unavailable')
    return {'pid': expected_pid, 'start_ticks': int(fields[19])}


def parse_unit(raw: str) -> dict[str, str]:
    """Reject absent, duplicated or inactive systemd process selection."""
    result: dict[str, str] = {}
    for line in raw.splitlines():
        key, separator, value = line.partition('=')
        if not separator or key in result:
            raise ValueError('service unit properties are invalid')
        result[key] = value
    if (not result.get('MainPID', '').isdigit() or int(result['MainPID']) <= 0
            or result.get('ActiveState') != 'active' or result.get('SubState') != 'running'
            or not result.get('InvocationID')):
        raise ValueError('service unit has no active process invocation')
    return result


def parse_tcp_table(raw: str, *, family: str) -> list[dict[str, object]]:
    """Retain kernel address hex; select ownership separately through socket inode."""
    lines = raw.splitlines()
    if family not in ('ipv4', 'ipv6') or not lines or 'local_address' not in lines[0] or 'inode' not in lines[0]:
        raise ValueError('service TCP table header is invalid')
    width = 8 if family == 'ipv4' else 32
    rows = []
    for line in lines[1:]:
        fields = line.split()
        if len(fields) < 10:
            raise ValueError('service TCP table row is invalid')
        match = re.fullmatch(r'([0-9A-Fa-f]{%d}):([0-9A-Fa-f]{4})' % width, fields[1])
        if match is None or not fields[9].isdigit() or not re.fullmatch('[0-9A-Fa-f]{2}', fields[3]):
            raise ValueError('service TCP table address or inode is invalid')
        rows.append({'family': family, 'local_address_hex': match[1].upper(),
                     'port': int(match[2], 16), 'state': fields[3].upper(), 'socket_inode': int(fields[9])})
    return rows


def select_owned_listeners(rows: list[dict[str, object]], descriptors: dict[str, str]) -> list[dict[str, object]]:
    """Join only exact socket inodes; another process on the same port is excluded."""
    owners: dict[int, list[int]] = {}
    for fd, target in descriptors.items():
        match = re.fullmatch(r'socket:\[([0-9]+)\]', target)
        if match is not None and fd.isdigit():
            owners.setdefault(int(match[1]), []).append(int(fd))
    return sorted(({k: v for k, v in row.items() if k != 'state'} |
                   {'fds': sorted(owners[row['socket_inode']])}
                   for row in rows if row['state'] == '0A' and row['socket_inode'] in owners),
                  key=lambda row: (row['family'], row['local_address_hex'], row['port'], row['socket_inode']))


def assess_views(before: dict[str, object], after: dict[str, object]) -> dict[str, object]:
    """No snapshot, even consistent, may authenticate historical RPCs."""
    keys = ('boot_id', 'unit', 'process', 'network_namespace', 'executable', 'owned_listeners')
    changed = [key for key in keys if key not in before or key not in after or before[key] != after[key]]
    if before.get('descriptor_errors') or after.get('descriptor_errors'):
        changed.append('descriptor-inventory-incomplete')
    return {'snapshot_consistent': not changed, 'changed_fields': changed,
            'service_identity_established': False, 'rpc_attribution_established': False,
            'continuous_coverage_established': False, 'historical_contacts_attributed': False,
            'platform_qualified': False}


def _read(path: Path, limit: int = 2 * 1024 * 1024) -> str:
    with path.open('rb') as stream:
        payload = stream.read(limit + 1)
    if len(payload) > limit:
        raise ValueError('diagnostic input exceeds bounded size: ' + str(path))
    return payload.decode('utf-8', errors='strict')


def _command(argv: list[str], *, pass_fds: tuple[int, ...] = ()) -> dict[str, object]:
    try:
        result = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, timeout=15, check=False, pass_fds=pass_fds,
                                env={'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'LC_ALL': 'C'})
        limit = 4 * 1024 * 1024
        return {'argv': argv, 'rc': result.returncode,
                'stdout': result.stdout[:limit].decode('utf-8', errors='replace'),
                'stderr': result.stderr[:limit].decode('utf-8', errors='replace'),
                'truncated': len(result.stdout) > limit or len(result.stderr) > limit}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {'argv': argv, 'rc': None, 'error': type(exc).__name__ + ': ' + str(exc)}


def _metadata(metadata: os.stat_result) -> dict[str, int]:
    return {'device': metadata.st_dev, 'inode': metadata.st_ino, 'size': metadata.st_size,
            'mtime_ns': metadata.st_mtime_ns, 'ctime_ns': metadata.st_ctime_ns}


def _view(unit: str, *, symbols: bool) -> dict[str, object]:
    unit_command = _command(['/usr/bin/systemctl', 'show', unit, '--no-pager',
                             '--property=' + ','.join(_PROPERTIES)])
    if unit_command.get('rc') != 0 or unit_command.get('truncated'):
        raise ValueError('systemd process selection failed: ' + json.dumps(unit_command, sort_keys=True))
    selected = parse_unit(unit_command['stdout'])
    pid = int(selected['MainPID'])
    root = Path('/proc') / str(pid)
    before = parse_process_stat(_read(root / 'stat'), expected_pid=pid)
    netns = os.readlink(root / 'ns/net')
    # Follow only this kernel procfs executable handle, not a user supplied path.
    fd = os.open(root / 'exe', os.O_RDONLY | os.O_CLOEXEC)
    try:
        metadata = os.fstat(fd)
        if not stat.S_ISREG(metadata.st_mode):
            raise ValueError('service executable handle is not regular')
        digest = hashlib.sha256()
        while True:
            block = os.read(fd, 1024 * 1024)
            if not block:
                break
            digest.update(block)
        if _metadata(os.fstat(fd)) != _metadata(metadata):
            raise ValueError('service executable changed while hashing')
        implementation = {'sha256': digest.hexdigest(), **_metadata(metadata)}
        elf = ({'notes': _command(['/usr/bin/readelf', '--notes', '/proc/self/fd/' + str(fd)], pass_fds=(fd,)),
                'symbols': _command(['/usr/bin/readelf', '--symbols', '--wide', '/proc/self/fd/' + str(fd)], pass_fds=(fd,))}
               if symbols else None)
        descriptors, descriptor_errors = {}, []
        for entry in (root / 'fd').iterdir():
            if not entry.name.isdigit():
                continue
            try:
                descriptors[entry.name] = os.readlink(entry)
            except OSError as exc:
                descriptor_errors.append({'fd': entry.name, 'error': str(exc)})
        tables = {family: _read(root / 'net' / name) for family, name in (('ipv4', 'tcp'), ('ipv6', 'tcp6'))}
        rows = [row for family, raw in tables.items() for row in parse_tcp_table(raw, family=family)]
        after = parse_process_stat(_read(root / 'stat'), expected_pid=pid)
        if (before != after or netns != os.readlink(root / 'ns/net')
                or _metadata(os.stat(root / 'exe')) != _metadata(metadata)):
            raise ValueError('service process changed during diagnostic view')
        return {'boot_id': _read(Path('/proc/sys/kernel/random/boot_id')).strip(),
                'unit': selected, 'unit_raw': unit_command, 'process': before,
                'network_namespace': netns, 'executable': implementation,
                'executable_path_hint': os.readlink(root / 'exe'),
                'cgroup_raw': _read(root / 'cgroup'), 'socket_descriptors': {
                    key: value for key, value in descriptors.items() if value.startswith('socket:[')},
                'descriptor_errors': descriptor_errors,
                'tcp_tables_raw': tables, 'owned_listeners': select_owned_listeners(rows, descriptors),
                'elf_metadata': elf}
    finally:
        os.close(fd)


def capture_service_diagnostic(unit: str) -> dict[str, object]:
    """Collect two read-only views; retain failures without a qualification claim."""
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.@-]{0,127}\.service', unit):
        raise ValueError('service unit selector is invalid')
    report: dict[str, object] = {'schema_version': SCHEMA, 'unit_selector': unit,
        'host': socket.gethostname(), 'kernel': os.uname().release,
        'started_monotonic_ns': time.monotonic_ns(), 'views': [], 'errors': [],
        'verification': 'diagnostic-read-only', 'qualification': False}
    for index in range(2):
        try:
            report['views'].append(_view(unit, symbols=index == 0))
        except (OSError, ValueError) as exc:
            report['errors'].append({'view': index, 'error': type(exc).__name__ + ': ' + str(exc)})
            break
    report['assessment'] = assess_views(*(report['views'] if len(report['views']) == 2 else ({}, {})))
    report['finished_monotonic_ns'] = time.monotonic_ns()
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--unit', required=True)
    parser.add_argument('--expected-source-sha256', required=True)
    args = parser.parse_args(argv)
    source = Path(__file__)
    if not re.fullmatch('[0-9a-f]{64}', args.expected_source_sha256):
        parser.error('invalid source digest')
    if hashlib.sha256(source.read_bytes()).hexdigest() != args.expected_source_sha256:
        parser.error('source digest disagrees')
    try:
        report = capture_service_diagnostic(args.unit)
    except ValueError as exc:
        parser.error(str(exc))
    report['source_sha256'] = args.expected_source_sha256
    print(json.dumps(report, sort_keys=True, separators=(',', ':')))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
