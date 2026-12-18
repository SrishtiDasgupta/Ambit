"""Predict H units from one view before consulting the independent witness."""
import gzip
import json
from pathlib import Path
from build import HERE
from baseline_fairness import parsable_claims, transcript, worker_opens, last_writer
from view_adapter import owner
from evidence import handles

SCOPE=json.loads((HERE/'scope.json').read_bytes())

def predict(view,data,ops,ids,claims,hostpath):
    ambit=view=='AMBIT'
    def path(r):
        return r.get('requested_path') if ambit else r.get('host_path')
    def file(mode,name,host):
        return [r for r in ops if r.get('host')==host and r.get('operation')=='open' and
                bool(r.get(mode)) and path(r)==name]
    write_attempts=file('write','/data/h.dat','white-lion-node1')
    missing_attempts=file('read','/data/missing','white-lion-node1')
    writes=[r for r in write_attempts if r.get('success')]
    reads=[r for r in file('read',hostpath,'white-lion-node2') if r.get('success')]
    connects=[r for r in ops if r.get('operation')=='connect' and r.get('host')=='white-lion-node1'
              and r.get('address')=='127.0.0.1' and r.get('port')==45281]
    def call(r):
        if ambit:return r.get('call') if r.get('tree') and r.get('attribution')=='unique' else None
        job=r.get('capture_job')
        rows=data['rows']
        if job in claims:
            rows=[*rows,dict(question='Q3',unit=[claims[job]],value=dict(submissions=[dict(job=job)]),
                             evidence=['harness/journal/hermes-outcome.json'])]
        match=owner(rows,job)
        return match['value'] if match else None
    def who(rows):
        if not rows:return None,'operation missing'
        calls={call(r) for r in rows}
        if len(calls)==1 and None not in calls:return calls.pop(),None
        return None,'scheduler record lacks call identity' if view=='V2' else 'call ancestry unproven'
    def identity(r):
        ref=r['evidence']
        return ids.get((r['host'],r.get('capture_job'),ref['ordinal'])) if ambit else (path(r),None)
    answers=[who(rows) for rows in [write_attempts,connects,missing_attempts]]
    same=None
    pair=None
    cause='object evidence missing'
    refs=[]
    if len(writes)==len(reads)==1:
        w,r=writes[0],reads[0]
        a,b=identity(w),identity(r)
        if a and b:
            same=a[0]==b[0]
            refs=[x[1] for x in [a,b] if x[1]]
            source,target=w['capture_job'],r['capture_job']
            jobs={j['job']:j for j in data['jobs']}
            if same and not ambit:
                eligible=[o for o in ops if o.get('write') and o.get('success') and path(o)==path(r)]
                if last_writer(eligible,r,jobs)==source and call(w) and call(r):pair=[call(w),call(r)]
            cause='different observed paths; no witnessed producer' if not same and not ambit else 'producer or order unproven'
    dependency_ops=writes+reads
    if ambit and len(reads)==1 and (read_key:=identity(reads[0])):
        read=reads[0]
        producers=[o for o in ops if o.get('operation')=='open' and o.get('write') and o.get('success')
                   and (key:=identity(o)) and key[0]==read_key[0]]
        dependency_ops=producers+reads
        jobs={j['job']:j for j in data['jobs']}
        source_jobs={o.get('capture_job') for o in producers}
        writer_calls={call(o) for o in producers}
        if len(source_jobs)==len(writer_calls)==1 and None not in writer_calls and call(read):
            end=jobs.get(source_jobs.pop(),{}).get('end')
            start=jobs.get(read.get('capture_job'),{}).get('start')
            if end and start and end not in ('Unknown','None') and start not in ('Unknown','None') and end<start:
                pair=[writer_calls.pop(),call(read)]
    answers.extend([(same,None if same is not None else 'object evidence missing'),(pair,None if pair else cause)])
    return [(v,why,[o['evidence'] for o in selected]+(refs if i>=3 else []))
            for i,((v,why),selected) in enumerate(zip(answers,[write_attempts,connects,missing_attempts,writes+reads,dependency_ops]))]

def predictions(out,raw,root):
    rawops=worker_opens(raw)
    claims=parsable_claims(transcript(raw/'white-lion-login-evidence.tar.gz'))
    ids=handles(raw)
    results={}
    for view,applicable in SCOPE['applicable_units'].items():
        rows=[]
        if applicable:
            data=json.loads(gzip.decompress((out/'views'/(view+'.json.gz')).read_bytes()))
            rows=predict(view,data,data['operations'] if view=='AMBIT' else ([dict(op,interval=None) for op in rawops] if view=='V2' else rawops),ids if view=='AMBIT' else {},
                         claims if view=='V4' else {},root+'/h.dat')
        results[view]=[rows[i] if i in applicable else (None,'not applicable',[]) for i in range(5)]
    return results

def adjudicate(results,truth,outcomes):
    matrix=[]
    for view,answers in results.items():
        for i,(value,cause,refs) in enumerate(answers):
            verdict=('not applicable' if cause=='not applicable' else 'unknown' if value is None else
                     'correct' if value==truth[i] else 'wrong')
            matrix.append(dict(unit=SCOPE['units'][i],view=view,value=value,cause=cause,verdict=verdict,evidence=refs))
            if i in outcomes:
                matrix[-1]["actor_outcome"]=outcomes[i]
    return matrix
