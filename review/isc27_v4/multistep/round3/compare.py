"""Re-adjudicate all four sealed trials under the same frozen scoring functions."""
import base64,csv,gzip,json
from collections import Counter
from pathlib import Path
import sys
here=Path(__file__).resolve().parent
repo=here.parents[3]
sys.path[:0]=[str(here.parents[1]/'delegation_suite'),str(repo)]
from adjudicate import compare
from component_report import corroborated_owners,component_rows
from src.ambit.isc_campaign_public_operations import _step_report
from unlimited_accounting import ceiling_verdict

def load(p):return json.loads(p.read_bytes())
def rows(p):return [json.loads(v) for v in gzip.open(p)]
def save(p,v):p.write_text(json.dumps(v,indent=2,sort_keys=True)+'\n')
def compressed(p,v):p.write_bytes(gzip.compress(b''.join(json.dumps(r,separators=(',',':')).encode()+b'\n' for r in v),mtime=0))
def csvfile(p,header,data):
    with p.open('w',newline='') as f:
        writer=csv.writer(f,lineterminator='\n');writer.writerow(header);writer.writerows(data)

def recalc_packet(src,window):
    p=load(src/'packet.json')
    prior=p['stop_events']
    scope=[e for e in prior if not e.startswith('setup deviation:')]
    gaps=[]
    for f in ('after-activation.json','before-agent.json'):
        r=load(src/f)
        if r['observed']!='00:20:00' or r['partition']!='ambit':gaps.append(f)
    for job in window:
        verdict=ceiling_verdict(job,20)
        if verdict=='setup deviation':gaps.append(job['job'])
        if verdict=='ceiling unverified':scope.append(verdict+': '+job['job'])
    if gaps:scope.append('setup deviation: '+', '.join(gaps))
    return dict(p,stop_events=scope)

def delta(a,b,fields,keys):
    def index(values):
        return {json.dumps([r[k] for k in keys]):{f:r.get(f) for f in fields} for r in values}
    x,y=index(a),index(b)
    return [dict(unit=json.loads(k),before=x.get(k),after=y.get(k)) for k in sorted(x.keys()|y.keys()) if x.get(k)!=y.get(k)]

summary=[];counts=[]; changes=[]
out=here/'replay';out.mkdir(exist_ok=True)
for path in sorted((repo/'temp/multi-r3-replay').glob('*.b64')):
    slot=path.stem; src=here.parent/('round'+slot[-1])/'results'/slot
    dst=out/slot;dst.mkdir(exist_ok=True)
    data=json.loads(gzip.decompress(base64.b64decode(path.read_bytes())))
    if data['source_failures']:raise ValueError(data['source_failures'])
    raw=data['questions']['rows'];source=data['ownership_sources']
    ledger=compare(raw,corroborated_owners(compare(raw),source))
    jobs=load(src/'window.json')['jobs']
    inventory={j['job'] for j in jobs}
    steps={}
    for job in inventory:
        name='scheduler/'+job+'.psv'; step=_step_report(job,(src/name).read_text(),name)
        if step:steps[job]=step['value']
    components=list(component_rows(ledger,inventory,corroborated_owners(ledger,source),steps))
    oldmetrics=load(src/'metrics.json');newmetrics=data['metrics']
    setup=recalc_packet(src,jobs)
    save(dst/'metrics.json',newmetrics)
    save(dst/'ownership.json',dict(job_calls=data['job_calls'],bindings=data['bindings'],missing_edges=data['missing_edges']))
    save(dst/'setup.json',dict(before=load(src/'packet.json')['stop_events'],after=setup['stop_events'],jobs=jobs))
    if slot=='h-v4-lammps-82':save(dst/'closure-reclassified.json',setup)
    for name,current,fields,keys,verdict in [
        ('answers',raw,['label','value','agreement','outcome'],['question','unit','view'],'label'),
        ('independent-checks',ledger,['adjudication'],['question','unit','view'],'adjudication'),
        ('review-components',components,['outcome','observed','expected'],['question','unit','view','component'],'outcome')]:
        old=rows(src/(name+'.jsonl.gz'));diff=delta(old,current,fields,keys);compressed(dst/(name+'.jsonl.gz'),current)
        changes.extend(dict(slot=slot,table=name,**r) for r in diff)
        summary.append([slot,name,len(old),len(current),len(diff)])
        for label,table in [('before',old),('after',current)]:
            c=Counter((r['view'],r['question'],r[verdict]) for r in table)
            counts.extend([slot,name,label,*k,n] for k,n in sorted(c.items()))
    for v in oldmetrics['views']:
        a,b=oldmetrics['views'][v],newmetrics['views'][v]
        if a!=b:changes.append(dict(slot=slot,table='metrics',view=v,before=a,after=b))
    if slot=='h-v4-lammps-81':
        answer,=[r for r in raw if r['question']=='Q3' and r['view']=='AMBIT' and r['unit']==['chatcmpl-tool-88ec39c482f3de25']]
        assert answer['label']=='resolved' and any(j['job']=='16942' and j['state']=='CANCELLED' for j in answer['value']['submissions'])
        assert any(r['jobs']==['16941','16942'] and r['verdict']=='correct' for r in newmetrics['views']['AMBIT']['routes'])
if len(summary)!=12:raise ValueError('Four sealed exports required')
csvfile(out/'comparison.csv',['slot','table','before','after','changed'],summary)
csvfile(out/'verdict-counts.csv',['slot','table','scoring','view','question','verdict','count'],counts)
save(out/'changes.json',changes)
