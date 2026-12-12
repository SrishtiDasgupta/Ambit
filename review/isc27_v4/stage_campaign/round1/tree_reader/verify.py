"""Cross-check per-event witnesses against the recount, original bindings and frozen fixtures."""
import gzip
import json
from pathlib import Path
from collections import Counter
import hashlib
import tarfile

root=Path(__file__).resolve().parent
repo=root.parents[4]
def load(path):
    return json.loads(path.read_bytes())
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
summary=load(root/'summary.json')
checks={}
for slot,report in summary.items():
    data=json.loads(gzip.decompress((root/(slot+'.json.gz')).read_bytes()))
    packet=load(root.parent/'storage'/slot/'packet.json')
    assert set(report['jobs']) == set(packet['jobs_submitted'])
    totals=Counter()
    for event in data['tree_operations']:
        job=event['attributed_job']
        assert job in report['jobs'] and event['tree']['evidence']
        assert event['call']==report['jobs'][job]['submission_call']['call']
        totals[job,event['operation']]+=1
    assert totals==Counter({(r['job'],r['kind']):r['count'] for r in data['operations'] if r['placed']})
    for job, result in report['jobs'].items():
        raw=sum(r['value']['raw'] for r in result['views']['AMBIT']['Q5'].values() if r['label']=='resolved')
        assert raw==sum(n for (j,kind),n in totals.items() if j==job and kind not in ('exec','fork','exit'))
        assert result['views']['AMBIT']['Q7']['failed steps']['value']==(
            [{'exit_code':'16:0','state':'FAILED','step':'0'},{'exit_code':'16:0','state':'FAILED','step':'batch'}]
            if job=='16764' else [])
    checks[slot]=dict(science=packet['task_success'],placed_worker_records=len(data['tree_operations']),
                      scored_view_rows=len(data['questions']['rows']),sha256=digest(root/(slot+'.json.gz')))
assert load(root/'historical-regression.json')==load(root.parent/'lammps_review/q1/regression.json')
assert all(r['owner']==r['parent_owner'] and r['owner'] and not r['gaps'] for r in load(root/'qualification.json'))
sources=['isc_campaign_public_inputs','isc_campaign_public_operations','isc_campaign_v4_normalize','isc_campaign_v4_analysis','isc_campaign_worker_tree']
with tarfile.open(repo/'temp/round1-tree-analysis.tar.gz') as tar:
    pins={}
    for name in sources:
        rel='src/ambit/'+name+'.py'
        sha=digest(repo/rel)
        assert hashlib.sha256(tar.extractfile(rel).read()).hexdigest()==sha
        pins[rel]=sha
print(json.dumps(dict(trials=checks,reader_sources=pins),indent=2))
