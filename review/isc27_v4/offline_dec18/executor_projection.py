"""Reproduce the natural reader's login eligibility using only login and journal records."""
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import sys
import tarfile

from sweep import ROOT,read
sys.path.insert(0,str(ROOT))
from src.ambit.isc_campaign_call_witness import witnessed_views
from src.ambit.isc_campaign_process_groups import ProcessGroups
from src.ambit.schemas.process_sensor_records import ForkEvent,ProcessLifecycleEvent,ProcessSensorHealth
from src.ambit.storage.jsonl_process_sensor_records import decode_process_sensor_stream


def login_candidates(folder, operations):
    from natural_sweep import raw_folder
    raw=raw_folder(folder)
    journal=list(map(json.loads,(raw/'operator-events.jsonl').read_bytes().splitlines()))
    header=journal[0]
    events=[e['event'] for e in journal if e['record']=='event']
    checked=journal[-1].get('complete') and journal[-1].get('controller_rc')==0 and all(
        (e['sender_pid'],e['sender_uid'])==(header['pid'],header['uid']) for e in journal if e['record']=='event')
    if not checked or [e['seq'] for e in events]!=list(range(1,len(events)+1)):
        raise ValueError('incomplete journal')
    calls=witnessed_views(events,host=header['host'],boot=header['boot'],complete=True)
    file=raw/'white-lion-login-evidence.tar.gz'
    with file.open('rb') as stream:
        provenance=read(folder/'provenance.json')
        pin=provenance['archives'][file.name] if 'archives' in provenance else provenance['capture'][file.name]['sha256']
        if hashlib.file_digest(stream,'sha256').hexdigest()!=pin:
            raise ValueError('login archive pin')
    with tarfile.open(file) as archive:
        decoded=list(decode_process_sensor_stream(archive.extractfile('replay/process/events.jsonl').read()))
    lifecycle=[r for r in decoded if isinstance(r,ProcessLifecycleEvent)]
    terminal=next(r for r in reversed(list(decoded)) if isinstance(r,ProcessSensorHealth))
    clean=terminal.status.value=='stopped' and not any(getattr(terminal,f,0) for f in
        ('ring_reservation_failures','abi_records_rejected','userspace_write_failures'))
    groups=ProcessGroups(lifecycle,clean=clean)
    births=defaultdict(list)
    for r in lifecycle:
        if isinstance(r.event,ForkEvent):births[r.event.child_pid].append(r.common.boot_ns)
    roots=defaultdict(set)
    for c,call in calls.items():
        for w in call.get('executor_windows',[]):
            matches=[at for at in births[w['pid']] if w['begin']<=at<=w['end']]
            if len(matches)==1:roots[(w['pid'],matches[0])].add(c)
    return {op['id']:set().union(*(roots[pid,born] for pid,born,_ in groups.ancestry(op['pid'],op['at'])))
            for op in operations}
