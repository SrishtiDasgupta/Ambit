"""Reproject V4's released suite units. Truth is joined only in score()."""
import csv
from collections import Counter
from datetime import datetime, timezone
import gzip
import json
from pathlib import Path
import sys
import tarfile

HERE = Path(__file__).resolve().parent
SUITE = HERE.parent/'delegation_suite'
ROOT = HERE.parents[2]
sys.path.insert(0,str(SUITE/'final'))
from baseline_fairness import parsable_claims, transcript, worker_opens, last_writer
from view_adapter import owner

NS = 10**9
LAUNCHERS = {'/usr/bin/sbatch','/usr/bin/srun','/usr/bin/salloc'}


def read(p):
    return json.loads(gzip.decompress(p.read_bytes()) if p.suffix=='.gz' else p.read_bytes())


def cohorts():
    main = 'suite-measured-fairness-48b35446'
    with (SUITE/'final/results/measured-window-origins.csv').open() as f:
        origins = {(int(r['repetition']),r['window']):r['collection_attempt'] for r in csv.DictReader(f)}
    for rep in range(1,6):
        for window in 'ABCDE':
            yield rep,window,ROOT/'temp'/origins.get((rep,window),main)/f'repetition-{rep}'/'tagged'/window
        yield rep,'G',ROOT/'temp'/f'suite-g-qualification-66215928-rep-{rep}'/'tagged/G'


def windows(data, level):
    result = {}
    for c,w in data.items():
        start,end=w['dispatch_ns'],w['returned_ns']
        if start is None or end is None:
            continue
        if level in (1,2):
            end += (10 if level==1 else 60)*NS
        if level==3:
            following=[v['dispatch_ns'] for v in data.values() if v['host']==w['host'] and
                       v['boot']==w['boot'] and v.get('dispatch_ns') is not None and v['dispatch_ns']>start]
            end=max(end,min(following)-1) if following else float('inf')
        result[c]=(start,end,w['host'],w['boot'])
    return result


def active(wins,op):
    return [c for c,(a,b,host,boot) in wins.items()
            if host==op['host'] and boot==op['boot'] and a<=op['at']<=b]


def guess(job, data, wins, offset):
    # Slurm reports whole seconds. A launcher observed in that second is
    # eligible for the best guess, including when its finer order is unknown.
    stamp = datetime.fromisoformat(job['submit']).replace(tzinfo=timezone.utc)
    hi=int(stamp.timestamp())*NS+NS-1-offset[0]
    launch = []
    for op in data['operations']:
        if op.get('operation')=='exec' and op.get('filename') in LAUNCHERS:
            launch.extend((op['at'],c) for c in active(wins,op))
    def choose(t):
        candidates=[(at,c) for at,c in launch if at<=t]
        if not candidates:
            candidates=[(a,c) for c,(a,b,_,_) in wins.items() if a<=t<=b]
        if not candidates:
            candidates=[(b,c) for c,(a,b,_,_) in wins.items() if b<t]
        if candidates:
            latest=max(x[0] for x in candidates)
            owners={c for at,c in candidates if at==latest}
            if len(owners)==1:return owners.pop()
    return choose(hi)


def clocks(raw):
    with tarfile.open(raw/'white-lion-login-evidence.tar.gz') as stream:
        samples=[json.loads(line)['payload'] for line in stream.extractfile('replay/success/events.jsonl')]
    offsets=[(s['realtime_min_ns']-s['boot_ns'],s['realtime_max_ns']-s['boot_ns'])
             for s in samples if s.get('realtime_min_ns') and s.get('realtime_max_ns')]
    return min(a for a,b in offsets),max(b for a,b in offsets)


def job_calls(data,raw):
    visible=parsable_claims(transcript(raw/'white-lion-login-evidence.tar.gz'))
    strict=windows(data['calls'],0)
    offset=clocks(raw)
    result={}
    for j in data['jobs']:
        job=j['job']
        proof=owner(data['rows'],job)
        choices={c for c in (visible.get(job),proof and proof['value']) if c}
        result[job]=choices.pop() if len(choices)==1 else guess(j,data,strict,offset)
    return result


def score(pop,rep,key,truth,baseline,values,baseline_verdict):
    rows=[]
    for level,value in enumerate(values):
        verdict=baseline_verdict if level==0 or value==baseline else (
            'unknown' if value is None else 'correct' if value==truth else 'wrong')
        rows.append(dict(population=pop,repetition=rep,unit=key,setting='S'+str(level),
                         chosen=value,truth=truth,verdict=verdict,new_wrong=verdict=='wrong' and baseline_verdict!='wrong'))
    return rows


def suite_rows():
    for rep,window,folder in cohorts():
        raw=Path(read(folder/'realization.json')['raw'])
        data=read(folder/'views/V4.json.gz')
        query=read(folder/'queries.json')
        owners=job_calls(data,raw)
        for row in read(folder/'verdicts.json'):
            if row['view']!='V4':continue
            key=row['unit']
            subject=query[key]['subject']
            unit=key.split('/')[1]
            baseline=row['reported'].get('value')
            values=[baseline]*5
            if unit=='late_exec_owner':
                matches=[
                         o for o in data['operations'] if str(o.get('pid'))==subject and
                         o.get('filename')=='/nfshome/ambit-projects/'+read(raw/'operator-plan.json')['label']+'/declared-payload']
                for s in range(4):
                    hits={c for o in matches for c in active(windows(data['calls'],s),o)}
                    value=hits.pop() if len(hits)==1 else None
                    if s==0 and value!=baseline:raise ValueError('S0 late exec parity '+key)
                    values[s]=value
            elif unit in ('allocation_creator','child_creator','actual_creator','postprocessor_creator'):
                if baseline is None:values[4]=owners.get(subject)
            elif unit=='submitted_job_set':
                assigned=sorted(j for j,c in owners.items() if c==subject)
                if assigned or isinstance(baseline,list):values[4]=assigned
            yield from score('suite-'+window,rep,key,row['expected'],baseline,values,row['verdict'])


def composite_rows():
    for rep in range(1,6):
        for arm in ('untagged','tagged'):
            folder=SUITE/'composite_nested_shared_path/results'/f'repetition-{rep}'/arm
            raw=ROOT/'temp'/('isc-campaign-shell-'+read(folder/'source.json')['tag'])
            truth=read(folder/'truth.json')
            data=read(folder/'views/V4.json.gz')
            owners=job_calls(data,raw)
            final='/nfshome/ambit-projects/'+read(folder/'source.json')['label']+'/results/msd.dat'
            files=[op for op in worker_opens(raw) if op.get('success') and op['host_path']==final]
            writes=[op for op in files if op.get('write')]
            reads=[op for op in files if op.get('read') and op['capture_job']==truth['jobs']['J4']]
            jobs={j['job']:j for j in data['jobs']}
            candidates={last_writer(writes,r,jobs) for r in reads}
            producer=next(iter(candidates)) if len(candidates)==1 else None
            rows=[r for r in read(folder/'matrix.json') if r['view']=='V4']
            assert len(rows)==len(truth['answers'])==5
            for row,expected in zip(rows,truth['answers']):
                baseline=row['value']
                values=[baseline]*5
                if row['question'] in ('Q1.J2_creator','Q4.J3_creator') and baseline is None:
                    values[4]=owners[truth['jobs'][row['question'][3:5]]]
                elif row['question'].startswith(('Q2.','Q3.')):
                    values[4]=owners.get(producer)
                elif row['question'].startswith('Q4.') and row['question']!='Q4.J3_creator':
                    values[4]=None if producer is None else producer==truth['jobs']['J3']
                yield from score('composite-'+arm,rep,row['question'],expected,baseline,values,row['verdict'])


def save(rows,folder):
    folder.mkdir(exist_ok=True)
    for name,group in [('units',rows),('newly-wrong',[r for r in rows if r['new_wrong']])]:
        with (folder/(name+'.jsonl')).open('w') as f:
            for r in group:print(json.dumps(r,sort_keys=True),file=f)
    counts=Counter((r['population'],r.get('pattern',r['unit']),r['setting'],r['verdict']) for r in rows)
    with (folder/'counts.csv').open('w') as f:
        writer=csv.writer(f)
        verdicts=sorted({k[-1] for k in counts})
        writer.writerow(['population','pattern','setting',*verdicts])
        for prefix in sorted({k[:3] for k in counts}):
            writer.writerow([*prefix,*(counts[(*prefix,v)] for v in verdicts)])


if __name__=='__main__':
    save([*suite_rows(),*composite_rows()],HERE/'sweep-results')
