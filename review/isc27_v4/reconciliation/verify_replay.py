"""Verify retained replay counts and SHA-256 comparisons with the qualified package."""
from collections import Counter
import hashlib
import json
from pathlib import Path

here=Path(__file__).resolve().parent
repo=here.parents[2]
def read(path):
    return json.loads(path.read_bytes())
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

if __name__=='__main__':
    pin=read(here/'reader-package.json')['source_revision']
    scenarios=[read(f) for f in (here/'scenario-replays').glob('*.json')]
    trials=[read(f) for f in sorted((here/'qualified-replays').glob('*.json'))]
    assert len(scenarios)==35 and len(trials)==13
    for case in scenarios:
        assert case['equal'] and case['before']==case['after'] and not case['graph']['unverified']
        for name,value in case['reader'].items():
            if name.startswith('src.ambit.'):
                assert sha(repo/(name.replace('.','/')+'.py'))==value
    for trial in trials:
        assert trial['revision']==pin and trial['before']==trial['after'] and trial['equal']
        assert not trial['after']['failures'] and not trial['graph']['unverified']
        assert all(sha(repo/'src/ambit'/(name+'.py'))==value for name,value in trial['reader'].items())
    print(json.dumps(dict(reader=pin,scripted_cases=len(scenarios),scripted_rows=sum(x['rows'] for x in scenarios),
                     trial_rows=sum(x['after']['rows'] for x in trials),trial_count=len(trials),
                     scripted_job_vertices=sum(len(x['graph']['jobs']) for x in scenarios),
                     trial_job_vertices=sum(len(x['graph']['jobs']) for x in trials),
                     trial_receipts=sum((Counter(x['receipt_statuses']) for x in trials),Counter()),
                     differences=0),indent=2))
