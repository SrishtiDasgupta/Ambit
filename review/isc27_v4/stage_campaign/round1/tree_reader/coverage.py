"""Write the Round 1 Q5 count table, keeping missing visibility distinct from zero."""
from collections import Counter
import csv
import json
from pathlib import Path

here=Path(__file__).resolve().parent
summary=json.loads((here/'summary.json').read_bytes())
jobs={j:d for trial in summary.values() for j,d in trial['jobs'].items()}
fields=('raw','distinct','failed_raw','failed_distinct','unnamed_raw')
with (here/'coverage.csv').open('w',newline='') as f:
    writer=csv.writer(f)
    writer.writerow(['job','view','category','label',*fields])
    for job,record in sorted(jobs.items()):
        for view,item in sorted(record['views'].items()):
            for cat,row in sorted(item['Q5'].items()):
                values=row['value'] or {}
                writer.writerow([job,view,cat,row['label'],*[values.get(k) for k in fields]])

totals={}
for job,record in sorted(jobs.items()):
    for view in ('AMBIT','V2','V4'):
        measured=[r['value'] for r in record['views'][view]['Q5'].values() if r['label']=='resolved']
        totals.setdefault(job,{})[view]={k:sum(r[k] for r in measured if r[k] is not None)
                                        if any(r[k] is not None for r in measured) else None for k in fields}
(here/'coverage-totals.json').write_text(json.dumps(totals,indent=2)+'\n')

# Every count in the table has its per-view eligibility and evidence in the slot export.
with (here/'coverage.md').open('w') as stream:
    def line(s=''):
        stream.write(s+'\n')
    line('# Round 1 job-tree Q5 recount')
    line()
    line('Raw counts retain repeated events. A distinct named key is the operation, target, transport/port where applicable, and outcome in one job. Records without a usable target are included only in raw counts. The failed column cuts across the resource categories.')
    line()
    line('| Job | Category | AMBIT raw | AMBIT distinct | AMBIT failed raw | V2 raw | V4 raw |')
    line('|---|---|---:|---:|---:|---:|---:|')
    for job,record in sorted(jobs.items()):
        for cat,r in sorted(record['views']['AMBIT']['Q5'].items()):
            a=r['value']
            if a is None:
                continue
            def raw(view):
                answer=record['views'][view]['Q5'][cat]
                return answer['value']['raw'] if answer['label']=='resolved' else 'unknown'
            line(f"| {job} | {cat} | {a['raw']:,} | {a['distinct']:,} | {a['failed_raw']:,} | {raw('V2')} | {raw('V4')} |")
    line()
    line('V1 and V3 have no worker operation-count source. V2 and V4 supply the application-open projection. Their failed-operation counts remain unknown. GR4J has no V2/V4 application-open witness under this projection. An empty category with a supported channel describes zero observations in the eligible stream. It does not bound all operations performed.')
    line()
    line('[Per-view raw, distinct, failed and unnamed counts](coverage.csv) · [Per-job totals](coverage-totals.json)')
