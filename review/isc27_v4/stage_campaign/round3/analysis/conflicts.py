"""Cross-check frozen inter-view conflicts against separate retained sources."""
import base64
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import tarfile

HERE=Path(__file__).resolve().parent
ROUND=HERE.parent
ROOT=next(p for p in ROUND.parents if (p/'src/ambit').is_dir())


def read(path):
    return json.loads(path.read_bytes())


def login_events(folder,packet):
    p=folder/'white-lion-login-evidence.tar.gz'
    assert hashlib.sha256(p.read_bytes()).hexdigest()==packet['archive_sha256'][p.name]
    with tarfile.open(p) as t:
        events=[r['payload'] for r in map(json.loads,t.extractfile('replay/process/events.jsonl')) if r['record_kind']=='event']
    journal=[json.loads(line) for line in (folder/'operator-events.jsonl').read_bytes().splitlines()]
    return sorted(events,key=lambda e:(e['common']['boot_ns'],e['common']['sequence'])), journal


def follow(events,journal,call):
    bindings=[r['event'] for r in journal if r.get('event',{}).get('kind')=='executor'
              and r['event']['call']==call and r['event']['role']!='session_init']
    live=set()
    found=[]
    for r in events:
        c,e,k=r['common'],r['event'],r['event_kind']
        if k=='fork':
            inherit=e['parent_pid'] in live
            live.discard(e['child_pid'])
            if inherit or any(e['child_pid']==b['pid'] and b['begin']<=c['boot_ns']<=b['boot_ns'] for b in bindings):
                live.add(e['child_pid'])
        elif k=='exit':
            live.discard(e['pid'])
        elif k=='exec' and e['pid'] in live:
            found.append([c['sequence'],e['pid'],base64.b64decode(e['filename']['data']).decode()])
    return found


def run():
    output=[]
    proofs={}
    for slot in sorted(ROUND.glob('h-v4-*-03')):
        packet=read(slot/'packet.json')
        rows=read(slot/'reader.json')['questions']['rows']
        pairs={(r['question'],tuple(r['unit'])):r for r in rows if r['view']=='AMBIT'}
        folder=ROOT/'temp'/('isc-campaign-shell-'+packet['capture_tag'])
        ev,journal=login_events(folder,packet)
        jobs={r['job']:r for r in read(slot/'window.json')['jobs']}
        fixture=read(slot/'fixture.json')
        for r in rows:
            if r['agreement']!='conflicting':
                continue
            q,u,v=r['question'],r['unit'],r['view']
            av=pairs[q,tuple(u)]['value']
            vv=r['value']
            if q=='Q3':
                call,=u
                seq=follow(ev,journal,call)
                proofs[slot.name,call]=seq
                obs=[s[-1] for s in seq]
                desc=lambda x: 'absent' if x is None else 'matches' if x==obs else 'differs'
                verdict=f'Observed {len(obs)} execs: {v} {desc(vv["login_execs"])}; AMBIT {desc(av["login_execs"])}.'
                src='operator-events.jsonl executor binding + separate login process/events.jsonl exec stream; conflicts-execs.json'
                for job in sorted({a['job'] for a in vv['allocations']+av['allocations']}):
                    verdict+=f' Slurm {job}: {jobs[job]["state"]}, nodes {jobs[job]["nodes"]}.'
                    src+='; '+slot.name+'/window.json'
                    if not av['allocations'] and vv['allocations']:
                        verdict+=' Tool return and Slurm support submission; no execution allocation or AMBIT E1 call credit.'
            elif q=='Q5':
                verdict='Raw '+('agrees' if av['raw']==vv['raw'] else 'differs')+', distinct '+('agrees' if av['distinct']==vv['distinct'] else 'differs')+'. Failure fields unavailable in the path projection. Exact full-run counts unadjudicated.'
                src='No independent per-job, per-category counter retained. Source-projection replay in tables-q5.csv.'
            elif q=='Q7' and u[1]=='input open':
                src=slot.name+'/fixture.json; '+slot.name+'/science.json'
                named=sorted({o['path'] for o in av.get('objects',[]) if o.get('path')})
                verdict='Read-open counts '+('agree' if vv.get('observed_read_openat')==av.get('observed_read_openat') else 'differ')+'. '
                verdict+=('Fixture pins content of '+', '.join(Path(p).name for p in named if Path(p).name in fixture['inputs'])+'. ' if any(Path(p).name in fixture['inputs'] for p in named) else '')
                verdict+='Independent setup and output scorer do not verify opener, open count, inode at open, or bytes consumed.'
            else:
                raise ValueError((q,u))
            output.append([slot.name,q,json.dumps(u),v,json.dumps(vv),json.dumps(av),src,verdict])
    with (HERE/'conflicts.csv').open('w') as f:
        writer=csv.writer(f);writer.writerow(['trial','question','unit','view','view_answer','AMBIT','independent_source_or_limit','adjudication']);writer.writerows(output)
    (HERE/'conflicts-execs.json').write_text(json.dumps({slot+' '+call:seq for (slot,call),seq in proofs.items()},indent=1)+'\n')

if __name__=='__main__':
    run()
