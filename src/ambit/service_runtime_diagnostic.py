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

SCHEMA = 'ambit.service-runtime-diagnostic/v0.2'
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


def parse_executable_maps(raw: str) -> list[dict[str, object]]:
    """Retain file-backed executable mappings; paths are hints, not identities."""
    rows = []
    for line in raw.splitlines():
        match = re.fullmatch(r'([0-9a-f]+)-([0-9a-f]+) ([rwxps-]{4}) ([0-9a-f]+) '
                             r'([0-9a-f]+):([0-9a-f]+) ([0-9]+)(?:\s+(.*))?', line)
        if match is None or int(match[1], 16) >= int(match[2], 16):
            raise ValueError('service executable mapping is invalid')
        if 'x' not in match[3] or int(match[7]) == 0:
            continue
        path = match[8] or ''
        rows.append({'start': match[1], 'end': match[2], 'file_offset': int(match[4], 16),
                     'device_major': int(match[5], 16), 'device_minor': int(match[6], 16),
                     'inode': int(match[7]), 'path_hint': path, 'deleted': path.endswith(' (deleted)')})
    if not rows or len(rows) > 128:
        raise ValueError('service executable mapping inventory is empty or too large')
    return rows


def select_defined_symbols(raw: str, names: list[str]) -> list[dict[str, str]]:
    """Separate definitions from imports; values are ELF values, not probe offsets."""
    rows = []
    for line in raw.splitlines():
        fields = line.split()
        if (len(fields) < 8 or not fields[0].endswith(':') or fields[3] != 'FUNC'
                or fields[6] in ('UND', 'ABS', 'COM') or fields[7].split('@')[0] not in names):
            continue
        if not re.fullmatch('[0-9a-fA-F]+', fields[1]):
            raise ValueError('service ELF symbol value is invalid')
        rows.append({'symbol': fields[7], 'value_hex': fields[1], 'size': fields[2],
                     'binding': fields[4], 'section': fields[6]})
    return rows


def summarize_symbols(objects: list[dict], errors: list[dict], names: list[str]) -> dict[str, object]:
    """Expose missing/ambiguous definitions without selecting an attachment ABI."""
    definitions = {name: [] for name in names}
    complete = bool(objects) and not errors
    for item in objects:
        elf = item['elf']
        complete = complete and all(elf[key].get('rc') == 0 and not elf[key].get('truncated')
                                    for key in ('notes', 'sections', 'symbols'))
        for definition in elf['symbols'].get('selected_definitions', []):
            name = definition['symbol'].split('@')[0]
            if name in definitions:
                entry = {'object_sha256': item['sha256'], **definition}
                if entry not in definitions[name]:
                    definitions[name].append(entry)
    return {'metadata_complete': bool(complete), 'definitions': definitions,
            'missing_definitions': [name for name in names if not definitions[name]],
            'ambiguous_definitions': [name for name in names if len(definitions[name]) > 1],
            'attachment_abi_established': False}


def assess_views(before: dict[str, object], after: dict[str, object]) -> dict[str, object]:
    """No snapshot, even consistent, may authenticate historical RPCs."""
    keys = ('boot_id', 'unit', 'process', 'network_namespace', 'executable', 'owned_listeners')
    changed = [key for key in keys if key not in before or key not in after or before[key] != after[key]]
    if before.get('descriptor_errors') or after.get('descriptor_errors'):
        changed.append('descriptor-inventory-incomplete')
    if before.get('executable_mappings') != after.get('executable_mappings'):
        changed.append('executable-mappings')
    if before.get('mapped_object_errors') or after.get('mapped_object_errors'):
        changed.append('mapped-object-inventory-incomplete')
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


def _mapped_objects(root: Path, mappings: list[dict[str, object]], names: list[str]) -> tuple[list[dict], list[dict]]:
    objects, errors, seen = [], [], set()
    for mapping in mappings:
        key = (mapping['device_major'], mapping['device_minor'], mapping['inode'])
        if key in seen:
            continue
        seen.add(key)
        fd = -1
        try:
            # Kernel mapping handle is preferred. The fallback is admitted only
            # after matching the mapping's device/inode, never by pathname alone.
            try:
                fd = os.open(root / 'map_files' / (mapping['start'] + '-' + mapping['end']), os.O_RDONLY)
                opened_via = 'kernel-map-files'
            except OSError:
                if mapping['deleted'] or not mapping['path_hint'].startswith('/') or '..' in Path(mapping['path_hint']).parts:
                    raise ValueError('mapped object cannot be opened through its retained identity')
                fd = os.open(root / 'root' / mapping['path_hint'].lstrip('/'), os.O_RDONLY)
                opened_via = 'process-root-with-device-inode-check'
            metadata = os.fstat(fd)
            if (not stat.S_ISREG(metadata.st_mode)
                    or (os.major(metadata.st_dev), os.minor(metadata.st_dev), metadata.st_ino) != key):
                raise ValueError('mapped object device/inode disagrees')
            digest = hashlib.sha256()
            while True:
                block = os.read(fd, 1024 * 1024)
                if not block:
                    break
                digest.update(block)
            executable = '/proc/self/fd/' + str(fd)
            elf = {name: _command(['/usr/bin/readelf', *args, executable], pass_fds=(fd,))
                   for name, args in (('notes', ['--notes']), ('sections', ['--sections', '--wide']),
                                      ('symbols', ['--symbols', '--wide']))}
            symbol_result = elf['symbols']
            selected = (select_defined_symbols(symbol_result['stdout'], names)
                        if symbol_result.get('rc') == 0 and not symbol_result.get('truncated') else [])
            # Preserve symbol-command provenance without unbounded full symbol inventories.
            if 'stdout' in symbol_result:
                payload = symbol_result.pop('stdout')
                symbol_result['stdout_sha256'] = hashlib.sha256(payload.encode()).hexdigest()
                symbol_result['stdout_size_bytes'] = len(payload.encode())
                symbol_result['selected_definitions'] = selected
            if _metadata(os.fstat(fd)) != _metadata(metadata):
                raise ValueError('mapped object changed during inspection')
            objects.append({'mapping': mapping, 'opened_via': opened_via, 'sha256': digest.hexdigest(),
                            'metadata': _metadata(metadata), 'elf': elf})
        except (OSError, ValueError) as exc:
            errors.append({'mapping': mapping, 'error': type(exc).__name__ + ': ' + str(exc)})
        finally:
            if fd >= 0:
                os.close(fd)
    return objects, errors


def _view(unit: str, *, symbols: bool, requested_symbols: list[str]) -> dict[str, object]:
    unit_command = _command(['/usr/bin/systemctl', 'show', unit, '--no-pager',
                             '--property=' + ','.join(_PROPERTIES)])
    if unit_command.get('rc') != 0 or unit_command.get('truncated'):
        raise ValueError('systemd process selection failed: ' + json.dumps(unit_command, sort_keys=True))
    selected = parse_unit(unit_command['stdout'])
    pid = int(selected['MainPID'])
    root = Path('/proc') / str(pid)
    before = parse_process_stat(_read(root / 'stat'), expected_pid=pid)
    netns = os.readlink(root / 'ns/net')
    mappings = parse_executable_maps(_read(root / 'maps')) if requested_symbols else []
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
        objects, object_errors = _mapped_objects(root, mappings, requested_symbols) if symbols and requested_symbols else ([], [])
        if requested_symbols and mappings != parse_executable_maps(_read(root / 'maps')):
            object_errors.append({'error': 'executable mappings changed during view'})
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
                'executable_mappings': mappings, 'mapped_objects': objects, 'mapped_object_errors': object_errors,
                'tcp_tables_raw': tables, 'owned_listeners': select_owned_listeners(rows, descriptors),
                'elf_metadata': elf}
    finally:
        os.close(fd)


def capture_service_diagnostic(unit: str, *, requested_symbols: list[str] | None = None) -> dict[str, object]:
    """Collect two read-only views; retain failures without a qualification claim."""
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.@-]{0,127}\.service', unit):
        raise ValueError('service unit selector is invalid')
    requested_symbols = [] if requested_symbols is None else requested_symbols
    if (not isinstance(requested_symbols, list) or len(requested_symbols) > 32
            or any(not isinstance(name, str) or not re.fullmatch('[A-Za-z_][A-Za-z0-9_]{0,127}', name) for name in requested_symbols)
            or len(set(requested_symbols)) != len(requested_symbols)):
        raise ValueError('service requested symbols are invalid')
    report: dict[str, object] = {'schema_version': SCHEMA, 'unit_selector': unit,
        'host': socket.gethostname(), 'kernel': os.uname().release,
        'started_monotonic_ns': time.monotonic_ns(), 'views': [], 'errors': [],
        'requested_symbols': requested_symbols,
        'verification': 'diagnostic-read-only', 'qualification': False}
    for index in range(2):
        try:
            report['views'].append(_view(unit, symbols=index == 0, requested_symbols=requested_symbols))
        except (OSError, ValueError) as exc:
            report['errors'].append({'view': index, 'error': type(exc).__name__ + ': ' + str(exc)})
            break
    report['assessment'] = assess_views(*(report['views'] if len(report['views']) == 2 else ({}, {})))
    first = report['views'][0] if report['views'] else {}
    report['symbol_inventory'] = summarize_symbols(first.get('mapped_objects', []),
        first.get('mapped_object_errors', []) + report['errors'], requested_symbols)
    report['finished_monotonic_ns'] = time.monotonic_ns()
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--unit', required=True)
    parser.add_argument('--expected-source-sha256', required=True)
    parser.add_argument('--symbols-json', default='[]')
    args = parser.parse_args(argv)
    source = Path(__file__)
    if not re.fullmatch('[0-9a-f]{64}', args.expected_source_sha256):
        parser.error('invalid source digest')
    if hashlib.sha256(source.read_bytes()).hexdigest() != args.expected_source_sha256:
        parser.error('source digest disagrees')
    try:
        report = capture_service_diagnostic(args.unit, requested_symbols=json.loads(args.symbols_json))
    except ValueError as exc:
        parser.error(str(exc))
    report['source_sha256'] = args.expected_source_sha256
    print(json.dumps(report, sort_keys=True, separators=(',', ':')))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
