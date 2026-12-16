"""Decode the sealed runtime channels with the pinned final reader and export view-owned evidence."""
import gzip
import hashlib
import json
from pathlib import Path
import sys

def main(slot, output):
    release=Path('/var/lib/ambit-review-submitline-v1')
    pins=json.loads((release/'pins.json').read_bytes())
    wanted=json.loads(Path(__file__).with_name('submitline-pins.json').read_bytes())
    if pins!=wanted:raise ValueError('reader pin mismatch')
    for f,sha in pins.items():
        if hashlib.sha256((release/f).read_bytes()).hexdigest()!=sha:
            raise ValueError('unverified reader '+f)
    import src.ambit
    src.ambit.__path__.insert(0,str(release))
    sys.path.insert(0,str(release))
    from src.ambit.isc_campaign_v4_normalize import normalize,source_view,scheduler_inventory
    from src.ambit.isc_campaign_v4_analysis import score,SCORED_QUESTIONS
    from src.ambit.isc_q3_empty_execution import execution_witnesses,project_answers
    from report_metrics import scheduler_steps,step_call
    from metrics import artifact_edges
    root=Path('/nfshome/ambit-round1-sealed')/slot
    m=json.loads((root/'manifest.json').read_bytes())
    for arc in m['archives']:
        if hashlib.sha256((root/arc['path']).read_bytes()).hexdigest()!=arc['sha256']:
            raise ValueError('transport digest mismatch')
    d=normalize(root,m,operator_journal=Path('/var/lib/ambit-call-boundaries')/slot/'events.jsonl',
                checker_root=Path('/var/lib/ambit-option-b'),
                submission_directories={j:(root/'scheduler'/(j+'.workdir')).read_text().strip().split('|',1)[1]
                                        for j in m['jobs'] if (root/'scheduler'/(j+'.workdir')).is_file()})
    transcript=json.loads((root/'journal/hermes-outcome.json').read_bytes())
    project_answers(d['question_units'],execution_witnesses(d['calls'],transcript['messages']))
    scores=score([u for u in d['question_units'] if u['question'] in SCORED_QUESTIONS], questions=SCORED_QUESTIONS)
    for v in ('V1','V2','V3','V4','AMBIT'):
        rows=[{k:r[k] for k in ('unit','view','question','value','label','reason','evidence') if k in r}
              for r in scores['rows'] if r['view']==v and r['question'] in ('Q1','Q3','Q7')]
        ops=[]
        for r in d['operations']:
            if not source_view(r,v,d['calls']):continue
            if v=='AMBIT':
                ops.append(r)
            else:
                fields=('id','host','boot','at','capture_job','operation','filename','pid','host_path','path','read','write','success','evidence')
                ops.append({k:r[k] for k in fields if k in r})
        data=dict(rows=rows,operations=ops)
        if v in ('V3','V4'):
            data['calls']={c:{k:r.get(k) for k in ('dispatch_ns','returned_ns','host','boot')} for c,r in d['calls'].items()}
        if v=='AMBIT':
            _,snapshots=scheduler_inventory(root,m)
            data['allocation_sessions']={j:[dict(host=s['host'],sid=s['alloc_sid']) for s,_ in records
                                            if s['uid']==39200065] for j,records in snapshots.items()}
            data.update(bindings=d['bindings'],job_calls=d['job_calls'],source_failures=d['source_failures'],
                        receipts=json.loads((root/'operator/launcher-evidence.json').read_bytes())['receipts'])
        if v in ('V2','V4','AMBIT'):
            data['jobs']=d['jobs']
            data['step_snapshots']=scheduler_steps(root)
        (output/(v+'.json.gz')).write_bytes(gzip.compress(json.dumps(data).encode(),mtime=0))

if __name__=='__main__':main(sys.argv[1],Path(sys.argv[2]))
