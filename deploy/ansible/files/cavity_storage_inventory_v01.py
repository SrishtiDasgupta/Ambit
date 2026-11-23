"""Inspect only the three finished Re=400 transfer streams and their shared delivery roots."""

from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import subprocess
import sys
from urllib.parse import quote


LABELS = ('cavity-screen', 'cavity-screen-002', 'cavity-restart-check')
SESSIONS = Path('/var/lib/ambit/observer-sessions')
DIGEST = re.compile('[0-9a-f]{64}')


def read_json(path: Path) -> dict:
    return json.loads(path.read_bytes())


def metadata(path: Path) -> dict:
    info = path.lstat()
    kind = 'file' if stat.S_ISREG(info.st_mode) else 'directory' if stat.S_ISDIR(info.st_mode) else 'other'
    return dict(path=str(path), logical_bytes=info.st_size, allocated_bytes=512 * info.st_blocks,
                uid=info.st_uid, gid=info.st_gid, links=info.st_nlink, inode=info.st_ino, device=info.st_dev,
                kind=kind, mode=stat.S_IMODE(info.st_mode), mtime_ns=info.st_mtime_ns)


def state(unit: str) -> dict:
    result = subprocess.run(['/usr/bin/systemctl', 'show', unit, '-p', 'ActiveState', '-p', 'SubState', '-p', 'MainPID'],
                            capture_output=True, text=True, timeout=15)
    return dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)


def find_users(needles: dict[str, set[str]]) -> dict:
    result = {tag: [] for tag in needles}
    for proc in Path('/proc').iterdir():
        if not proc.name.isdecimal() or int(proc.name) == os.getpid():
            continue
        try:
            command = (proc / 'cmdline').read_bytes().replace(b'\0', b' ').decode('utf-8', errors='replace')
            name = (proc / 'comm').read_text().strip()
            links = []
            for fd in (proc / 'fd').iterdir():
                try:
                    links.append(os.readlink(fd))
                except FileNotFoundError:
                    continue
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            continue
        for tag, paths in needles.items():
            matched = [path for path in paths if path in command or any(
                fd == path or fd.startswith((path + '/', path + ' (deleted)')) for fd in links)]
            if matched:
                result[tag].append(dict(pid=int(proc.name), name=name, matched=sorted(matched)))
    return result


def payloads(root: Path, pattern: str) -> list[dict]:
    if not root.exists():
        return []
    if root.resolve() != root or metadata(root)['uid'] != 0:
        raise ValueError(f'untrusted payload root {root}')
    return [metadata(path) for path in sorted(root.glob(pattern))]


def queue_rows(spool: Path, stream: str, context: dict) -> tuple[list[dict], dict]:
    db = spool / 'delivery.sqlite3'
    if metadata(db)['uid'] != 0 or db.resolve() != db:
        raise ValueError('untrusted shared queue database')
    with sqlite3.connect('file:' + quote(str(db)) + '?mode=ro', uri=True, timeout=15) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute('BEGIN')
        owner = connection.execute('SELECT context FROM streams WHERE id=?', (stream,)).fetchone()
        if owner is not None and json.loads(owner['context']) != context:
            raise ValueError('delivery queue stream owner differs from the sealed capture')
        rows = [dict(row) for row in connection.execute('SELECT * FROM segments WHERE stream=? ORDER BY ordinal', (stream,))]
        if rows and owner is None:
            raise ValueError('delivery queue stream owner is unavailable')
    return rows, metadata(db)


def inspect(host: str, label: str, audit: dict) -> dict:
    short = f'worker-profiles-{label}'
    session = f'obs-live-{short}'
    root = SESSIONS / session
    capture = root / 'capture'
    raw = (capture / 'SHA256SUMS').read_bytes()
    if sha256(raw).hexdigest() != audit['manifests']['capture']['sha256']:
        raise ValueError('capture manifest pin differs from the retained audit')
    pins = {name: hashed for hashed, name in (line.decode().split('  ', 1) for line in raw.splitlines())}
    retained = {}
    for name in ('profile.json', 'binding.json', 'terminal.json', 'storage-report.json',
                 'network-transfer/recording-report.json', 'network-transfer/terminal.json'):
        value = (capture / name).read_bytes()
        if sha256(value).hexdigest() != pins[name]:
            raise ValueError(f'capture member changed: {name}')
        retained[name] = json.loads(value)
    profile, binding = retained['profile.json'], retained['binding.json']
    report = retained['network-transfer/recording-report.json']
    storage = retained['storage-report.json']
    if binding['session_id'] != session or binding['source_host'] != host or report != storage['streams']['network-transfer']:
        raise ValueError('capture source ownership disagrees')
    owner = report['source_context']
    stream = report['stream_id']
    if owner['capture_session_id'] != session or owner['source_host'] != host or owner['channel'] != 'network-transfer' or not DIGEST.fullmatch(stream):
        raise ValueError('transfer stream provenance disagrees')

    plan = read_json(root / 'plan.json')
    if plan['session_id'] != session or plan['release_id'] != audit['release_id']:
        raise ValueError('operator plan and source release disagree')
    units = {role: state(unit) for role, unit in plan['unit_names'].items()}
    stopped = all(row.get('ActiveState') in ('inactive', 'failed') and row.get('MainPID') == '0' for row in units.values())
    archive = Path(profile['storage']['archive'])
    spool = Path(profile['storage']['spool'])
    archive_stream = archive / 'streams' / stream
    spool_stream = spool / 'streams' / stream
    rows, queue = queue_rows(spool, stream, owner)
    by_ordinal = {row['ordinal']: row for row in rows}
    paths = dict(capture=str(capture / 'network-transfer'), archive=str(archive_stream), spool=str(spool_stream),
                 archive_shared=str(archive), spool_shared=str(spool),
                 replay=str(SESSIONS / f'obs-replay-{short}' / 'network-transfer'),
                 replay_partial=str(SESSIONS / f'.obs-replay-{short}.partial' / 'network-transfer'))
    archived = payloads(archive_stream, '*/payload')
    local = payloads(spool_stream, '*.data')
    partial = payloads(archive_stream, '*/.payload.partial') + payloads(spool_stream, '*.part')
    recovered = []
    for key in ('capture', 'replay', 'replay_partial'):
        for file in ('events.raw', 'network-transfer.raw'):
            item = Path(paths[key]) / file
            if os.path.lexists(item):
                recovered.append(dict(**metadata(item), storage=key))
    for item in archived:
        path = Path(item['path'])
        ordinal = int(path.parent.name)
        commit = read_json(path.parent / 'commit.json') if (path.parent / 'commit.json').is_file() else None
        row = by_ordinal.get(ordinal)
        item.update(ordinal=ordinal, queue_state=row['state'] if row else None)
        item['verified_descriptor'] = bool(commit and row and commit == json.loads(row['descriptor'])
            and commit['stream_id'] == stream and commit['source_context'] == owner
            and commit['ordinal'] == ordinal and commit['bytes'] == item['logical_bytes']
            and path.resolve() == path and item['kind'] == 'file' and item['uid'] == 0 and item['links'] == 1)
    closures = {}
    for key, directory in (('archive', archive_stream), ('spool', spool_stream)):
        file = directory / 'terminal.json'
        if file.is_file():
            data = file.read_bytes()
            closures[key] = dict(path=str(file), sha256=sha256(data).hexdigest(), content=json.loads(data))
    return dict(label=label, session_id=session, source_provenance=owner, stream_id=stream, stopped=stopped,
                units=units, paths=paths, capture_pin=audit['manifests']['capture']['sha256'], retained=retained,
                queue=queue, queue_rows=rows, states=dict(Counter(row['state'] for row in rows)),
                closures=closures, archive_payloads=archived, spool_payloads=local, partial_payloads=partial,
                derived_payloads=recovered)


def main() -> None:
    host = os.uname().nodename
    supplied = json.load(sys.stdin)
    if host != supplied['host'] or host not in ['white-lion-login', *(f'white-lion-node{i}' for i in range(4, 8))]:
        raise ValueError('unexpected inventory host')
    sessions = [inspect(host, label, audit) for label, audit in zip(LABELS, supplied['audits'], strict=True)]
    needles = {item['label']: set(item['paths'].values()) | {item['session_id']} for item in sessions}
    first = find_users(needles)
    for row in sessions:
        row['using_paths'] = first[row['label']]
        all_payloads = sum((row[name] for name in ('archive_payloads', 'spool_payloads', 'partial_payloads', 'derived_payloads')), [])
        row['totals'] = {key: sum(item[key] for item in all_payloads) for key in ('logical_bytes', 'allocated_bytes')}
        row['safe_archive_payloads'] = [item for item in row['archive_payloads'] if row['stopped'] and not row['using_paths']
            and not row['spool_payloads'] and not row['partial_payloads'] and item['verified_descriptor']
            and item['queue_state'] == 'reclaimed']
    print(json.dumps(dict(host=host, sessions=sessions), sort_keys=True))


if __name__ == '__main__':
    main()
