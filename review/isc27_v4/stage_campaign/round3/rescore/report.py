"""Reconcile old/new answers and independently walk the login process-lifecycle stream."""
import base64
from collections import Counter
import csv
import gzip
import json
import re
from pathlib import Path
import tarfile

here = Path(__file__).resolve().parent
campaign = here.parents[1]
repo = here.parents[4]
def load(path):
    data = path.read_bytes()
    return json.loads(gzip.decompress(data) if path.suffix=='.gz' else data)
def votes(rows):
    return {(r['question'],tuple(r['unit']),r['view']):(r['label'],r.get('value')) for r in rows}

summary = ['| Trial | Question | Eligible units | V2 resolved before → after | V4 resolved before → after | AMBIT resolved before → after |','|---|---|---:|---:|---:|---:|']
with gzip.open(here/'changes.csv.gz','wt') as f:
    writer=csv.writer(f)
    writer.writerow(['trial','question','unit','view','old_label_and_answer','new_label_and_answer'])
    for p in sorted(here.glob('h-*.json.gz')):
        slot=p.name.split('.')[0]
        oldpath=campaign/'round1/tree_reader'/p.name if slot.endswith('01') else campaign/'round2'/slot/'reader.json'
        old=votes(load(oldpath)['questions']['rows'])
        new=votes(load(p)['questions']['rows'])
        assert old.keys()==new.keys()
        for key in old:
            if old[key]!=new[key]:
                writer.writerow([slot,*key,json.dumps(old[key],sort_keys=True),json.dumps(new[key],sort_keys=True)])
        for q in ('Q1','Q5'):
            def count(d,v):
                return sum(label in ('resolved','declared') for (quest,unit,view),(label,val) in d.items() if quest==q and view==v)
            n=sum(k[0]==q and k[2]=='AMBIT' for k in old)
            summary.append('| '+' | '.join([slot,q,str(n),*[f'{count(old,v)} → {count(new,v)}' for v in ('V2','V4','AMBIT')]])+' |')
        assert all(v!={'status':'not opened'} for _,v in new.values())

slot=campaign/'round2/h-v4-lammps-02'
packet=load(slot/'packet.json')
raw=repo/'temp'/('isc-campaign-shell-'+packet['capture_tag'])
call='chatcmpl-tool-a9c50b5a5cc75038'
binding=next(r['event'] for r in map(json.loads,(raw/'operator-events.jsonl').read_text().splitlines()) if r.get('event',{}).get('kind')=='executor' and r['event']['call']==call)
with tarfile.open(raw/'white-lion-login-evidence.tar.gz') as archive:
    ev=[r['payload'] for r in map(json.loads,archive.extractfile('replay/process/events.jsonl')) if r['record_kind']=='event']
live=set()
seq=[]
for record in sorted(ev,key=lambda r:r['common']['boot_ns']):
    c,e,k=record['common'],record['event'],record['event_kind']
    if k=='fork' and (e['parent_pid'] in live or (e['child_pid']==binding['pid'] and binding['begin']<=c['boot_ns']<=binding['boot_ns'])):
        live.add(e['child_pid'])
    elif k=='exit':
        live.discard(e['pid'])
    elif k=='exec' and e['pid'] in live:
        seq.append(dict(pid=e['pid'],sequence=c['sequence'],exe=base64.b64decode(e['filename']['data']).decode()))
(here/'poller-execs.json').write_text(json.dumps(seq,indent=2)+'\n')
rows=load(slot/'reader.json')['questions']['rows']
witness=[r['exe'] for r in seq]
pairs=votes(rows)
conflicts=[r for r in rows if r['view']=='V4' and r['agreement']=='conflicting']
assert Counter(r['question'] for r in conflicts)=={'Q3':1,'Q5':30,'Q7':1}
with (here/'original-conflicts.csv').open('w') as f:
    writer=csv.writer(f)
    writer.writerow(['question','unit','V4','AMBIT','independent witness','verdict'])
    for r in conflicts:
        q,u=r['question'],r['unit']
        a=pairs[q,tuple(u),'AMBIT'][1]
        b=r['value']
        if q=='Q3':
            src='operator executor binding; distinct process-sensor exec records in poller-execs.json'
            verdict=f'Observed executable sequence ({len(seq)}): V4 matches={b["login_execs"]==witness}, AMBIT matches={a["login_execs"]==witness}. Both report zero allocations.'
        elif q=='Q5':
            src='No independent counter for this job, category and scope in the sealed trial.'
            verdict='Exact total unadjudicated. Unknown failure count is not a measured zero.'
            if a['raw']==b['raw'] and a['distinct']==b['distinct']:
                verdict=f'Both agree on observed raw ({a["raw"]}) and distinct ({a["distinct"]}) counts. No independent observation settles the failure counts.'
            if u==['16773','other project path']:
                src+=' Terminal reply 99 (lammps-sources.json) lists later restart outputs beyond the worker stream.'
                verdict+=' Neither observed count establishes a total for the full execution.'
        else:
            logged=re.search(r'"pin.stdout": (".*")', (here/'trajectory.log').read_text())
            pin=json.loads(json.loads(logged[1]))
            assert pin['sha256']==load(slot/'fixture.json')['inputs']['trajectory.in']
            assert a['objects'][0]['object_id'][-3:]==[pin['major'],pin['minor'],pin['inode']]
            src='Stored script, fixture SHA-256 and independent node1 stat of the archived input (trajectory.log).'
            verdict='Both identify the correct path. The independent archival stat corroborates the device and inode supplied by AMBIT (0:52, 16672576). Neither view establishes a byte read.'
        writer.writerow([q,json.dumps(u),json.dumps(b,sort_keys=True),json.dumps(a,sort_keys=True),src,verdict])
(here/'results.md').write_text('\n'.join(['# Rounds 1 and 2 offline replay','',*summary,'','Each of V2 and V4 changed seven Q1 answers, 63 Q5 answers and seven downstream Q7 answers. V1, V3 and AMBIT retained all their original answer values and labels. Round 1 NOAA submitted no job. Round 1 GR4J has no observed read-open of the forcing file.', '', 'No trial produced a certified “not opened” unit. The sealed trials do not establish continuous, lossless file-open coverage from job birth on every worker.','', 'The original V2 emulator filtered for a known LAMMPS binary or recipe-wrapper argv. Direct task evidence could also qualify a Q1 open. Neither identified the batch-launched science Python interpreters. V4 inherited this filter, and the transcript alone did not witness worker file opens. The revised upper bound models every process with a witnessed job-tree path as eligible for named successful opens. V2 does not recover kernel object identities, failed opens or network events this way. An answer with raw count zero may reflect the projection. These are modeled observations. The archives contain no independent per-process Darshan log set. Non-MPI Darshan normally requires loading its runtime and enabling non-MPI instrumentation. [Darshan runtime guide](https://darshan.readthedocs.io/en/stable/darshan-runtime/doc/darshan-runtime.html)','', '[All changed answers](changes.csv.gz) · [Each original V4 conflict](original-conflicts.csv) · [Independent observed login execs](poller-execs.json)','']) )
