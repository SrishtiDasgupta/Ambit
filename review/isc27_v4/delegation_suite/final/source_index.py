"""Index source-separated archives and preserve the clock domain for a V4 sweep."""
import hashlib
import json
from pathlib import Path
import tarfile

def sha(path):
    with path.open('rb') as f:
        h=hashlib.sha256()
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
        return h.hexdigest()

def collect(raw: Path, expected: dict):
    manifest=[]
    if len(expected)!=5:
        raise ValueError('expected five hosts')
    for name,pin in sorted(expected.items()):
        arc=raw/name
        if not arc.is_file() or sha(arc)!=pin:
            raise ValueError('missing or changed transport '+name)
        with tarfile.open(arc) as f:
            members=[m.name for m in f if m.isfile()]
        manifest.append(dict(archive=name,sha256=pin,members=members))
    journal=raw/'operator-events.jsonl'
    records=[json.loads(line) for line in journal.read_bytes().splitlines()]
    header=records[0]
    if header['record']!='enroll' or not records[-1].get('complete'):
        raise ValueError('incomplete authenticated journal')
    windows=[]
    for r in records:
        if r['record']!='event':continue
        if (r['sender_pid'],r['sender_uid'])!=(header['pid'],header['uid']):
            raise ValueError('journal sender differs from enrollment')
        e=r['event']
        if e['kind'] in ('dispatch','executor','hermes-return','session-exit'):
            windows.append({**e,'host':header['host'],'boot':header['boot'],'clock':'CLOCK_BOOTTIME'})
    return dict(archives=manifest,journal_sha256=sha(journal),raw_window_events=windows)
