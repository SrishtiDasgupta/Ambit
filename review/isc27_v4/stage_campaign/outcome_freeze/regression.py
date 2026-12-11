"""Rescore historical projections against their independent frozen truths."""
import csv
from collections import Counter
import gzip
import json
from pathlib import Path
import sys
import tempfile

root=Path(__file__).resolve().parent
campaign=root.parent
sys.path.insert(0,str(campaign/'scorer_v5_review'))
import review_io
import scenarios
import s3c
from src.ambit.isc_campaign_v4_analysis import VIEWS, score

refs=json.loads(gzip.decompress((campaign/'scorer_v3/scenarios-rescore.json.gz').read_bytes()))['rows']
cases=scenarios.read(scenarios.F2/'runs.json')['rows']
assert len(refs)==len(cases)==25
counts=Counter()
report={}
with tempfile.TemporaryDirectory() as output:
    review_io.OUT=Path(output)
    for case,ref in zip(cases,refs,strict=True):
        with tempfile.TemporaryDirectory() as tmp:
            run=scenarios.replay(case,Path(tmp))
        assert run['case']==ref['case']
        predictions={(p['question'],json.dumps(p['unit']),p['view']):p for p in run['projection']}
        units=[]
        for unit in ref['units']:
            views={}
            for view in VIEWS:
                p=predictions[unit['question'],json.dumps(unit['unit']),view]
                views[view]=dict(label=p['label'],value=p['value'],evidence=[{'case':run['case']}])
            units.append(dict(unit,views=views))
        totals=Counter(r['outcome'] for r in score(units)['rows'] if r['view']=='AMBIT')
        counts.update(totals)
        report[run['case']]=dict(totals)
    with (s3c.VALIDATION/'host_time_population.psv').open() as stream:
        population=list(csv.DictReader(stream,delimiter='|'))
    with Path('temp/f21-validation/accounting.psv').open() as stream:
        accounts={r['JobIDRaw']:r for r in csv.DictReader(stream,delimiter='|')}
    continuations={}
    for slot in s3c.SLOTS:
        with tempfile.TemporaryDirectory() as tmp:
            run=s3c.replay(slot,Path(tmp),accounts,population)
        row,=[r for r in run['rows'] if r['view']=='AMBIT' and r['question']=='Q3']
        continuations[slot]=dict(child=run['child'],label=row['label'],outcome=row['outcome'])
print(json.dumps(dict(main={key:counts[key] for key in ('correct','wrong','unknown')},scenarios=report,s3c=continuations),indent=2))
assert counts=={'correct':130,'unknown':30}
assert len(continuations)==10 and all(r['outcome']=='unknown' for r in continuations.values())
