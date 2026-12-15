"""Resolve a trial from operator-owned, hash-pinned schedule bytes."""
import hashlib
import json
from pathlib import Path


def resolve(root: Path, slot: str) -> dict:
    pins=json.loads((root/'dispatch-pins.json').read_bytes())
    def load(name):
        data=(root/name).read_bytes()
        if hashlib.sha256(data).hexdigest()!=pins['files'][name]:
            raise ValueError('Frozen bytes differ: '+name)
        return json.loads(data)
    draw=load('schedule.json')
    config=load('workflow.json')
    rows=draw['slots']
    if len({r['slot'] for r in rows})!=len(rows):
        raise ValueError('Duplicate assignment')
    for index,row in enumerate(rows,1):
        if row['slot']!=slot:
            continue
        profile=config['profiles'][row['population']]
        if row['index']!=index or any(profile[k]!=row[k] for k in ('atoms','steps','deadline_minutes','job_minutes')):
            raise ValueError('Schedule disagrees with workflow')
        return dict(profile,slot=slot,index=index,workflow=config['workflow'],family=row['population'],
                    deadline_seconds=60*profile['deadline_minutes'],classification=draw['label'],
                    previous=rows[index-2]['slot'] if index>1 else config['predecessor'])
    raise ValueError('Unknown final trial: '+slot)


def authorize(root: Path, slot: str) -> dict:
    entry=resolve(root,slot)
    if entry['index']!=json.loads((root/'dispatch-pins.json').read_bytes())['authorized_index']:
        raise ValueError('Slot held for review')
    return entry
