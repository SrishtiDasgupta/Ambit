"""One injected failure at a time; original archives are verified before masking."""
from collections import Counter
from contextlib import ExitStack
from dataclasses import replace
import hashlib
import json
from pathlib import Path
from unittest.mock import patch
from masked_reader import load, HERE, run


def drop(rows, predicate, remove=True):
    matches=[i for i,r in enumerate(rows) if predicate(r)]
    if len(matches)!=1:raise ValueError(('expected exactly one target',matches))
    i=matches[0]
    target=rows[i]
    if remove:rows.pop(i)
    return target


def replay(row,kind):
    from src.ambit import isc_campaign_v4_normalize as n
    from src.ambit.observer_source_health import audit_native_sources
    target=row['target']
    mutated=[]
    observed={}
    original=n.read_transport
    def transport(*args,**kwargs):
        scope=original(*args,**kwargs)
        if kind in ('fork','E1') and (scope.job is not None or scope.host!=n.ROOT):return scope
        if kind in ('task','ring') and (scope.job!=target['job'] or scope.host!=target['node']):return scope
        if kind not in ('fork','E1','task','ring'):return scope
        members=dict(scope.members)
        member={'fork':'process/events.jsonl','ring':'process/events.jsonl',
                'E1':'success/events.jsonl','task':'notices.jsonl'}[kind]
        original_lines=members[member].splitlines(keepends=True)
        records=list(map(json.loads,original_lines))
        positions={id(obj):i for i,obj in enumerate(records)}
        if kind=='fork':
            item=drop(records,lambda r:r.get('payload',{}).get('event',{}).get('child_pid')==target['pid']
                      and r['payload']['common']['boot_ns']==target['birth'])
        elif kind=='E1':
            item=drop(records,lambda r:r['record_kind']=='sbatch_stdout' and r['payload']['tgid']==target['pid']
                      and r['payload']['exec_boot_ns']==target['exec_ns'])
        elif kind=='task':
            item=drop(records,lambda r:r['notice']['action']=='rank-entry' and r['notice']['step_id']==0)
        else:
            item=drop(records,lambda r:r.get('record_kind')=='health' and r['payload'].get('status')=='stopped',False)
            if item['payload']['ring_reservation_failures']!=0:raise ValueError('initial loss')
            item['payload']['ring_reservation_failures']=1
            item['payload']['kernel_events_observed']+=1
        i=positions[id(item)]
        if kind=='ring':
            original_lines[i]=json.dumps(item,separators=(',',':')).encode()+b'\n'
        else:
            original_lines.pop(i)
        members[member]=b''.join(original_lines)
        health=audit_native_sources(*(json.loads(members[k]) for k in (
            'capture-profile.json','capture-binding.json','capture-terminal.json')),members)['sources']
        channel='success' if kind=='E1' else 'process'
        mutated.append(dict(file=str(scope.path),member=scope.prefix+member,original_sha256=scope.pins[member],
            derived_sha256=hashlib.sha256(members[member]).hexdigest(),line=i+1,
            resulting_health=health[channel]['status'],record_sha256=hashlib.sha256(json.dumps(item,sort_keys=True).encode()).hexdigest()))
        return replace(scope,members=members,health=health)
    retained=n.retained
    def omit_receipt(root,manifest,key,default=None):
        data=retained(root,manifest,key,default)
        if kind=='receipt' and key=='operator/launcher-evidence.json' and data:
            receipts=list(data['receipts'])
            item=drop(receipts,lambda r:r.get('status')=='received' and r.get('launcher')=='srun'
                      and str(r.get('job'))==target['job'] and str(r.get('step'))=='0')
            if not mutated:mutated.append(dict(file=key,job=item['job'],pid=item['pid'],step=item['step']))
            return dict(data,receipts=receipts)
        return data
    normalize=n.normalize
    def capture(*args,**kw):
        report=normalize(*args,**kw)
        observed['sources']=report['source_failures']
        observed['ops']={r['id']:(r.get('call'),r.get('capture_job'),r['host'],r['pid'],r['operation'],
            (r.get('tree') or {}).get('step')) for r in report['operations']}
        return report
    with ExitStack() as stack:
        for name,f in (('read_transport',transport),('retained',omit_receipt),('normalize',capture)):
            stack.enter_context(patch.object(n,name,f))
        pred=run(row['slot'],row['queries'],row['label'],kind)
    if kind!='intact' and len(mutated)!=1:raise ValueError(('intervention count',mutated))
    return pred,observed,mutated


def main():
    load()
    plan=json.loads((HERE/'loss-plan.json').read_bytes())
    results=[]
    for row in plan:
        before,baseline,_=replay(row,'intact')
        for kind in row['injections']:
            try:
                after,trial,mutation=replay(row,kind)
            except Exception as exc:
                import traceback
                results.append(dict(slot=row['slot'],injection=kind,error=str(exc),traceback=traceback.format_exc()))
                continue
            changes=[]
            for key,old in baseline['ops'].items():
                new=trial['ops'].get(key)
                if old[0] is None or new and old[0]==new[0]:continue
                previous,job,host,pid,op,step=old
                case=row['target']
                # This workload's sbatch is a leaf on login; no process forks beneath it.
                in_scope=(job==case['job'] if kind!='task' else job==case['job'] and str(step)=='0')
                if kind=='fork' and host=='white-lion-login' and pid==case['pid']:in_scope=True
                changes.append(dict(id=key,before=previous,after=new[0] if new else None,
                    present=new is not None,within_target_scope=in_scope))
            gained=[k for k,new in trial['ops'].items() if new[0] and not (baseline['ops'].get(k) or [None])[0]]
            results.append(dict(slot=row['slot'],injection=kind,mutated=mutation,source_failures=trial['sources'],
                changes=changes,gained=gained,baseline_answers=before,answers=after,
                baseline_credited=sum(v[0] is not None for v in baseline['ops'].values()),
                retained_in_target=[k for k,v in baseline['ops'].items() if v[0] and v[1]==row['target']['job']
                    and (kind!='task' or str(v[5])=='0') and (trial['ops'].get(k) or [None])[0]==v[0]]))
    import gzip
    (HERE/'loss-results.json.gz').write_bytes(gzip.compress(json.dumps(results).encode(),mtime=0))

if __name__=='__main__':main()
