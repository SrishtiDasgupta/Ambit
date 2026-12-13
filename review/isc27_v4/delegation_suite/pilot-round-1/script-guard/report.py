"""Generate per-view whole and component tables from three sealed-trial replays."""
import base64
import csv
import gzip
import json
import sys
from collections import Counter
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0,str(here.parents[4]))
sys.path.insert(0,str(here.parents[1]))
from adjudicate import compare
from component_report import component_rows, corroborated_owners
from src.ambit.isc_campaign_public_operations import _step_report

whole, components = Counter(), Counter()
summary = {}
def answers(path):
    return [json.loads(line) for line in gzip.open(path)]

for trial in sorted((here.parent/'resumed').glob('h-v4-*-51')):
    data = json.loads(gzip.decompress(base64.b64decode((Path(sys.argv[1])/f'guard-{trial.name}.b64').read_bytes())))
    before = answers(trial/'answers.jsonl.gz')
    def key(r):
        return r['question'],tuple(r['unit']),r['view']
    original = {key(r):r for r in before}
    assert set(original)=={key(r) for r in data['rows']} and len(original)==len(data['rows'])
    ledger = compare(data['rows'])
    expected = answers(trial/'independent-checks.jsonl.gz')
    assert len(ledger)==len(expected)
    jobs = {j['job'] for j in json.loads((trial/'window.json').read_bytes())['jobs']}
    source = json.loads((here.parent/'review/ownership-source.json').read_bytes()) if 'lammps' in trial.name else {}
    steps = {}
    for job in jobs:
        path = trial/'scheduler'/f'{job}.psv'
        step = _step_report(job,path.read_text(),f'scheduler/{job}.psv')
        if step is not None:
            steps[job] = step['value']
    fields = list(component_rows(ledger,jobs,corroborated_owners(ledger,source),steps))
    changes = [r for r in ledger if original[key(r)]['value'] != r['value'] or original[key(r)]['label'] != r['label']]
    summary[trial.name] = dict(changed_answers=[dict(unit=r['unit'],view=r['view'],question=r['question'],before=original[key(r)]['value'],after=r['value']) for r in changes],rows=len(ledger), changed_view_answers=sum(
        any(original[key(r)].get(k)!=r.get(k) for k in ('label','value','outcome')) for r in data['rows']),
        changed_whole_verdicts=sum({key(r):r['adjudication'] for r in expected}[key(r)]!=r['adjudication'] for r in ledger),
        owners=data['owners'],accounting=data['accounting'],source_failures=data['source_failures'],
        never_allocated_guard=[r for r in data['bindings'] if r['job']=='16914'])
    for population, rs in [('before',expected),('after',ledger)]:
        whole.update((population,trial.name,r['view'],r['question'],r['adjudication']) for r in rs)
    for population, rs in [('before',answers(trial/'review-components.jsonl.gz')),('after',fields)]:
        components.update((population,trial.name,r['view'],r['question'],r['component'],r['outcome']) for r in rs)
for name,counter,extra in [('whole',whole,[]),('component',components,['component'])]:
    with (here/(name+'-counts.csv')).open('w',newline='') as stream:
        writer=csv.writer(stream,lineterminator='\n')
        writer.writerow(['replay','trial','view','question',*extra,'verdict','units'])
        for k,n in sorted(counter.items()):
            writer.writerow([*k,n])
(here/'results.json').write_text(json.dumps(summary,indent=2,sort_keys=True)+'\n')
