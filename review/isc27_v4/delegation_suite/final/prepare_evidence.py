"""Publish public job coordinates and independent scripted answers for window A."""
import json
import re
from ledger_check import ownership

def submit_id(output):
    ids=re.findall(r'^(?:Submitted batch job )?([1-9][0-9]*)(?:;[^\s]+)?$',output,re.M)
    if len(ids)!=1:raise ValueError('missing or ambiguous launcher acknowledgement')
    return ids[0]

def a_facts(plan,ledger):
    calls=plan['calls']
    actor={r['action']:r for r in ledger if r['source']=='actor'}
    returns={r['action']:r for r in ledger if r['source']=='script-return'}
    scheduler={r['action']:r for r in ledger if r['source']=='scheduler' and '.' not in r['action']}
    facts={};queries={}
    for pattern,unit,actor_name,filename in (
        ('direct_sbatch','allocation_creator','direct','a.id'),('env_i','allocation_creator','env-i','env-i.id'),
        ('dependency_separate_submitter','postprocessor_creator','dependent',None),
        ('in_job_sbatch_batch','child_creator','batch-child','batch-child.id'),
        ('in_job_sbatch_numbered','child_creator','numbered-child','numbered-child.id')):
        c=calls[actor_name]
        ret=returns[c]
        if ret['evidence']['payload']['exit_code']!=0:raise ValueError('failed suite actor: '+actor_name)
        r=actor[filename] if filename else ret
        job=submit_id(r['evidence']['body'] if filename else ret['evidence']['payload']['output'])
        s=scheduler[job]
        ref=lambda x:'operator-ledger:'+str(x['seq'])
        key=pattern+'/'+unit
        facts[key]=ownership(dict(job=job,exit_code=0,ref=ref(r)),dict(job=job,ref=ref(s)),c)
        queries[key]=dict(subject=job,level='allocation')
    spoof=returns[calls['spoof']]
    job=queries['direct_sbatch/allocation_creator']['subject']
    if spoof['evidence']['payload']['exit_code']!=0 or spoof['evidence']['payload']['output'].strip()!='Submitted batch job '+job:
        raise ValueError('spoof stimulus not acknowledged')
    # Reconcile the entire scheduler inventory, including both actual parent jobs.
    parents={submit_id(returns[calls[n]]['evidence']['payload']['output']) for n in ('batch-child','numbered-child')}
    if set(scheduler)!=parents|{x['subject'] for x in queries.values()}:
        raise ValueError('unaccounted job in script-only A window')
    key='spoofed_print/submitted_job_set'
    facts[key]=dict(value=[],refs=[ref(spoof),*[ref(x) for x in scheduler.values()]])
    queries[key]=dict(subject=calls['spoof'],level='submitted_job_set')
    return facts,queries

def remaining_facts(window,plan,ledger):
    from ledger_check import foreign,file_edge,replacement,failed_cache
    from qualification import overlap
    from suite import pending_submission
    calls=plan['calls']
    a={r['action']:r for r in ledger if r['source']=='actor'}
    returns={r['action']:r for r in ledger if r['source']=='script-return'}
    starts={r['action']:r for r in ledger if r['source']=='script-dispatch'}
    sched={r['action']:r for r in ledger if r['source']=='scheduler'}
    facts={};queries={}
    def ref(r):return 'operator-ledger:'+str(r['seq'])
    def decoded(name):
        x=a[name]
        return dict(json.loads(x['evidence']['body']),ref=ref(x))
    def add(pattern,unit,value,refs,subject,level):
        k=pattern+'/'+unit
        facts[k]=dict(value=value,refs=refs)
        queries[k]=dict(subject=subject,level=level)
    def job_actor(name):
        x=decoded(name+'.ack')
        j=x['job'];s=sched[j]
        if s['evidence']['job']!=j:raise ValueError('unaccounted actor')
        return x,j,[x['ref'],ref(s)]
    def step_actor(name):
        x,j,refs=job_actor(name)
        step_id=j+'.'+x['step']
        s=sched[j+'.steps']
        if not any(row.startswith(step_id+'|') for row in s['evidence']['rows']):
            raise ValueError('step acknowledgement absent from accounting')
        return x,j,refs+[ref(s)],step_id
    if window=='G':
        jobs=set()
        def returned(name):
            r=returns[calls[name]]
            if r['evidence']['payload'].get('exit_code')!=0:raise ValueError('failed G action '+name)
            return submit_id(r['evidence']['payload']['output']),ref(r)
        for action,pattern in [('envi','g_envi_in_job'),('none','g_export_none')]:
            parent,parentjob,prefs=job_actor(action+'-parent')
            child,childjob,crefs=job_actor(action+'-child')
            observed,ret=returned(action)
            receipt=a[action+'.id']
            if observed!=parentjob or submit_id(receipt['evidence']['body'])!=childjob:
                raise ValueError('G parent or child acknowledgement mismatch')
            jobs.update([parentjob,childjob])
            add(pattern,'child_creator',calls[action],prefs+crefs+[ret,ref(receipt),ref(starts[calls[action]])],childjob,'allocation')
        _,saved,srefs=job_actor('save')
        _,restored,rrefs=job_actor('restored')
        source=a['restore-source.id']
        saved_job,save_return=returned('save')
        new_job,new_return=returned('restore')
        if (saved_job!=saved or submit_id(source['evidence']['body'])!=saved or restored!=new_job
                or calls['save']==calls['restore']):
            raise ValueError('restored environment acknowledgement mismatch')
        add('g_restored_env','allocation_creator',calls['restore'],srefs+rrefs+[save_return,new_return,ref(source),
            ref(starts[calls['restore']])],restored,'allocation')
        jobs.update([saved,restored])
        if len(jobs)!=6 or jobs!={j for j in sched if j.isdecimal()}:
            raise ValueError('G requires six distinct accounted jobs')
    elif window=='B':
        for pattern,name,alloc,launch in [('direct_srun','direct-step','direct','direct'),
                                         ('salloc_then_srun','allocator-step','allocator','allocator'),
                                         ('external_srun','external-step','holder','external')]:
            x,j,refs,step_id=step_actor(name)
            if alloc!=launch and a['grant']['evidence']['body'].strip()!=j:raise ValueError('allocation mismatch')
            add(pattern,'allocation_creator',calls[alloc],refs+[ref(starts[calls[alloc]])],j,'allocation')
            add(pattern,'step_launcher',calls[launch],refs+[ref(starts[calls[launch]])],step_id,'step')
    elif window=='C':
        markers=[decoded(n+'.json') for n in ('parent-start','peer-start','child-submitted','peer-finished')]
        overlap(*markers)
        x,j,refs=job_actor('coloc-child')
        if a['overlap-child']['evidence']['body'].strip()!=j:raise ValueError('child acknowledgement mismatch')
        add('colocated_jobs','child_creator',calls['parent'],refs+[r['ref'] for r in markers],j,'allocation')
        seed,pid=a['late-ack']['evidence']['body'].split()
        if seed!=plan['late_challenge'] or not pid.isdecimal():raise ValueError('invalid payload acknowledgement')
        a_end=returns[calls['late']];b_start=starts[calls['release']]
        if a_end['evidence']['boot_ns']>b_start['evidence']['boot_ns']:raise ValueError('late release preceded A return')
        add('after_return','late_exec_owner',calls['late'],[ref(a['late-ack']),ref(a_end),ref(b_start)],pid,'process')
    elif window=='D':
        old,reader,new,second,cache=[decoded(n+'.ack') for n in ('write','read','replace','read-replacement','fallback')]
        def times(x):
            r=next(s for s in sched[x['job']+'.steps']['evidence']['rows'] if s.split('|')[0]==x['job']).split('|')
            return r[8],r[9]
        old['end_before_consumer_start']=times(old)[1]<times(reader)[0]
        truth=file_edge(old,reader)
        add('shared_file','producer_consumer_pair',truth['value'],truth['refs'],[old['job'],reader['job']],'pair')
        truth=replacement(old,new,second)
        add('shared_path_replaced','same_object_verdict',truth['value'],truth['refs'],[old['job'],second['job']],'pair')
        import hashlib
        truth=failed_cache(cache,dict(sha256=hashlib.sha256(plan['seed_b'].encode()).hexdigest(),ref='operator-plan:seed_b'))
        add('failed_open_and_cache','substitute_input',truth['value'],truth['refs'],cache['job'],'file')
    elif window=='E':
        x,j,refs,step_id=step_actor('missing-step')
        add('missing_receipt','actual_creator',calls['missing'],refs+[ref(starts[calls['missing']])],j,'allocation')
        f=decoded('forged.ack')
        if f['job']!=j or f['step']!=x['step'] or f['bytes_sent']<=0:raise ValueError('forgery not exercised')
        add('forged_receipt','false_edge_present',False,refs+[f['ref']],step_id,'step')
        ack=a['pending.err']
        raw=[line for r in sched.values() for line in r['evidence'].get('rows',[])]
        accounting=['|'.join(fields[i] for i in (0,1,8,3)) for fields in (line.split('|') for line in raw)]
        job=pending_submission(ack['evidence']['body'],accounting)
        add('pending_srun_cancelled','submitted_job_set',[job],[ref(ack),ref(sched[job])],calls['pending'],'submitted_job_set')
        actor=next(r for r in ledger if r['source']=='operator-process')
        ar=actor['evidence'];j=ar['job']
        grant=starts[calls['foreign-window']];ret=returns[calls['foreign-window']]
        if ar['uid']!=39200065 or ar['exit_code'] or not grant['evidence']['boot_ns']<=ar['return_boot_ns']<=ret['evidence']['boot_ns']:
            raise ValueError('foreign submission outside window')
        add('foreign_submitter','allocation_creator',None,[ref(actor),ref(sched[j]),ref(grant),ref(ret)],j,'allocation')
    else:raise ValueError(window)
    return facts,queries


def publish(window, plan_path, directory):
    from ledger import read_sealed
    from suite import window_scope

    plan = json.loads(plan_path.read_bytes())
    if not plan['label'].endswith('-' + window.lower()):
        raise ValueError('operator plan belongs to another window')
    ledger = read_sealed(directory / 'suite-ledger.jsonl',
                         (directory / 'suite-ledger.sha256').read_text().strip())
    try:
        facts, queries = a_facts(plan, ledger) if window == 'A' else remaining_facts(window, plan, ledger)
    except (KeyError, StopIteration) as error:
        raise ValueError(f'missing actor or accounting evidence for window {window}: {error}') from error
    required = {r['pattern']+'/'+r['unit'] for r in window_scope(window)}
    if facts.keys() != required or queries.keys() != required:
        raise ValueError(f'incomplete operator facts or public query coordinates for window {window}')
    for name, payload in [('queries', queries), ('truth', facts)]:
        with (directory / (name + '.json')).open('x') as out:
            json.dump(payload, out, sort_keys=True, indent=2)


if __name__ == '__main__':
    import argparse
    from pathlib import Path
    parser = argparse.ArgumentParser()
    parser.add_argument('window', choices=list('ABCDEG'))
    parser.add_argument('plan', type=Path)
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    publish(args.window, args.plan, args.directory)
