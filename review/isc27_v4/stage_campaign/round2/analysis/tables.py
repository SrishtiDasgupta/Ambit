"""Tabulate frozen reader rows without redefining answer agreement."""
import csv
from collections import Counter, defaultdict
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
VIEWS=('V1','V2','V3','V4')
ANSWERS={'resolved','declared'}
FIELDS=('raw','distinct','failed_raw','failed_distinct','unnamed_raw')
QUESTIONS=[f'Q{i}' for i in range(1,9)]

def cell(r):
    if r['label'] not in ANSWERS:
        return r['label']
    return json.dumps(r['value'],sort_keys=True,ensure_ascii=False,separators=(',',':'))

def table(path, headers, rows):
    with path.open('w',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(headers)
        writer.writerows(rows)

def classify(a,b):
    if b['label']=='not_applicable': return 'N/A'
    if a['label'] in ANSWERS:
        return b['agreement'] if b['label'] in ANSWERS else 'AMBIT only'
    return 'view only' if b['label'] in ANSWERS else 'both unknown'

for flow in ('noaa','lammps','gr4j'):
    slot=HERE.parent/f'h-v4-{flow}-02'
    source=json.loads((slot/'reader.json').read_bytes())['questions']['rows']
    units=defaultdict(dict)
    for r in source:
        key=(r['question'],tuple(r['unit']))
        assert r['view'] not in units[key]
        units[key][r['view']]=r
    coverage=[]
    categories=defaultdict(Counter)
    answers=[]
    for (q,u),rows in units.items():
        assert set(rows)==set(VIEWS)|{'AMBIT'}
        a=rows['AMBIT']
        for view in VIEWS:
            categories[q,view][classify(a,rows[view])]+=1
        for view in (*VIEWS,'AMBIT'):
            r=rows[view]
            answers.append([q,json.dumps(u),view,r['label'],json.dumps(r['value'],sort_keys=True),r['agreement'],r.get('agreement_scope','')])
        if q=='Q5':
            coverage.append([*u,*[r['value'].get(f) if r['label'] in ANSWERS and r['value'].get(f) is not None else 'unknown'
                                 for r in (a,rows['V4']) for f in FIELDS]])
    table(HERE/f'{flow}-answers.csv',['question','unit','view','label','value','agreement_to_AMBIT','agreement_scope'],answers)
    table(HERE/f'{flow}-q5.csv',['job','category',*[v+' '+f for v in ('AMBIT','V4') for f in FIELDS]],coverage)
    columns=['agree','AMBIT only','view only','conflicting','both unknown','unresolved_pair','N/A']
    lines=[f'# {flow.upper()} comparisons','','Counts are question units. Each row compares one view with AMBIT. “View only” in a V4 row means V4-only. Agreement and conflict use the frozen scorer, including its path-only comparison for Q1. They compare answers, independently of scientific correctness. Both unknown, incomparable resolved pairs and ineligible units are separate. Q8 is excluded from the frozen unit scorer. A zero-unit question has no comparison.','',
           '| Question | View | Units | '+' | '.join(columns)+' |','|---|---|---:|'+'---:|'*len(columns)]
    for q in QUESTIONS:
        for v in VIEWS:
            c=categories[q,v]
            assert set(c)<=set(columns)
            lines.append(f'| {q} | {v} | {sum(c.values())} | '+' | '.join(str(c[col]) for col in columns)+' |')
    lines+=['','## Q5 operation counts','','Cells give raw operations / distinct named keys / failed raw operations. Repeated events count in raw totals. Failures are a subset. Missing outcome or visibility gives unknown. Distinct and failed counts are scoped to one job.','',
        '| Job | Category | AMBIT | V4 |','|---|---|---:|---:|']
    for job,cat,*rest in coverage:
        lines.append(f'| {job} | {cat} | '+ ' | '.join(' / '.join(str(i) for i in rest[pos:pos+3]) for pos in (0,5))+' |')
    lines+=['',f'[Every answer by unit and view]({flow}-answers.csv) · [Q5 including failed distinct and unnamed counts]({flow}-q5.csv) · [Frozen reader evidence](../{slot.name}/reader.json)']
    (HERE/f'{flow}-tables.md').write_text('\n'.join(lines)+'\n')
