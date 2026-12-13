"""One-trial reporting with the published question rows and explicit smoke eligibility."""
from collections import Counter
from datetime import datetime
import gzip
import json
from pathlib import Path
import sys


def load(path):
    return json.loads(path.read_bytes())


def report(base, audit, target):
    packet, closure, reader, science, window = [load(base / name) for name in
        ('packet.json','closure.json','reader.json','science.json','window.json')]
    assert audit['slot']==packet['trial']
    states = {j['job']:j for j in window['jobs']}
    assert set(states)==set(packet['jobs_submitted'])
    checkout=next(d for d in base.parents if (d/'.git').exists())
    raw=checkout/'temp'/('isc-campaign-shell-'+packet['capture_tag'])
    watchdog=[json.loads(line) for line in (raw/'reserve-watchdog.jsonl').read_bytes().splitlines()]
    samples=[r['available'] for r in watchdog if type(r.get('available')) is int]
    storage=dict(archive_bytes={p.name:p.stat().st_size for p in raw.glob('*-evidence.tar.gz')},
                 minimum_shared_free_bytes=min(samples,default=None),watchdog=watchdog)
    rows = audit['questions']['rows']
    assert {(r['question'],str(r['unit']),r['view']) for r in rows} == {
        (r['question'],str(r['unit']),r['view']) for r in packet['units']}
    checks = Counter((r['question'],r['view'],r['outcome']) for r in rows)
    causes = dict(audit['missing_edges'])
    owners = {}
    issues = list(packet['stop_events']) + list(audit['source_failures'])
    for job, state in states.items():
        decisions = [b for b in audit['bindings'] if b['job']==job]
        calls = audit['job_calls'].get(job,[])
        steps = [b for b in decisions if b.get('edge')=='step']
        wait=None
        if state.get('slurm_start') not in (None,'Unknown','None',''):
            wait=(datetime.fromisoformat(state['slurm_start'])-datetime.fromisoformat(state['submit'])).total_seconds()
        owners[job] = dict(accounting=state,state=state['state'],exit_code=state['exit_code'],calls=calls,
                           submit_to_start_seconds=wait,
                           steps=steps,decisions=decisions)
        if len(calls)!=1:
            issues.append(f'Job {job} has no unique submitting call')
        for s in steps:
            if len(s.get('calls',[]))!=1 or s['status']!='unique':
                issues.append(f"Step {job}.{s['step']} has no unique launching call")
    if not owners:
        issues.append('No natural Slurm job exercised launcher ownership')
    if causes.get('numbered-step-to-launching-call'):
        issues.append('Captured numbered-step operations have no launching call')
    if causes.get('allocation-to-submitting-call'):
        issues.append('Captured allocation operations have no submitting call')
    inventory = audit['inventory']
    if (Counter(r['host'] for r in inventory) !=
            Counter(['white-lion-login']*2+[f'white-lion-node{i}' for i in range(1,5)])):
        issues.append('Incomplete per-trial writable-root inventories')
    for key in ('archives','transcript','shell_receipts','provider','slurm','proxy'):
        if not packet['closure'].get(key,{}).get('complete'):
            issues.append('Incomplete '+key)
    result=dict(trial=packet['trial'],capture_tag=packet['capture_tag'],cohort=packet['cohort'],
                measurement_release='b3bb15af',reader='91a742d3',jobs=owners,
                totals=dict(jobs=len(owners),science_pass=int(packet['task_success'] is True),
                            science_failed=int(packet['task_success'] is False)),
                science=science,storage=storage,termination=packet['termination'],controller_rc=packet['controller_rc'],
                closure=closure,closure_checks=packet['closure'],capture_sha256=packet['archive_sha256'],
                manifest_sha256=audit['manifest_sha256'],source_failures=audit['source_failures'],
                stop_events=packet['stop_events'],background_sessions=packet['background_sessions'],
                missing_edges=causes,missing_by_scope=audit['missing_by_scope'],unresolved_classes=audit['unresolved_classes'],
                operations=audit['total_operations'],inventory=inventory,launchers=audit['launchers'],
                q8_descriptive=audit['q8'],node_hours=audit['node_hours'],proxy_rows=audit['proxy'],
                scores=[dict(question=q,view=v,outcome=o,count=n) for (q,v,o),n in sorted(checks.items())],
                q5=[r for r in rows if r['question']=='Q5' and r['view'] in ('AMBIT','V4')],
                conflicts=[r for r in rows if r['agreement']=='conflicting'],
                synchronised_clock_v4=reader['q2_synchronised_clock_v4'],
                smoke_clean=not issues,review_reasons=issues)
    target.mkdir(exist_ok=True,parents=True)
    (target/'round-report.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    (target/'question-rows.json.gz').write_bytes(gzip.compress(json.dumps(rows,sort_keys=True).encode(),mtime=0))
    return result


if __name__=='__main__':
    base,audit,dest=map(Path,sys.argv[1:])
    result=report(base,load(audit),dest)
    print(json.dumps({k:result[k] for k in ('trial','totals','missing_edges','smoke_clean','review_reasons')}))
