"""Reconcile both job bindings and check outside launches across each retained capture window."""
from collections import defaultdict
import hashlib,json,tarfile
from pathlib import Path
from src.ambit.isc_campaign_shell_index import read_groups,call_view
from src.ambit.isc_campaign_v4_normalize import read_operations,link_submissions
from src.ambit.isc_scope_replay_source import read_transport
from src.ambit.isc_e1a_binding import parse_snapshot
from src.ambit.isc_e1_native import submission_witnesses
from src.ambit.storage.json_trusted_successful_exec import decode_successful_exec_with_stdout
HERE=Path(__file__).parent
rows=json.loads((HERE/'qualifications.json').read_text())['submissions']
results=[]
for row in rows:
    parent,child=row['parent'],row['children'][0]
    root=Path(row['archive']).parent
    receipt=root/'shell-receipts.json'
    groups=json.loads(receipt.read_bytes())
    calls={k:call_view(groups,v,k) for k,v in read_groups(receipt)[0].items() if v['status']!='unresolved'}
    ops=[];proofs=defaultdict(list);snaps=defaultdict(list);jobs=[];pins={}
    for path in sorted(root.glob('*-evidence.tar.gz')):
        host=path.name.split('-evidence')[0]
        sig=hashlib.sha256(path.read_bytes()).hexdigest()
        pins[path.name]=sig
        with tarfile.open(path) as t:
            for m in t:
                if m.name in [f'scheduler/{j}.json' for j in (parent,child)]:
                    job=m.name.split('/')[1].split('.')[0]
                    for line in json.load(t.extractfile(m))['stdout'].splitlines():
                        fields=line.split('|')
                        if fields[0]==job:jobs.append(dict(job=job,start=fields[-2],end=fields[-1]))
                if m.name in [f'job-{j}/scontrol.txt' for j in (parent,child)]:
                    snap=parse_snapshot(t.extractfile(m).read().decode())
                    snaps[snap['job']].append((snap,dict(file=str(path),member=m.name)))
                if not (m.name=='replay/success/events.jsonl' or m.name.endswith('/replay/success/events.jsonl')):continue
                scope=None if m.name.startswith('replay/') else m.name.split('/')[0][4:]
                if scope in (parent,None):
                    src=read_transport(path,expected_host=host,expected_job=scope,expected_transport_sha256=sig,directory='job-'+scope if scope else '')
                    obs,witnesses,_=read_operations(src,calls,root,{'files':{}})
                    ops.extend(obs)
                else:
                    records=decode_successful_exec_with_stdout(t.extractfile(m).read())
                    witnesses=submission_witnesses(records)
                    rctx=records[0]
                    for e in records:
                        name=getattr(e,'filename',b'').decode(errors='replace')
                        if name.split('/')[-1] in ('srun','salloc','sattach'):
                            ops.append(dict(operation='exec',boot=rctx.boot_id,at=e.boot_ns,filename=name,job=scope,host=host,argv=[a.decode(errors='replace') for a in e.observed_argv or ()],
                                            realtime_min_ns=e.realtime_min_ns,realtime_max_ns=e.realtime_max_ns,
                                            evidence=dict(file=str(path),member=m.name,ordinal=e.sequence)))
                for j,w in witnesses:proofs[j].append((scope,w))
    assert {j['job'] for j in jobs}=={parent,child},jobs
    links,_,bindings,_=link_submissions(jobs,snaps,proofs,ops,[])
    results.append(dict(parent=parent,child=child,links=links,jobs=jobs,bindings=bindings,pins=pins))
(HERE/'calls.json').write_text(json.dumps(results,indent=2)+'\n')
for r in results:print(r['child'],r['links'],[b.get('outside_launches') for b in r['bindings']])
