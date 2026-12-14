"""Publish measured route predictions, component verdicts and every Q3 call."""
from collections import Counter
import csv
import gzip
import json
from pathlib import Path
import sys

def load(p): return json.loads(p.read_bytes())
def rows(p):
    with gzip.open(p) as f:return list(map(json.loads,f))
def write(path,header,rows):
    with path.open('w',newline='') as f:
        writer=csv.writer(f,lineterminator='\n');writer.writerow(header);writer.writerows(rows)

def tables(folder):
    counts=Counter()
    calls=[]; routes=[]; lineage=[]
    for trial in sorted((folder/'results').glob('*/summary.json')):
        p=trial.parent
        data=load(p/'metrics.json')
        for view,item in sorted(data['views'].items()):
            for r in item['routes']:
                routes.append([p.name,view,item['job_count'],r['route'],','.join(r['jobs']),r['verdict'],json.dumps(r['components'])])
            for artifact,records in item.get('declared_artifacts',{}).items():
                for r in records:lineage.append([p.name,view,artifact,json.dumps(r['producer']),json.dumps(r['consumer']),r.get('write'),r.get('read'),r.get('producer_job_witness'),r.get('consumer_job_witness')])
        for r in rows(p/'review-components.jsonl.gz'):
            if r['question']=='Q3' and r['component'].startswith('membership of submitted job ') and r['expected'] is True:
                counts[p.name,r['view'],'submitting call of each submitted job',r['outcome']]+=1
            if r['component'] in ('failed step states and exits','login executions','submitted job set'):
                counts[p.name,r['view'],r['component'],r['outcome']]+=1
        for r in rows(p/'independent-checks.jsonl.gz'):
            if r['question']=='Q5':counts[p.name,r['view'],'Q5 operation answer',r['adjudication']]+=1
            if r['question']=='Q3':
                value=r.get('value') or {}
                calls.append([p.name,r['view'],r['unit'][0],r['label'],json.dumps(value.get('submissions')),r['adjudication']])
    write(folder/'route-verdicts.csv',['trial','view','reported_job_count','route','jobs_or_steps','owner_verdict','components'],routes)
    write(folder/'declared-lineage.csv',['trial','view','artifact','producer_job_call','consumer_job_call','write_record','read_record','producer_job_verdict','consumer_job_verdict'],lineage)
    write(folder/'q3-sets.csv',['trial','view','call','frozen_label','submitted_jobs_with_state','adjudication'],calls)
    write(folder/'component-counts.csv',['trial','view','component','verdict','units'],[list(k)+[v] for k,v in sorted(counts.items())])

if __name__=='__main__':tables(Path(sys.argv[1]))
