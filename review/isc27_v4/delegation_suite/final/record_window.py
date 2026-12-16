"""Seal sources from independent scripted actors into root custody without reading any AMBIT exports."""
from pathlib import Path
import hashlib
import json
import os
import stat
import sys
from ledger import Ledger

def actor_bytes(path: Path, limit: int) -> bytes:
    """Take the body and its digest from the same bounded read."""
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, 'rb', buffering=0) as source:
        metadata = os.fstat(fd)
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_size > limit:
            raise ValueError(f'invalid actor file: {path.name}')
        body = source.read(limit + 1)
        if len(body) != metadata.st_size:
            raise ValueError(f'actor file changed: {path.name}')
        return body


def main(private,work):
    if os.getuid()!=0 or private.stat().st_uid!=0 or private.stat().st_mode & 0o077:
        raise PermissionError('operator custody required')
    plan=json.loads((private/'suite-plan.json').read_text())
    if work.name!=plan['label']:raise ValueError('window mismatch')
    calls=set(plan['calls'].values())
    seen=set()
    with Ledger(private/'suite-ledger.jsonl') as ledger:
        for line in actor_bytes(work/'script-actor.jsonl', 8 * 1024 * 1024).splitlines():
            r=json.loads(line)
            if r['kind'] not in ('script-dispatch','script-return') or r['call'] not in calls or (r['call'],r['kind']) in seen:
                raise ValueError('unexpected scripted caller acknowledgement')
            seen.add((r['call'],r['kind']))
            ledger.append(r['kind'],r['call'],r)
        if seen!={(c,k) for c in calls for k in ('script-dispatch','script-return')}:
            raise ValueError('missing scripted caller acknowledgement')
        for f in sorted(work.iterdir()):
            if f.suffix not in ('.ack','.id') and f.name not in ('grant','late-ack','pending.err','overlap-child','parent-start.json','peer-start.json','child-submitted.json','peer-finished.json'):
                continue
            body = actor_bytes(f, 1048576)
            ledger.append('actor',f.name,dict(body=body.decode(),sha256=hashlib.sha256(body).hexdigest()))
        if plan['label'].endswith('-e'):
            ledger.append('operator-process','foreign',json.loads((private/'foreign.ack').read_text()))
        win=json.loads((private/'accounting/window.json').read_bytes())
        for job in win['jobs']:
            ledger.append('scheduler',job['job'],job)
            ledger.append('scheduler',job['job']+'.steps',dict(rows=(private/'accounting'/(job['job']+'.steps')).read_text().splitlines()))
    path=private/'suite-ledger.jsonl'
    print(hashlib.sha256(path.read_bytes()).hexdigest())

if __name__=='__main__':main(Path(sys.argv[1]),Path(sys.argv[2]))
