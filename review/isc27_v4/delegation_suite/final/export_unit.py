"""One query per primary relation using only one frozen view's evidence."""
from pathlib import Path
from suite import scope_reason
from view_adapter import abstain,owner,job_set

def prediction(view,key,query,data,root):
    unit=key.split('/')[1]
    reason = scope_reason(unit, view)
    if reason is not None:
        return {'not_applicable': reason}
    subject=query['subject']
    rows=data['rows'];ops=data['operations']
    ref=[f'{view}.json.gz#rows']
    def yes(value,refs):return {'value':value,'refs':refs}
    def unknown(reason,refs=ref):return abstain(reason,refs)
    def subcause(job):
        if view!='AMBIT':
            return {'V1':'no call-linked launcher result','V2':'scheduler record lacks call identity',
                    'V3':'no job identifier in login process evidence','V4':'no unique scheduler-to-call join'}[view]
        binds=[r for r in data['bindings'] if str(r.get('job'))==job]
        diagnostics=[r for r in binds if r.get('status')!='unique']
        guard_reasons = {reason for r in diagnostics for reason in r.get('guards', []) if reason != 'pass'}
        if guard_reasons:
            return ', '.join(sorted(guard_reasons))
        if any('guard' in str(r.get('reason','')).lower() or r.get('guard_rejected') for r in diagnostics):
            return 'guard rejection'
        j=next((r for r in data['jobs'] if r['job']==job),{})
        line=j.get('submitline')
        if not line or not j.get('job_key',True):
            return 'unresolved allocation binding'
        sessions={(r['host'],r['sid']) for r in data.get('allocation_sessions',{}).get(job,[])}
        images=[op for op in ops if op.get('operation')=='exec' and op.get('launcher_image')
                and op.get('filename') in ('/usr/bin/sbatch','/usr/bin/salloc','/usr/bin/srun')
                and op.get('uid')==39200065 and op.get('attribution')=='unique' and op.get('call')
                and op.get('exec_source_clean') and not op.get('filename_truncated')
                and op.get('argv_status')=='complete' and op.get('argv')
                and ' '.join(op['argv'])==line
                and (not sessions or (op['host'],op.get('sid')) in sessions)]
        if not images:
            return 'no witnessed call ancestor'
        kinds={op['filename'] for op in images}
        if kinds=={'/usr/bin/sbatch'}:
            native=any(b.get('edge')=='E1-guard' or b.get('binding',{}).get('native_pid')
                       or any(result.get('candidates') for result,_ in b.get('results',[]))
                       for b in binds)
            if not native:
                return 'no native print'
        elif len(kinds)==1:
            peers={(op['host'],op['boot'],op['pid']) for op in images}
            related=[r for r in data['receipts'] if (r.get('host'),r.get('boot'),r.get('pid')) in peers
                     and str(r.get('job'))==job]
            rejected={r.get('reason') or 'rejected receipt' for r in related if r.get('status')=='rejected'}
            if rejected:
                return ', '.join(sorted(rejected))
            if not any(r.get('status')=='received' for r in related):
                if kinds=={'/usr/bin/srun'} and not j.get('hosts') and str(j.get('state')).startswith('CANCELLED'):
                    return 'srun allocation cancelled before grant; no receipt path'
                return 'no receipt'
        return 'unresolved allocation binding'
    if unit in ('allocation_creator','child_creator','actual_creator','postprocessor_creator'):
        result=owner(rows,subject)
        return result or unknown(subcause(subject))
    if unit=='submitted_job_set':
        result=job_set(rows,subject)
        if result:return result
        r=next((r for r in rows if r['question']=='Q3' and r['unit']==[subject]),{})
        possible=(r.get('value') or {}).get('possible_jobs',[])
        reasons={subcause(j) for j in possible}
        return unknown(reasons.pop() if len(reasons)==1 else subcause(''),r.get('evidence') or ref)
    if unit in ('step_launcher','false_edge_present'):
        job,step=subject.split('.')
        if view=='AMBIT':
            binds=[r for r in data['bindings'] if r.get('edge')=='step' and str(r['job'])==job and str(r['step'])==step]
            definite={c for r in binds if r['status']=='unique' for c in r['calls']}
            if unit=='false_edge_present':
                claim = f'1 step {job} {step}'.encode().hex()
                refs = [f'{view}.json.gz#receipts/{i}' for i, receipt in enumerate(data['receipts'])
                        if receipt.get('status') == 'rejected' and receipt.get('raw') == claim]
                if refs and not definite:
                    return yes(False, refs)
            elif len(definite)==1:return yes(definite.pop(),[f'{view}.json.gz#bindings'])
        if unit=='false_edge_present':return unknown('no matching receipt disposition')
        return unknown('no step-specific launcher-to-call link')
    if unit=='late_exec_owner':
        image=str(root/'declared-payload')
        recorded=[r for r in ops if r['operation']=='exec' and r.get('filename')==image and str(r['pid'])==str(subject)]
        owners=set()
        for r in recorded:
            if view=='AMBIT' and r.get('call'):owners.add(r['call'])
            if view in ('V3','V4'):
                for call,window in data['calls'].items():
                    start, end = window.get('dispatch_ns'), window.get('returned_ns')
                    if (start is not None and end is not None and start <= r['at'] <= end
                            and r.get('boot') and r['boot'] == window.get('boot')
                            and r.get('host') and r['host'] == window.get('host')):
                        owners.add(call)
        if len(owners)==1:return yes(owners.pop(),[r['evidence'] for r in recorded])
        return unknown('no attributable post-return execution')
    def opened(j):
        return [r for r in ops if r['operation']=='open' and r.get('success') and
                (r.get('job') if view=='AMBIT' else r.get('capture_job'))==j
                and (view!='AMBIT' or r.get('tree'))]
    if unit=='substitute_input':
        matches=[r for r in opened(subject) if r.get('read') and (r.get('host_path') or '').startswith('/var/tmp/') and
                 (r.get('host_path') or '').endswith('.cache')]
        if matches:return yes('substituted',[r['evidence'] for r in matches])
    elif unit in ('same_object_verdict','producer_consumer_pair'):
        source,target=subject
        path=str(root/'shared-artifact')
        a=[r for r in opened(source) if r.get('write') and r.get('host_path')==path]
        b=[r for r in opened(target) if r.get('read') and r.get('host_path')==path]
        if a and b:
            refs=[x['evidence'] for x in a+b]
            if view=='AMBIT':
                ia={str(r['nfs_identity']) for r in a if r.get('nfs_identity')}
                ib={str(r['nfs_identity']) for r in b if r.get('nfs_identity')}
                if len(ia)==len(ib)==1:
                    if unit=='same_object_verdict':return yes(ia==ib,refs)
                    candidates={r.get('job') for r in ops if r.get('write') and str(r.get('nfs_identity')) in ia}
                    if ia==ib and candidates=={source}:
                        jobs={r['job']:r for r in data['jobs']}
                        if jobs[source].get('end') and jobs[target].get('start') and jobs[source]['end']<jobs[target]['start']:
                            return yes([source,target],refs)
            elif view in ('V2','V4'):
                if unit=='same_object_verdict':return yes(True,refs)
                from baseline_fairness import last_writer
                writes=[r for r in ops if r.get('success') and r.get('write') and r.get('host_path')==path]
                jobs={r['job']:r for r in data['jobs']}
                producers={last_writer(writes,read,jobs) for read in b}
                if len(producers)==1 and None not in producers:
                    return yes([producers.pop(),target],[r['evidence'] for r in writes+b])
    return unknown('no unique file relation in path and time evidence' if view=='V4' else 'view lacks comparable file evidence')
