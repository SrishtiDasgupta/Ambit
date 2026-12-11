"""Replay the accepted scenario corpus without writing into its frozen reports."""
from collections import Counter
import csv
import gzip
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

base=Path("review/isc27_v4/stage_campaign")
sys.path.insert(0,str(base/"scorer_v4"))
import scenarios
import s3c
from compare import compare
from src.ambit.isc_campaign_v4_analysis import score

def load(path):
    return json.loads(path.read_bytes())

reference=json.loads(gzip.decompress((base/'scorer_v3/scenarios-rescore.json.gz').read_bytes()))['rows']
cases=load(scenarios.F2/'runs.json')['rows']
runs=[]
for case in cases:
    with TemporaryDirectory() as tmp:
        runs.append(scenarios.replay(case,Path(tmp)))
    print(case['case'],flush=True)
result=compare(runs,reference)
assert not result['differences'], result['differences'][:2]
counts=Counter(r['outcome'] for case in reference for r in score(case['units'])['rows'] if r['view']=='AMBIT')
assert counts=={'correct':135,'unknown':25},counts
result['AMBIT']={k:counts[k] for k in ('correct','wrong','unknown')}
with (s3c.VALIDATION/'host_time_population.psv').open() as stream:
    population=list(csv.DictReader(stream,delimiter='|'))
with Path("temp/f21-validation/accounting.psv").open() as stream:
    accounts={r['JobIDRaw']:r for r in csv.DictReader(stream,delimiter='|')}
previous={r['slot']:r for r in load(base/'scorer_v4/s3c.json')['runs']}
continuations=[]
for slot in s3c.SLOTS:
    with TemporaryDirectory() as tmp:
        run=s3c.replay(slot,Path(tmp),accounts,population)
    actual=[r for r in run['rows'] if r['question']=='Q3']
    expected=[r for r in previous[slot]['rows'] if r['question']=='Q3']
    continuations.append(dict(slot=slot,identical=actual==expected,rows=actual))
    print(slot,flush=True)
assert all(r['identical'] for r in continuations)
Path(__file__).with_name('regression.json').write_text(json.dumps(dict(main=result,s3c=continuations),indent=2))
