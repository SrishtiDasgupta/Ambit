"""Count field verdicts without promoting a partial witness to a whole-answer verdict."""
import csv
import gzip
import json
from collections import Counter
from pathlib import Path


def corroborated_owners(rows, source):
    candidates = {}
    def add(job, call, refs):
        candidates.setdefault(job, {}).setdefault(call, []).extend(refs)
    for row in rows:
        for field in row['fields']:
            if field['field']=='job submitting call' and field['expected'] is not None:
                add(row['unit'][0], field['expected'], field['evidence'])
    for job, (call, refs) in source.get('direct_batch', {}).items():
        add(job, call, refs)
    for job,(call,refs) in source.get('acknowledged_pending_srun',{}).items():
        add(job,call,refs)
    for r in source.get('receipts', []):
        job = str(r['job'])
        if (r['launcher'], r['kind'], r['step'], r['status']) != ('srun','step',0,'received'):
            continue
        if r['scheduler_step'] != [r['host'],r['pid']]:
            continue
        snapshots = source['snapshots'][job]
        if {(s['host'],s['sid']) for s in snapshots} != {(r['host'],r['sid'])}:
            continue
        peers = [g for g in source['generations'] if (g['host'],g['boot'],g['session']) ==
                 (r['host'],r['boot'],r['sid'])]
        execs = [(call,e) for call,events in source['launch_execs'].items() for e in events
                 if (e['host'],e['boot'],e['pid'],e['filename']) ==
                    (r['host'],r['boot'],r['pid'],'/usr/bin/srun')]
        if (len(peers)==1 and peers[0]['pid']==r['pid'] and peers[0]['exe']=='/usr/bin/srun'
                and len(execs)==1):
            call, e = execs[0]
            add(job,call,[e['evidence'],snapshots[0]['record'],
                          dict(file='operator/launcher-evidence.json',receipt=r['index'])])
    return {j: (call,refs) for j, choices in candidates.items() if len(choices)==1
            for call,refs in choices.items()}


def component_rows(rows, jobs, owners, steps=None):
    steps = steps or {}
    for row in rows:
        q, unit, value = row['question'], row['unit'], row['value']
        supplied = row['label'] in ('resolved','declared')
        def check(name, actual, expected, refs):
            outcome = ('not applicable' if row['label']=='not_applicable' else
                       'no witness' if expected is None else 'unknown' if actual is None else
                       'correct' if actual==expected else 'wrong')
            return dict(question=q, unit=unit, view=row['view'], component=name, outcome=outcome,
                        observed=actual, expected=expected, evidence=refs)
        for f in row['fields']:
            name = f['field']
            if name.startswith('submitted ') or name=='job submitting call':
                continue
            actual = f['observed']
            if name.startswith('input content version '):
                name = 'input content version'
            if name=='login executions (image multiplicities)':
                name = 'login executions'
                if isinstance(value,dict) and isinstance(value.get('login_execs'),list):
                    actual = dict(Counter(value['login_execs']))
            yield check(name,actual,f['expected'],f['evidence'])
        if q=='Q3':
            actual = None
            if supplied and isinstance(value,dict) and isinstance(value.get('submissions'),list) and value.get('completeness')!='unknown':
                actual = sorted({str(s['job']) for s in value['submissions']})
            expected = (sorted(j for j in jobs if owners[j][0]==unit[0])
                        if jobs.issubset(owners) else None)
            refs = ['window.json'] + [ref for j in sorted(jobs & owners.keys()) for ref in owners[j][1]]
            yield check('submitted job set',actual,expected,refs)
            for job, (call, proof) in sorted(owners.items()):
                if call != unit[0] or job not in jobs:
                    continue
                listed = {str(s['job']) for s in (value or {}).get('submissions',[])}
                membership = True if job in listed else False if actual is not None else None
                yield check('membership of submitted job '+job,membership,True,proof)
        elif q=='Q7' and unit[1]=='submission call':
            owner, refs = owners.get(unit[0],(None,[]))
            yield check('job submitting call',value if supplied else None,owner,refs)
        elif q=='Q7' and unit[1]=='failed steps' and unit[0] in steps:
            yield check('failed step states and exits',value if supplied else None,
                        steps[unit[0]],['scheduler/'+unit[0]+'.psv'])
        elif q=='Q1':
            if not any(f['field'].startswith('input content version ') for f in row['fields']):
                yield check('input content version',None,None,[])
            yield check('physical input identity',None,None,[])


PENDING_REFERENCE = "scheduler- and transcript-corroborated reconstruction"


def publish(trial, rows, jobs, owners, steps, dst, reconstructed=()):
    from login_evaluation import REFERENCE
    fields = list(component_rows(rows, jobs, owners, steps))
    counts = Counter((r['view'],r['question'],'whole answer',r['adjudication'],r.get('verdict_basis') or (REFERENCE if r['question']=='Q3' else '')) for r in rows)
    for r in fields:
        component = r['component']
        if r['question']=='Q3' and component=='login executions':
            r['verdict_basis']=REFERENCE
        if component.startswith('membership of submitted job '):
            component = 'membership of submitted job'
        if reconstructed and (component == 'submitted job set' and r['expected'] is not None or
                component == 'job submitting call' and r['unit'][0] in reconstructed or
                component == 'membership of submitted job' and r['component'].split()[-1] in reconstructed):
            r['verdict_basis'] = PENDING_REFERENCE
        counts[r['view'],r['question'],component,r['outcome'],r.get('verdict_basis','')] += 1
    with (dst/'review-counts.csv').open('w',newline='') as stream:
        writer=csv.writer(stream,lineterminator='\n')
        writer.writerow(['trial','view','question','component','verdict','units','login_verdict_basis'])
        for key,n in sorted(counts.items()):
            writer.writerow([trial,*key[:4],n,key[4]])
    (dst/'review-components.jsonl.gz').write_bytes(gzip.compress(
        b''.join(json.dumps(f,sort_keys=True).encode()+b'\n' for f in fields),mtime=0))


def project_components(dst, rows, jobs, files, source):
    from src.ambit.isc_campaign_public_operations import _step_report
    steps = {}
    accounting = dst/'scheduler'
    accounting.mkdir(exist_ok=True)
    for job in sorted(jobs):
        name = f'scheduler/{job}.psv'
        if name in files:
            (dst/name).write_text(files[name])
            failed = _step_report(job,files[name],name)
            if failed is not None:
                steps[job] = failed['value']
    publish(dst.name,rows,jobs,corroborated_owners(rows,source),steps,dst,source.get('acknowledged_pending_srun',{}))
