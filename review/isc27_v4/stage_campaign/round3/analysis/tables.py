"""Generate Round 3 frozen question tables and check both Q5 projections against native sources."""
import csv
from collections import Counter, defaultdict
import json
from pathlib import Path

from q2_clock import ROUND, DIR, source
from src.ambit.isc_campaign_public_inputs import declarations
from src.ambit.isc_campaign_public_operations import public_operation_units, _category

VIEWS=('V1','V2','V3','V4','AMBIT')
QUESTIONS=[f'Q{i}' for i in range(1,9)]
LABELS=('resolved','declared','unknown','not_applicable')


def write_csv(name, fields, rows):
    with (DIR/name).open('w') as f:
        writer=csv.writer(f);writer.writerow(fields);writer.writerows(rows)


def run():
    report=['# Round 3 question tables','',
            'Cells give resolved / declared / unknown / inapplicable counts. Each unit appears once per view. A dash means no unit was emitted. NS means the frozen reader does not score Q8. No unit in these trial packets has an independent accuracy label. A resolved count measures coverage.','']
    all_rows=[]; counts=[]; resources=[]; grand=Counter()
    for slot in sorted(ROUND.glob('h-v4-*-03')):
        fixture=json.loads((slot/'fixture.json').read_bytes())
        flow=fixture['flow']
        report.extend(['## '+flow.upper(),'','| Question | Units | '+' | '.join(VIEWS)+' |',
                       '|---|---:|'+'---:|'*len(VIEWS)])
        rows=json.loads((slot/'reader.json').read_bytes())['questions']['rows']
        c=Counter((r['question'],r['view'],r['label']) for r in rows)
        grand.update(c)
        for q in QUESTIONS:
            n=sum(c[q,'AMBIT',l] for l in LABELS)
            cells=[]
            for v in VIEWS:
                vals=[c[q,v,l] for l in LABELS]
                assert sum(vals)==n
                counts.append([flow,q,v,n,*vals,'unscored' if q=='Q8' else 'scored'])
                cells.append(' / '.join(map(str,vals)) if n else 'NS' if q=='Q8' else '—')
            report.append('| '+' | '.join([q,str(n) if q!='Q8' else 'NS',*cells])+' |')
        report.extend(['',f'[Frozen answer rows](../{slot.name}/reader.json) · [Trial packet](../{slot.name}/packet.json)',''])
        for r in rows:
            all_rows.append([flow,r['question'],json.dumps(r['unit']),r['view'],r['label'],r['agreement'],
                             json.dumps(r['value'],sort_keys=True),len(r['evidence']),r['reason']])
        _,ops=source(slot)
        inputs=declarations(flow,(ROUND.parent/'option_b/projects'/flow/'README.md').read_text(),fixture['project'])
        jobs=json.loads((slot/'window.json').read_bytes())['jobs']
        for info in jobs:
            j=info['job']
            def projected(wide):
                units=public_operation_units({'job':j},ops,inputs,fixture['project'],'',None,[],None,all_processes=wide)
                return {u['unit'][1]:u for u in units if u['question']=='Q5'}
            narrow,wide=projected(False),projected(True)
            ordinary=defaultdict(list)
            routes={p:origin for alternatives in inputs.values() for p,origin in alternatives.items()}
            for op in ops:
                if op['job']!=j or op['operation']!='open' or not op['success'] or not op['path']:
                    continue
                target=op['host_path'] if op.get('host_path') in routes else op['path']
                ordinary[_category(op,target,routes,fixture['project'])].append(target)
            frozen_categories=set()
            for r in rows:
                if r['question']!='Q5' or r['view']!='V4' or r['unit'][0]!=j: continue
                cat=r['unit'][1];u=wide[cat]; frozen_categories.add(cat)
                def val(u,v):return u['views'].get(v,{}).get('value') or {}
                w=val(u,'V4'); a=val(u,'AMBIT'); b=val(narrow[cat],'V4')
                assert (w or None)==r['value'], (j,cat)
                ar=next(x for x in rows if x['question']=='Q5' and x['unit']==r['unit'] and x['view']=='AMBIT')
                assert (a or None)==ar['value'], (j,cat,a,ar['value'])
                resources.append([flow,j,cat,b.get('raw'),b.get('distinct'),w.get('raw'),w.get('distinct'),
                                  a.get('raw'),a.get('distinct'),a.get('failed_raw'),a.get('failed_distinct'),a.get('unnamed_raw'),
                                  len(ordinary[cat]) if ordinary and not cat.startswith('socket ') else None,
                                  len(set(ordinary[cat])) if ordinary and not cat.startswith('socket ') else None])
            for cat in sorted(ordinary.keys()-frozen_categories):
                resources.append([flow,j,cat,*([None]*9),len(ordinary[cat]),len(set(ordinary[cat]))])
    report.extend(['## All three scheduled trials', '', '| View | Resolved | Declared | Unknown | Inapplicable |',
                   '|---|---:|---:|---:|---:|'])
    for view in VIEWS:
        report.append('| '+' | '.join([view,*[str(sum(grand[q,view,label] for q in QUESTIONS)) for label in LABELS]])+' |')
    report.append('')
    write_csv('tables-counts.csv',['workflow','question','view','units',*LABELS,'status'],counts)
    write_csv('tables-answers.csv',['workflow','question','unit','view','label','agreement','answer','evidence_count','reader_reason'],all_rows)
    write_csv('tables-q5.csv',['workflow','job','category','application_raw','application_distinct','frozen_V4_raw',
                              'frozen_V4_distinct','AMBIT_raw','AMBIT_distinct','AMBIT_failed_raw','AMBIT_failed_distinct','AMBIT_unnamed_raw','job_scope_V4_raw','job_scope_V4_distinct'],resources)
    report.extend(['## Q5 operation coverage','','Frozen V4 models named successful opens within the verified worker tree. The additional generous V4 counts every named successful open in each scheduler-identified job capture, across all processes including runtime and scheduler helpers. It uses no AMBIT ancestry, rank or E1 binding. Its population can exceed the strict workload population. The category replay reproduced every frozen V4 and AMBIT value using Linux socket errno numbers. The application-only column below is a sensitivity comparison. The observations emulate coverage; the trial packets contain no independent Darshan counter for each category.','',
                   '| Job | Application-only raw | Frozen V4 raw | Generous V4 raw | AMBIT raw | AMBIT failed raw |',
                   '|---|---:|---:|---:|---:|---:|'])
    for j in sorted({r[1] for r in resources}):
        rows=[r for r in resources if r[1]==j]
        def total(i):
            vals=[r[i] for r in rows if r[i] is not None]
            return str(sum(vals)) if vals else '—'
        report.append('| '+' | '.join([j,*map(total,(3,5,12,7,9))])+' |')
    report.append('| **Total** | '+' | '.join(str(sum(r[i] for r in resources if r[i] is not None)) for i in (3,5,12,7,9))+' |')
    report.extend(['','Raw totals count records. Distinct counts in the CSV refer to operation/target/outcome within one job and category. Unsupported failure and socket counts remain unknown for V4. The cancelled job 16783 produced no worker inventory. GR4J submitted no job.','','[Every unit and answer](tables-answers.csv) · [Counts by label](tables-counts.csv) · [Q5 per job and category](tables-q5.csv) · [Clock sensitivity and conflict adjudication](conflicts.md)'])
    (DIR/'tables.md').write_text('\n'.join(report)+'\n')

if __name__=='__main__':
    run()
