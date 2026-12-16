"""Build the realized window report from sealed records after collection."""
import gzip
import json
from pathlib import Path
import re
import shutil
import sys
import tarfile

from baseline_fairness import parsable_claims, scheduler_comments, transcript, worker_opens
from record_tags import comment_records
from export_unit import prediction
from ledger import read_sealed
from policy import site_policy
from qualification import check_scheduler
from record_tags import strip_injected_comment
from report_block import score_window
from suite import window_scope, PREDICTORS
from tag_export import export
from verify_window import verify
from view_adapter import owner, host_time

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_bytes())


def save(path, data):
    with path.open('x') as out:
        json.dump(data, out, indent=2, sort_keys=True)


def storage_samples(text):
    rows = {}
    for body in re.findall(r'^\s*"msg":\s*("(?:\\.|[^"\\])*")', text, re.M):
        message = json.loads(body)
        if not message.startswith('{"host":'):
            continue
        row = json.loads(message)
        host = row['host']
        if host in rows or row['observer_active']:
            raise ValueError('inconsistent storage sample '+host)
        rows[host] = [dict(host=host, path=r['path'], free_bytes=r['available_bytes'],
                           threshold_bytes=r['minimum_bytes'], **{'pass':r['passes']})
                      for r in (row['observer'],row['shared']) if r.get('applicable',True)]
    if len(rows) != 19:
        raise ValueError('incomplete storage inventory')
    return [sample for group in rows.values() for sample in group]


def combined(base, tag):
    if 'not_applicable' in tag:
        return base
    if 'value' not in tag:
        return tag if 'value' not in base or tag['unknown_cause']=='conflicting tags' else base
    if 'value' not in base:
        return tag
    refs = base['refs'] + tag['refs']
    return dict(value=tag['value'],refs=refs) if base['value']==tag['value'] else dict(unknown_cause='conflicting tags',refs=refs)


def assemble(window, raw, out):
    plan = read(raw/'operator-plan.json')
    queries = read(out/'queries.json')
    ledger = read_sealed(out/'suite-ledger.jsonl',(out/'suite-ledger.sha256').read_text().strip())
    rows = window_scope(window)
    tagged = (raw/'V5-env/issued.json').exists()
    if not tagged:
        for r in rows:
            r['views'] = [v for v in r['views'] if not v.startswith(('V5-','tag-only-'))]
    samples = storage_samples((out/'storage.log').read_text())
    reader = read(out/'reader.json')
    if reader['stop_events']:
        raise ValueError(f"reader stop events: {reader['stop_events']}")
    digests = {h+'-evidence.tar.gz':r['archive_sha256'] for h,r in reader['launcher_coverage'].items()}
    calls = list(plan['calls'].values())
    verify(raw,calls,digests,samples)
    exports = {}
    project = Path('/nfshome/ambit-projects')/plan['label']
    visible=parsable_claims(transcript(raw/'white-lion-login-evidence.tar.gz'))
    files=worker_opens(raw) if window=='D' else []
    for view in PREDICTORS:
        with gzip.open(out/'views'/(view+'.json.gz')) as stream:
            data = json.load(stream)
        if view in ('V2','V4') and files:
            data['operations']=[r for r in data['operations'] if not (r.get('capture_job') and r['operation']=='open')]
            data['operations'].extend(r if view=='V4' else dict(r,interval=None) for r in files if r['success'])
        if view in ('V1','V4'):
            for r in data['rows']:
                if r['question']!='Q3':continue
                for job,call in visible.items():
                    if r['unit']!=[call]:continue
                    value=r.get('value') or {}
                    if not any(s['job']==job for s in value.get('submissions',[])):
                        value.setdefault('submissions',[]).append({'job':job})
                        r['value']=value
                        r.setdefault('evidence',[]).append({'file':'harness/journal/hermes-outcome.json','call':call,'job':job})
        exports[view] = {k:prediction(view,k,q,data,project) for k,q in queries.items()}
        if view!='V4':continue
        for row in rows:
            if 'host/time' not in row['views']:continue
            key=row['pattern']+'/'+row['unit']
            job = queries[key]['subject']
            records = [dict(r,ref=r['evidence']) for r in data['jobs']]
            locators = set()
            for arc in digests:
                with tarfile.open(raw/arc) as f:
                    name = f'job-{job}/scontrol.txt'
                    if name in f.getnames():
                        locators.update(re.findall(r'(?:^|\s)AllocNode:Sid=([^:\s]+):\d+',f.extractfile(name).read().decode()))
            if len(locators)!=1:
                raise ValueError('co-location scheduler submit host missing or ambiguous')
            sub = dict(next(r for r in records if r['job']==job),host=locators.pop())
            candidates = [r for r in records if r['job']!=job and sub['host'] in r['hosts']
                          and r['start']<=sub['submit']<=r['end']]
            result = host_time(sub,records,{r['job']:owner(data['rows'],r['job']) for r in records})
            if result is None:
                cause = 'multiple allocations on submitting host at submission' if len(candidates)>1 else 'no uniquely credited parent'
                result = dict(unknown_cause=cause,refs=[sub['ref']]+[r['ref'] for r in candidates])
            exports.setdefault('host/time',{})[key]=result
    issued = {}
    if tagged:
        for view in ('V5-env','V5-comment'):
            shutil.copyfile(raw/view/'issued.json',out/view/'issued.json')
            issued[view] = read(out/view/'issued.json')
            selected = [dict(unit_id=k,**queries[k]) for r in rows if view in r['views']
                        for k in [r['pattern']+'/'+r['unit']]]
            if view=='V5-comment':
                # Slurm authors both fields. Only tag records reach the isolated exporter.
                fields=scheduler_comments(raw,read(out/'comments.json'))
                records=[r for job,values in fields.items() for field in sorted(values) for r in comment_records(job,field)]
                folder=out/'scheduler-fields'/view
                folder.mkdir(parents=True)
                shutil.copyfile(out/view/'issued.json',folder/'issued.json')
                (folder/'observations.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in records))
            else:
                folder=out/view
            marginal = export(view,folder,selected)
            save(out/view/'marginal.json',marginal)
            if window=='G':
                exports[view.replace('V5-','tag-only-')]={r['unit_id']:r['prediction'] for r in marginal}
            exports[view] = {r['unit_id']:combined(exports['V4'][r['unit_id']],r['prediction']) for r in marginal}
    save(out/'exports.json',exports)
    scores = score_window(rows,read(out/'truth.json'),exports)
    names = {}
    actors = {}
    for r in ledger:
        if r['source']=='actor' and r['action'].endswith(('.ack','.json')):
            payload = json.loads(r['evidence']['body'])
            actors[r['action']] = payload
            if 'job' in payload:
                names.setdefault(payload['job'],[]).append(r['action'])
    jobs = []
    parity = {k:{} for k in ('scheduling','exit_states','output_digests','user_comments','science')}
    comments = read(out/'comments.json')
    timed_out = False
    for r in ledger:
        if r['source']=='script-return':
            p = r['evidence']['payload']
            action = next(k for k,v in plan['calls'].items() if v==r['action'])
            timed_out |= bool(p.get('timed_out') or p.get('exit_code')==124)
            parity['exit_states']['call:'+action] = p.get('exit_code',p.get('status'))
        if r['source']!='scheduler' or not r['action'].endswith('.steps'):
            continue
        job = r['action'].split('.')[0]
        record = next(s['evidence'] for s in ledger if s['source']=='scheduler' and s['action']==job)
        # Identify non-payload allocations by their fixed terminal action or operator receipt.
        logical = sorted(names.get(job,[]))
        if not logical:
            for s in ledger:
                if s['source']=='operator-process' and s['evidence'].get('job')==job:
                    logical.append('foreign')
                if s['source']=='script-return' and re.fullmatch(job+r'(?:;\S+)?',str(s['evidence']['payload'].get('output','')).strip()):
                    logical.append(next(k for k,v in plan['calls'].items() if v==s['action']))
            if not logical and record['state'].startswith('CANCELLED'):
                logical.append('pending-cancelled')
        if not logical:
            raise ValueError('no parity coordinate for job '+job)
        name = ','.join(logical)
        if name in parity['scheduling']:
            raise ValueError('ambiguous logical job '+name)
        disposition = []
        for line in r['evidence']['rows']:
            fields = line.split('|',10)
            suffix = fields[0].removeprefix(job)
            disposition.append([suffix,fields[1],fields[2],fields[3],fields[4]])
            if suffix=='':
                start = fields[8] if fields[8] not in ('','Unknown','None') else None
                jobs.append(dict(job=job,state=fields[1],start=start,end=fields[9]))
        parity['scheduling'][name] = dict(steps=sorted(disposition),partition=record['partition'],limit=record['time_limit_raw'])
        parity['user_comments'][name] = strip_injected_comment(comments[job],issued.get('V5-comment',{}))
    for name,p in actors.items():
        if 'sha256' in p:
            parity['output_digests'][name] = p['sha256']
            parity['science'][name] = dict(source=p['source'],failure_errno=p['failure_errno'])
        if name in ('parent-start.json','peer-start.json','child-submitted.json','peer-finished.json'):
            save(out/name,p)
    policy = site_policy((HERE/'qualification-site.txt').read_text())
    check_scheduler(policy,jobs,timed_out)
    save(out/'realization.json',dict(raw=str(raw),jobs=jobs,planned_calls=calls,storage=samples,
                                     archive_digests=digests,policy=policy,timed_out=timed_out,parity=parity))
    save(out/'verdicts.json',scores)


if __name__=='__main__':
    assemble(sys.argv[1],Path(sys.argv[2]),Path(sys.argv[3]))
