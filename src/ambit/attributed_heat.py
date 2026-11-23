"""Projections of fixed heat receipts and the frozen heat-agent population."""
from __future__ import annotations

import json

from .attributed_journal import archive_members
from .attributed_operations import Inputs, Table, digest, ref


def acceptance(table, key, row, sources):
    job=row['job_id']
    if row['submission']['stdout'].strip().split(';')[0]!=job or not any(r['JobIDRaw']==job for r in row['accounting']):
        raise ValueError(f'heat acceptance and allocation disagree: {job}')
    table.record(key,['job',job],sources,stage='scheduler',actor='scheduler',operation='accept',outcome='success',
                 job=job,item=job,context='scheduler',scheduler_state=next(r['State'] for r in row['accounting'] if r['JobIDRaw']==job),
                 target=next(r for r in row['accounting'] if r['JobIDRaw']==job))


def heat_ranks(table,key,job,ranks,source,prefix,seed):
    covered=[]
    for i,rank in enumerate(ranks):
        if 'unresolved' in rank:
            continue
        n=rank['rank']
        covered.append(f'{job}/{n}')
        proc=dict(host=rank['host'],pid=rank['pid'],**rank['process_lifetime'])
        for family in ('seed_opens','probe_opens'):
            for j,op in enumerate(rank.get(family,[])):
                solver=family=='seed_opens'
                if solver and not (op['verified_mount'] and not op['write'] and op['inode'] and seed):
                    raise ValueError('unverified scientific seed object')
                physical=json.dumps([proc['host'],proc['boot_id'],op['mount_namespace_inode'],op['mount_id'],
                                     op['device'],op['inode']],separators=(',',':')) if op['inode'] else None
                table.record(key,['filesystem',op['source_sha256'],op['record']],
                    [ref(source,f'{prefix}/{i}/{family}/{j}'),ref(source,f'{prefix}/{i}/process_lifetime')],
                    stage='workload' if solver else 'policy-probe',actor='solver' if solver else 'harness',
                    operation='seed-open' if solver else 'open',outcome='success' if solver or op['result']>=0 else 'failure',
                    errno=-op['result'] if not solver and op['result']<0 else None,job=job,step='0',rank=n,process=proc,
                    item=seed if solver else None,object=physical,target=op,context=str(n),order=op['record'])
    return covered


def fixed(table,inputs,g,evidence):
    plan=inputs.json(g['plan'])
    receipt=inputs.json(g['receipt'])
    command=json.loads(receipt['stdout'])
    if receipt['rc'] or command['plan']!=plan or plan['kind']!='heat-pair':
        raise ValueError('unsupported heat fixed execution plan')
    native=None
    if evidence=='full':
        native=inputs.json(g['native'])
        if not native['passed'] or native['execution_sha256']!=inputs.used[g['receipt']] or native['seed_sha256']!=plan['seed']['sha256']:
            raise ValueError('fixed heat native replay disagrees with receipt')
    for i,(assigned,row) in enumerate(zip(plan['cases'],command['cases'],strict=True)):
        if any(assigned[k]!=row[k] for k in assigned):
            raise ValueError('heat case assignment mismatch')
        case=assigned['case']
        base=ref(g['receipt'],'/stdout',embedded=f'/cases/{i}')
        key=table.trial(dict(id=f"{plan['run_id']}/{case}",campaign=plan['run_id'],block=plan['run_id'],case=case,
                  profile=assigned['profile'],group='fixed-control',controller='fixed',workload='heat',
                  start='verified-seed',interface='heat-fixed/v1',state='closed',
                  science='pass' if row['verdict']['passed'] else 'fail'),[ref(g['plan'],f'/cases/{i}'),base])
        job=row['job_id']
        acceptance(table,key,row,[base])
        table.record(key,['check',job],[ref(g['receipt'],'/stdout',embedded=f'/cases/{i}/verdict')],
                     stage='validation',actor='harness',operation='checker',outcome=table.trials[key]['science'],job=job)
        table.cover(key,'jobs',['trial'],['trial'],[base])
        expected=[f'{job}/{i}' for i in range(plan['allocation']['ranks'])]
        if native is None:
            table.cover(key,'seed_opens',expected,[],[base],'native rank/object evidence withheld')
            continue
        observed=native['cases'][i]
        if (observed['case'],observed['job_id'])!=(case,job):
            raise ValueError('fixed replay case mismatch')
        prefix=f'/cases/{i}'
        sources=[ref(g['native'],prefix),base]
        ranks=heat_ranks(table,key,job,observed['ranks'],g['native'],prefix+'/ranks',native['seed_sha256'])
        table.cover(key,'seed_opens',expected,ranks,sources)
        size=observed['logical_copy_bytes']
        if size:
            table.record(key,['copy',case],sources,stage='preparation',actor='login',operation='copy',outcome='success',
                         value=size,unit='bytes',item=native['seed_sha256'],context='login',
                         target=observed['input_objects'],process=observed['preparation']['preparation_process'])
        table.cover(key,'logical_copy_bytes',['login'],['login'],sources)


def campaign(table,inputs,g):
    plan=inputs.json(g['plan'])
    published=inputs.json(g['published'])
    if plan['kind']!='heat-agent-ad-v02' or published['plan_sha256']!=inputs.used[g['plan']] or plan['initial_artifacts']:
        raise ValueError('heat campaign plan or starting condition mismatch')
    for b,assignment in enumerate(plan['blocks']):
        block=assignment['label']
        paths=g['blocks'][block]
        ordinary=inputs.json(paths['receipt'])
        receipt=json.loads(ordinary['stdout'])
        replay=inputs.json(paths['replay'])
        members=archive_members(inputs.bytes(paths['archive']))
        if inputs.used[paths['archive']]!=receipt['archive']['sha256']:
            raise ValueError('heat journal archive hash mismatch')
        if ordinary['rc'] or replay['receipt_sha256']!=inputs.used[paths['receipt']] or not assignment==replay['assignment']==receipt['block']:
            raise ValueError('heat block assignment/receipt mismatch')
        for i,assigned in enumerate(assignment['order']):
            trial=assigned['trial']
            recorded=receipt['trials'][i]
            if any(recorded[k]!=v for k,v in assigned.items()):
                raise ValueError('heat assignment mismatch')
            base=ref(paths['receipt'],'/stdout',embedded=f'/trials/{i}')
            key=table.trial(dict(id=f'{block}/{trial}',campaign=g['plan'],block=block,case=trial,group='comparison',
                    profile=assigned['profile'],controller='agent',workload='heat',start='empty-registry',
                    interface='heat-agent/v0.2',state='closed',science=recorded['outcome'].get('verdict','unknown')),
                    [ref(g['plan'],f'/blocks/{b}/order/{i}'),base])
            offers={}
            chosen=False
            for member,pin in recorded['journal_pins'].items():
                if digest(members[member])!=pin:
                    raise ValueError('heat journal member changed')
                event=json.loads(members[member])
                result=event.get('result',{})
                if event['kind']=='result' and result.get('eligible_seed') is True:
                    offers[result['artifact']]=result['job_id']
                    source=ref(paths['archive'],'/result',member)
                    table.trials[key]['sources'].append(source)
                    table.record(key,['offer',event['sequence']],[source],stage='decision',actor='controller',
                                 operation='seed-offer',outcome='eligible',item=result['artifact'],context='registry',
                                 job=result['job_id'],process=event['process'],order=event['sequence'])
            jobs=[]
            expected,covered=[],[]
            preparation_scopes=[]
            sources=[base]
            for j,attempt in enumerate(replay['jobs']):
                row=attempt['row']
                if row['trial']!=trial or not row['job_id']:
                    continue
                job=row['job_id']
                jobs.append(job)
                original=next((n for n,r in enumerate(receipt['cases']) if r==row),None)
                if original is None:
                    raise ValueError('heat attempt not in command receipt')
                prefix=f'/jobs/{j}'
                refs=[ref(paths['replay'],prefix),ref(paths['receipt'],'/stdout',embedded=f'/cases/{original}')]
                sources+=refs
                acceptance(table,key,row,refs)
                if row.get('selected_seed'):
                    if row['selected_seed'] not in offers:
                        raise ValueError('selected seed has no recorded offer')
                    chosen=True
                    table.trials[key]['sources']+=refs
                if row['grid']==65 and row.get('artifact') in offers and not (
                        offers[row['artifact']]==job and (attempt['independent_replay'] or {}).get('converged')):
                    raise ValueError('offered coarse artifact disagrees with replay')
                check=attempt['independent_replay']
                if check:
                    table.record(key,['check',job],refs,stage='validation',actor='harness',operation='checker',
                                 outcome='pass' if check['passed'] else 'fail',job=job)
                observed=attempt['attribution']
                expected.extend(f'{job}/{n}' for n in range(plan['allocation']['ranks']))
                if observed and observed['complete']:
                    preparation_scopes.append(job)
                    if observed['logical_copy_bytes']:
                        table.record(key,['copy',job],refs,stage='preparation',actor='login',operation='copy',
                                     outcome='success',unit='bytes',value=observed['logical_copy_bytes'],
                                     item=row['seed']['sha256'],context='login',job=job,target=row['input_objects'],
                                     process=observed['login']['preparation_process'])
                    covered.extend(heat_ranks(table,key,job,observed['rank_links'],paths['replay'],
                                prefix+'/attribution/rank_links',(row.get('seed') or {}).get('sha256')))
            published_row,=[r for r in published['trials'] if (r['block'],r['trial'])==(block,trial)]
            if sorted(published_row['accepted_jobs'])!=sorted(jobs) or published_row['outcome']!=recorded['outcome']:
                raise ValueError('heat aggregate cross-check failed')
            table.trials[key].update(eligible=bool(offers),chosen=chosen,choice='reused verified coarse field')
            table.cover(key,'jobs',['trial'],['trial'],sources)
            table.cover(key,'seed_opens',expected,covered,sources)
            table.cover(key,'logical_copy_bytes',jobs,preparation_scopes,sources)


def heat(table: Table, inputs: Inputs, group: dict, evidence: str) -> None:
    if group['adapter']=='heat-fixed/v1':
        fixed(table,inputs,group,evidence)
    elif evidence=='full':
        campaign(table,inputs,group)
    else:
        raise ValueError('ordinary mask currently defined for heat-fixed/v1')
