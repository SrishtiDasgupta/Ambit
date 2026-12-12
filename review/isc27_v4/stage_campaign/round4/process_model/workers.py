"""Enumerate every allocated LAMMPS job-host trace and audit post-handover records."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import tarfile

from src.ambit.isc_campaign_v4_normalize import (decode_process_sensor_stream, ProcessLifecycleEvent,
    ProcessGroups, decode_successful_exec_with_stdout, TrustedSuccessfulExecObservation, file_records)
from src.ambit.schemas.process_sensor_records import ExecEvent, ForkEvent

here = Path(__file__).resolve().parent
campaign = here.parents[1]
repo = next(p for p in here.parents if (p/'.git').is_dir())
rows = []
missed = []
archives = {}
for number in range(1,5):
    slot = f'h-v4-lammps-0{number}'
    packet_dir = campaign/f'round{number}'
    if number == 1: packet_dir /= 'storage'
    packet_dir /= slot
    packet = json.loads((packet_dir/'packet.json').read_bytes())
    raw = repo/'temp'/('isc-campaign-shell-'+packet['capture_tag'])
    window = {str(r['job']):r for r in json.loads((packet_dir/'window.json').read_bytes())['jobs']}
    placed = set()
    if number <= 3:
        frozen = json.load(gzip.open(here.parent/'reader-review/scores/65240bdb'/(slot+'.json.gz')))
        placed = {(r['host'],r['evidence']['member'],r['evidence']['ordinal']) for r in frozen['tree_operations'] if r['call'] and r['attribution']=='unique'}
    observed = set()
    archives[slot] = {}
    for node in range(1,5):
        host = f'white-lion-node{node}'
        archive = raw/(host+'-evidence.tar.gz')
        pin = hashlib.sha256(archive.read_bytes()).hexdigest()
        assert pin == packet['archive_sha256'][archive.name]
        archives[slot][host] = pin
        with tarfile.open(archive) as tar:
            for path in tar.getnames():
                if not path.endswith('/process/events.jsonl'): continue
                prefix = path.partition('/process/')[0]
                job = prefix.split('/')[0].removeprefix('job-')
                assert job in window
                observed.add((job,host))
                stream = decode_process_sensor_stream(tar.extractfile(path).read())
                process = [r for r in stream if isinstance(r,ProcessLifecycleEvent)]
                groups = ProcessGroups(process)
                transfers = [r for r in process if isinstance(r.event,ExecEvent) and r.event.old_pid!=r.event.pid]
                record = dict(round=number,job=job,host=host,handovers=[],counts={})
                rows.append(record)
                if not transfers: continue
                for r in transfers:
                    record['handovers'].append(dict(sequence=r.common.sequence,pid=r.event.pid,old_tid=r.event.old_pid,
                         image=r.event.filename.decode(),verified=r.common.sequence in groups.handovers))
                counts = Counter()
                def check(pid, at, member, ordinal, kind, name):
                    chain = groups.ancestry(pid,at)
                    if not any((leader,born)==(h.event.pid,anc[0][1]) and t>=h.common.boot_ns
                           for h in transfers if h.common.sequence in groups.handovers
                           for anc in [groups.ancestry(h.event.pid,h.common.boot_ns)] if anc
                           for leader,born,t in chain): return
                    key = (host,prefix+'/'+member,ordinal)
                    counts[kind] += 1
                    if key not in placed:
                        missed.append(dict(round=number,job=job,host=host,pid=pid,member=member,ordinal=ordinal,name=name))
                        counts['unplaced_'+kind] += 1
                for r in process:
                    if isinstance(r.event,ForkEvent):
                        check(r.event.child_pid,r.common.boot_ns,'process/events.jsonl',r.common.sequence,'fork',r.event.child_comm.decode(errors='replace'))
                sx='success/events.jsonl'
                for r in decode_successful_exec_with_stdout(tar.extractfile(prefix+'/'+sx).read()):
                    if isinstance(r,TrustedSuccessfulExecObservation):
                        check(r.tgid,r.boot_ns,sx,r.sequence,'exec',r.filename.decode())
                fs='filesystem/filesystem.raw'
                for ordinal,r in file_records({fs:tar.extractfile(prefix+'/'+fs).read()}):
                    check(r.tgid,r.entry_boot_ns,fs,ordinal,'open',(r.resolved_path or r.input_path).decode(errors='replace'))
                record['counts'] = counts
    for job,r in window.items():
        nodes=r['nodes']
        expected = ['white-lion-node1','white-lion-node2'] if nodes.endswith('[1-2]') else [nodes]
        for host in expected:
            if (job,host) not in observed:
                rows.append(dict(round=number,job=job,host=host,status='no allocation' if host=='None assigned' else 'missing archive'))
(here/'workers.json').write_text(json.dumps(dict(archive_sha256=archives,jobs=rows,unplaced=missed),indent=2)+'\n')
for r in rows:
    print(r['job'],r['host'],r.get('status',''),len(r.get('handovers',[])),r.get('counts'))
