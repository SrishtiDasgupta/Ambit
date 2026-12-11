"""Measure the local admission candidate separately from the checked-in release."""
import csv
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from collections import Counter

folder=Path('review/isc27_v4/stage_campaign/scorer_v5_review')
sys.path.insert(0,str(folder))
import s3c
import scenarios
import review_io

with TemporaryDirectory() as output:
    review_io.OUT=Path(output)
    with (s3c.VALIDATION/'host_time_population.psv').open() as stream:
        population=list(csv.DictReader(stream,delimiter='|'))
    with Path("temp/f21-validation/accounting.psv").open() as stream:
        accounts={r['JobIDRaw']:r for r in csv.DictReader(stream,delimiter='|')}
    results={}
    for slot in s3c.SLOTS:
        with TemporaryDirectory() as tmp:
            run=s3c.replay(slot,Path(tmp),accounts,population)
        results[slot]=[r['outcome'] for r in run['rows'] if r['question']=='Q3' and r['view']=='AMBIT']
    print(json.dumps(results))

# Reconcile the local Q3 variant with the independent frozen truths as well.
import gzip
from src.ambit.isc_campaign_v4_analysis import score
reference=json.loads(gzip.decompress((folder.parent/'scorer_v3/scenarios-rescore.json.gz').read_bytes()))['rows']
counts=Counter()
with TemporaryDirectory() as output:
    review_io.OUT=Path(output)
    cases=json.loads((scenarios.F2/'runs.json').read_bytes())['rows']
    for case,ref in zip(cases,reference,strict=True):
        with TemporaryDirectory() as tmp:
            run=scenarios.replay(case,Path(tmp))
        assert case['case']==ref['case']
        units={(u['question'],json.dumps(u['unit'])):dict(u,views={}) for u in ref['units']}
        for row in run['projection']:
            unit=units[row['question'],json.dumps(row['unit'])]
            if row['view']=='AMBIT':
                unit['views']['AMBIT']=dict(label=row['label'],value=row['value'],evidence=['campaign projection'])
        counts.update(r['outcome'] for r in score(list(units.values()))['rows'] if r['view']=='AMBIT')
print(json.dumps(dict(main={key:counts[key] for key in ('correct','wrong','unknown')})))
