"""Reconcile the enrolled control using only root-journal boundaries and closed native archives."""
import argparse
import json
from pathlib import Path
import tarfile
from collections import defaultdict

from src.ambit.isc_campaign_call_witness import witnessed_views, RUNTIME_SHA256
from src.ambit.isc_campaign_v4_normalize import read_operations, submission_owners
from src.ambit.isc_scope_replay_source import read_transport, pin
from src.ambit.isc_e1_native import binding_for
from src.ambit.isc_e1a_binding import parse_snapshot
from src.ambit.isc_launcher_binding import resolve_launchers, receipt_edge, call_for_generation

here=Path(__file__).resolve().parent
repo=next(path for path in here.parents if (path/'.git').is_dir())
work=repo/'temp/launcher-receipt-build'
parser=argparse.ArgumentParser()
parser.add_argument("tag",nargs="?",default="f23uid04")
args=parser.parse_args()
tag=args.tag
journal_tag=tag+"retry" if tag in {"f23uid05","f23uid06"} else tag
run=repo/'temp'/('isc-campaign-shell-'+tag)
rows=json.loads((work/(tag+'-generations.json')).read_bytes())
journal=[json.loads(line) for line in (here/(journal_tag+'-operator.jsonl')).read_bytes().splitlines()]
header=journal[0]
events=[r['event'] for r in journal if r.get('record')=='event']
assert header['runtime_sha256']==RUNTIME_SHA256 and journal[-1]==dict(record='closed',controller_rc=0,complete=True)
assert [e['seq'] for e in events]==list(range(1,len(events)+1)) and events[-1]['kind']=='finish'
assert all((r['sender_pid'],r['sender_uid'])==(header['pid'],header['uid']) for r in journal if r['record']=='event')
calls=witnessed_views(events,host=header['host'],boot=header['boot'],complete=True)
clients=[json.loads(l) for l in (here/(journal_tag+'-clients.jsonl')).read_bytes().splitlines()]
inventories={}
def add(catalog,source):
    key=catalog['host'],catalog['boot']
    merged=inventories.setdefault(key,dict(host=key[0],boot=key[1],objects={}))
    merged['objects'].update({source+'|'+k:v for k,v in catalog['objects'].items()})
for path in work.glob(tag+'-catalog-*.json'):
    add(json.loads(path.read_bytes()),path.name)
proofs=defaultdict(list)
session_audits={}
all_images=[]
images=[]
snapshots={}
for path in sorted(run.glob('*-evidence.tar.gz')):
    host=path.name.removesuffix('-evidence.tar.gz')
    with tarfile.open(path) as a:
        for name in a.getnames():
            if name.endswith('launcher-config.json'):
                add(json.load(a.extractfile(name)),path.name+'/'+name)
            if name.endswith('/scontrol.txt'):
                try:
                    snap=parse_snapshot(a.extractfile(name).read().decode())
                except KeyError:
                    # Interactive job snapshots can omit Command. E1 requires a batch job.
                    continue
                snapshots[snap['job']]=snap
        dirs=[n.removesuffix('replay/success/events.jsonl').rstrip('/') for n in a.getnames() if n.endswith('replay/success/events.jsonl')]
    for directory in dirs:
        scope=directory[4:] or None
        r=read_transport(path,expected_host=host,expected_job=scope,expected_transport_sha256=pin(path.read_bytes()),directory=directory)
        from src.ambit.isc_launcher_replay import session_images, session_population
        session_audits.update(session_population(r,clients))
        all_images.extend(session_images(r))
        ops,native,_=read_operations(r,calls,here,{'files':{}})
        images.extend(o for o in ops if o['operation']=='exec')
        for job,proof in native:
            proofs[job].append((scope,proof))
# A campaign session with no independent completeness proof stays unknown.
alloc,steps,decisions,guards=resolve_launchers(rows,clients,inventories,calls,session_audits,uid=39200065,all_images=all_images)
e1={}
by_job={}
for job, candidates in proofs.items():
    d=binding_for(snapshots[job],[proof for scope,proof in candidates])
    scope,(_,event,_) = candidates[0]
    matches=[r for r in rows if r['pid']==event.tgid and r['start']==event.boot_ns and r['job']==scope]
    e1[job]=dict(verdict=d['verdict'],guard=[guards[r['id']] for r in matches],scope=scope)
    if d['verdict']=='unique' and len(matches)==1 and guards[matches[0]['id']]=='pass':
        [op]=[o for o in images if (o['job'],o['pid'],o['host'],o['at'])==(scope,event.tgid,matches[0]['host'],event.boot_ns)]
        e1[job]['tree']=op['tree']
        by_job[job]=(scope,op)
# Enumerate all known out-of-allocation srun/salloc/sattach executions for each E1 parent.
# For this fixed control all direct launchers and their allocations ended before sbatch submission.
external={}
for scope,_ in by_job.values():
    if scope:
        parent=next(r for r in rows if scope in r['prints'])
        external[scope]=[r['id'] for r in rows if r['filename'].endswith(('/srun','/salloc','/sattach'))
                         and r['host']==parent['host'] and (r['stop'] is None or r['stop']>=parent['start'])]
e1_owners=submission_owners(by_job,external,strict_tree=True)
result=dict(calls={key:dict(status=c['status'],returned=c['returned_ns']) for key,c in calls.items()},
            rejected=[r for r in clients if r.get('status')=='rejected'],guards=guards,edges=decisions,
            step_calls={'.'.join(k):v for k,v in steps.items()},allocation_calls=alloc,
            possible_images=[i for i in all_images if any(i["id"] in d.get("possible",[]) for d in decisions)],
            e1=e1,e1_calls=e1_owners,control_external=external)
result["missing_step_receipts"]=[]
for path in run.glob("white-lion-node*-qualification.json"):
    for job,record in json.loads(path.read_bytes()).get("observed",{}).items():
        if job not in proofs and not any(str(claim.get("job"))==job and claim.get("kind")=="step" for claim in clients):
            result["missing_step_receipts"].append(dict(job=job,reason="no numbered step receipt",worker_status=record["status"]))
# Replay swapped job and step IDs on copies while preserving independent snapshots.
from src.ambit.isc_launcher_binding import scheduler_creator
result["swapped_ids"]=[]
for claim in clients:
    if claim.get("kind")=="step":
        for key in ("job","step"):
            swapped=dict(claim)
            swapped[key]+=1
            result["swapped_ids"].append(dict(job=claim["job"], changed=key,
                                             rejected=scheduler_creator(swapped,"step",claim["uid"]) is None))
step_claims=[r for r in clients if r.get("kind")=="step"]
for first,second in zip(step_claims,step_claims[1:]):
    swapped=dict(first,job=second["job"],step=second["step"],job_snapshot=second["job_snapshot"],
                 step_snapshot=second["step_snapshot"])
    verdict=receipt_edge([swapped],rows,guards,edge="step",uid=39200065,candidates_complete=True)
    result["swapped_ids"].append(dict(job=first["job"],changed="other live step and matching scheduler snapshots",
                                      verifier=verdict["status"],rejected=verdict["status"]!="unique"))
assert all(r["rejected"] for r in result["swapped_ids"])
print(json.dumps(result,indent=2))
