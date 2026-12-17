"""Re-score qualification and the five accepted D windows from their retained sources."""
import csv
import gzip
import hashlib
import json
from pathlib import Path
from projection import FINAL, prediction
from baseline_fairness import worker_opens
from report_block import score_window
from suite import window_scope

HERE=Path(__file__).resolve().parent
REPO=FINAL.parents[3]
TEMP=REPO/'temp'

def load(p):
    return json.loads(p.read_bytes())

def replay(label,path):
    meta=load(path/'realization.json')
    raw=Path(meta['raw'])
    project=Path('/nfshome/ambit-projects')/load(raw/'operator-plan.json')['label']
    for name,pin in meta['archive_digests'].items():
        with (raw/name).open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest()!=pin:
                raise ValueError(f'archive mismatch {raw/name}')
    worker=worker_opens(raw)
    queries=load(path/'queries.json')
    exports={}
    for view in ('V1','V2','V3','V4','AMBIT'):
        data=json.loads(gzip.decompress((path/'views'/f'{view}.json.gz').read_bytes()))
        if view in ('V2','V4') and worker:
            data['operations']=[r for r in data['operations'] if not (r.get('capture_job') and r['operation']=='open')]
            data['operations'].extend(r if view=='V4' else dict(r,interval=None) for r in worker if r['success'])
        exports[view]={k:prediction(view,k,q,data,project) for k,q in queries.items()}
    old={(r['unit'],r['view']):r for r in load(path/'verdicts.json')}
    rows=[]
    for r in score_window(window_scope('D'),load(path/'truth.json'),exports):
        prior=old.pop((r['unit'],r['view']))
        rows.append(dict(collection=label,unit=r['unit'],view=r['view'],before=prior['verdict'],after=r['verdict'],
                         before_value=prior['reported'].get('value'),after_value=r['reported'].get('value'),
                         before_cause=prior.get('unknown_cause'),after_cause=r.get('unknown_cause')))
    if old:raise ValueError('incomplete replay')
    return rows

if __name__=='__main__':
    for line in (HERE/'projection.sha256').read_text().splitlines():
        pin,name=line.split(None,1)
        if hashlib.sha256((REPO/name).read_bytes()).hexdigest()!=pin:raise ValueError(name)
    rows=[]
    for arm in ('untagged','tagged'):
        rows+=replay('qualification-'+arm,TEMP/'suite-fairness-final/qualification'/arm/'D')
    origins={int(r['repetition']):r['collection_attempt'] for r in csv.DictReader((FINAL/'results/measured-window-origins.csv').open()) if r['window']=='D'}
    for n in range(1,6):
        rows+=replay(f'repetition-{n}',TEMP/origins.get(n,'suite-measured-fairness-48b35446')/f'repetition-{n}/tagged/D')
    with (HERE/'replay.csv').open('w') as stream:
        writer=csv.DictWriter(stream,fieldnames=rows[0]);writer.writeheader();writer.writerows(rows)
    print(len(rows),'verdicts;',sum(r['before']!=r['after'] for r in rows),'changed')
