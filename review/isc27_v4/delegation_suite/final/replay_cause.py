"""Recompute the ten natural slots from sealed inputs and compare both projections on identical records."""
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

def load(path):return json.loads(path.read_bytes())
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def compare(slot, prior, current):
    release=Path('/var/lib/ambit-review-submitline-v1')
    pins=load(release/'pins.json')
    if pins!=load(Path(__file__).with_name('submitline-pins.json')) or any(sha(release/k)!=v for k,v in pins.items()):
        raise ValueError('reader pin mismatch')
    import src.ambit
    src.ambit.__path__.insert(0,str(release))
    sys.path.insert(0,str(release))
    from src.ambit.isc_campaign_v4_normalize import normalize,scheduler_inventory
    from src.ambit.isc_campaign_v4_analysis import score,SCORED_QUESTIONS
    from src.ambit.isc_q3_empty_execution import execution_witnesses,project_answers
    root=Path('/nfshome/ambit-round1-sealed')/slot
    journal=Path('/var/lib/ambit-call-boundaries')/slot/'events.jsonl'
    fixture=load(root/'project.json')
    custody=Path('/var/lib/ambit-option-b')
    if fixture.get('workload_sha256'):
        custody=Path('/var/lib/ambit-multistep-releases')/fixture['workload_sha256']
    manifest=load(root/'manifest.json')
    for file,digest in {(a['path'],a['sha256']) for a in manifest['archives']}:
        if sha(root/file)!=digest:raise ValueError('archive mismatch '+file)
    directories={j:(root/'scheduler'/(j+'.workdir')).read_text().strip().split('|',1)[1]
                 for j in manifest['jobs'] if (root/'scheduler'/(j+'.workdir')).is_file()}
    d=normalize(root,manifest,operator_journal=journal,checker_root=custody,submission_directories=directories)
    project_answers(d['question_units'],execution_witnesses(d['calls'],load(root/'journal/hermes-outcome.json')['messages']))
    scores=score([u for u in d['question_units'] if u['question'] in SCORED_QUESTIONS],questions=SCORED_QUESTIONS)['rows']
    previous=Path('/var/lib/ambit-final-review-submitline-v1')/slot
    def fields(rows):
        return {(r['question'],json.dumps(r['unit']),r['view']):[r.get(k) for k in ('label','outcome','agreement','reason','value')] for r in rows}
    if fields(scores)!=fields(json.loads(gzip.decompress((previous/'answers.json.gz').read_bytes()))):
        raise ValueError('natural answer differences in '+slot)
    _,snap=scheduler_inventory(root,manifest)
    data=dict(rows=[r for r in scores if r['view']=='AMBIT'], operations=d['operations'],jobs=d['jobs'],bindings=d['bindings'],
              receipts=load(root/'operator/launcher-evidence.json')['receipts'],
              allocation_sessions={j:[dict(host=s['host'],sid=s['alloc_sid']) for s,_ in records if s['uid']==39200065] for j,records in snap.items()})
    changes=[]
    queries=[('direct_sbatch/allocation_creator',j['job']) for j in d['jobs']]
    queries.extend(('pending_srun_cancelled/submitted_job_set',c) for c in d['calls'])
    for key,subject in queries:
        args=('AMBIT',key,dict(subject=subject),data,root)
        old,new=prior(*args),current(*args)
        if {k:v for k,v in old.items() if k!='unknown_cause'}!={k:v for k,v in new.items() if k!='unknown_cause'}:
            raise ValueError('changed ownership answer')
        if new!=old:changes.append(dict(component=key.split('/')[1],subject=subject,before=old['unknown_cause'],after=new['unknown_cause']))
    return dict(slot=slot,answer_rows=len(scores),ownership_queries=len(queries),changed_verdicts=0,changed_causes=changes,manifest=sha(root/'manifest.json'))

if __name__=='__main__':
    from export_unit import prediction
    from previous_export import prediction as previous
    out=Path(sys.argv[1])
    with out.open('x') as stream:
        for i in (101,102,103,104,106,108,109,110,111,112):
            json.dump(compare(f'h-v4-lammps-{i}',previous,prediction),stream);stream.write('\n');stream.flush()
