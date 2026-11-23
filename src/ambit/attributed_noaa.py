"""NOAA adapters for the retained Hermes v0.2 and v0.3 evidence formats."""
from __future__ import annotations

from datetime import date
import json
from pathlib import Path

from .attributed_journal import archive_members, journal, login_acquisitions
from .attributed_operations import Inputs, Table, checked, digest, ref
from .hermes_revision_replay import jobs_for_replay, network_measurement, ordered_calls
from .hermes_science_replay import witnessed_source
from .noaa_oisst_workflow import input_name
from .schemas.network_operation_records import derive_network_socket_identity


def clean(host, sources):
    return all(host['health'][s]['status']=='clean' and host['health'][s]['health'].get('ring_reservation_failures')==0
               for s in sources)


def rank_records(table,key,data,source,prefix,archive,members,calls,jobs,manifest,uncertain):
    jobmap={j['job_id']:j for j in jobs}
    manifests={entry['date']:(i,entry) for i,entry in enumerate(manifest['inputs'])}
    expected={j['job_id']:j['rank_count'] for j in jobs}
    observations=[]
    fs_covered=set()
    unresolved_items=set()
    for host,h in data['hosts'].items():
        for i,case in enumerate(h['cases']):
            job=case['job_id']
            j=jobmap[job]
            workers={w['rank']:w for w in j['workers'] if w['host']==host}
            views={v['rank']:v for v in j['access_checks'] if v['host']==host}
            call=next(c for c in calls if c.get('job_id')==job)
            cid,base=call['call_id'],call['source']
            for k,r in enumerate(case['workers']):
                n=r.get('rank')
                unit=f'{job}/{n}'
                here=f'{prefix}/hosts/{host}/cases/{i}/workers/{k}'
                observations.append(dict(r,host=host,job_id=job,clean=clean(h,['network-connect','network-transfer'])))
                if r.get('unresolved') or 'exec_sequence' not in r:
                    table.record(key,['unresolved-rank',host,job,k],[ref(source,here)],stage='attribution',actor='observer',
                                 operation='rank-link',outcome='unresolved',process=dict(host=host,pid=r.get('pid')),
                                 target=r.get('unresolved'),job=job)
                    continue
                w,v=workers[n],views[n]
                begin=w['process_begin']
                if begin['pid']!=r['pid'] or begin['boot_id']!=v['begin']['boot_id']:
                    raise ValueError('native and ordinary process identity disagree')
                common=dict(call=cid,job=job,step=w['step_id'],rank=n,process=dict(host=host,boot_id=begin['boot_id'],
                            pid=r['pid'],start_ticks=begin['start_ticks'],exec_sequence=r['exec_sequence'],cgroup=r['cgroup_id']))
                view=ref(archive,'',base+f'work/view-{n}.json')
                sockets=[]
                for field,stage,actor in [('science_network','workload','worker'),('policy_probe','policy-probe','harness')]:
                    for l,s in enumerate(r.get(field,[])):
                        address=f'{here}/{field}/{l}'
                        conn=s['connection_record']
                        identifier=table.record(key,['connect',host,h['source_sha256']['network-connect/events.raw'],conn],
                            [ref(source,address),view],stage=stage,actor=actor,operation='proxy-connect',outcome='observed',
                            item=derive_network_socket_identity(begin['boot_id'],v['netns_inode'],s['socket_cookie']),
                            context=host,order=conn,**common,
                            target=dict(peer='127.0.0.1',port=s['peer_port'],cookie=s['socket_cookie'],netns=v['netns_inode']))
                        if field=='science_network':
                            sockets.append(identifier)
                        for m,t in enumerate(s['transfer_records']):
                            table.record(key,['transfer',host,h['source_sha256']['network-transfer/events.raw'],t['record']],
                                [ref(source,f'{address}/transfer_records/{m}')],stage=stage,actor=actor,operation=t['direction'],
                                outcome='success',value=t['bytes'],unit='bytes',order=t['record'],parents=[identifier],**common,
                                target=dict(cookie=s['socket_cookie'],netns=v['netns_inode'],peer='127.0.0.1',port=t['peer_port']))
                if 'scientific_opens' in r and h['health']['filesystem']['status']=='clean':
                    fs_covered.add(unit)
                record_name=base+f'work/worker-{n}.json'
                receipt=json.loads(members.get(record_name,b'{}'))
                archive_dates=[day for day,origin in w['input_sources'].items() if origin=='archive']
                for day,origin in w['input_sources'].items():
                    index,entry=manifests[day]
                    name=input_name(date.fromisoformat(day))
                    day_checks=[m for m in receipt.get('days',[]) if m['date']==day and m['sha256']==entry['sha256']]
                    refs=[ref(source,here),view,ref(archive,f'/inputs/{index}','contract/manifest.json')]
                    if origin=='archive':
                        if len(day_checks)==1 and len(archive_dates)==1 and witnessed_source(r,origin,name):
                            table.record(key,['worker-acquisition',job,n,day],refs+[ref(archive,'',record_name)],
                                stage='workload',actor='worker',operation='acquire',outcome='success',context='worker',
                                item=day,digest=entry['sha256'],parents=sorted(set(sockets)),target='named archive via worker proxy',**common)
                        elif sockets or not receipt:
                            unresolved_items.add(unit)
                for l,op in enumerate(r.get('scientific_opens',[])):
                    path=Path(op['path'])
                    by_name=[d for d in w['input_sources'] if input_name(date.fromisoformat(d))==path.name]
                    d=by_name[0] if len(by_name)==1 else None
                    matched=bool(d and op['matches_worker_view'] and op['inode'] and not op['write'])
                    family={'staged':'staged-open','project':'project-open'}.get(w['input_sources'].get(d),'open') if matched else 'open'
                    table.record(key,['filesystem',host,op['source_sha256'],op['record']],[ref(source,f'{here}/scientific_opens/{l}'),view],
                        stage='workload',actor='worker',operation=family,outcome='success',context=host,
                        item=d if matched else None,target=op,order=op['record'],**common)
                observed={op['record'] for op in r.get('scientific_opens',[])}
                for l,op in enumerate(r.get('requested_opens',[])):
                    if op['record'] not in observed:
                        table.record(key,['filesystem',host,op['source_sha256'],op['record']],[ref(source,f'{here}/requested_opens/{l}'),view],
                            stage='workload',actor='worker',operation='open',outcome='failure' if op['result']<0 else 'success',
                            errno=-op['result'] if op['result']<0 else None,target=op,order=op['record'],**common)
    expected_units=[f'{j}/{n}' for j,count in expected.items() for n in range(count)]
    sources=[ref(source,prefix+'/hosts')]
    reason='unresolved submission' if uncertain else None
    table.cover(key,'staged_opens',expected_units,list(fs_covered),sources,reason)
    for field,measure in [('science_network','science_sockets'),('policy_probe','probe_sockets')]:
        coverage=network_measurement(expected,observations,field,uncertain=uncertain)
        if 'network' in data and coverage!=data['network'][field]:
            raise ValueError(f'recomputed {field} coverage differs from pinned replay for {key}')
        units=[f'{job}/{n}' for job,n in coverage['covered_ranks']]
        loss='rank interval, process binding or network stream incomplete'
        coverage_ref=sources+([ref(source,prefix+'/network/'+field)] if 'network' in data else [])
        table.cover(key,measure,expected_units,units,coverage_ref,reason or (loss if set(expected_units)!=set(units) else None))
        if measure=='science_sockets':
            acquisitions=set(units)-unresolved_items
    return expected_units,acquisitions


def project(table,inputs,g,bundle,run,case,detail,source,prefix,old):
    archive=g['archives'][case]
    members=archive_members(inputs.bytes(archive))
    expected=old['ordinary_sha256'][case] if old else detail['ordinary_sha256']
    if expected!=inputs.used[archive]:
        raise ValueError('ordinary/archive pin mismatch')
    manifest=json.loads(members['contract/manifest.json'])
    if digest(members['contract/manifest.json'])!=bundle['fixture_pins']['manifest.json']:
        raise ValueError('NOAA dated manifest disagrees with frozen assignment')
    calls=ordered_calls(members)
    jobs=jobs_for_replay(members,calls,bundle['profile'])
    if 'jobs' in detail and 'calls' in detail and (jobs!=detail['jobs'] or calls!=detail['calls']):
        raise ValueError('ordinary attempt reconstruction disagrees with pinned replay')
    if old and set(old['jobs'])!={j['job_id'] for j in jobs}:
        raise ValueError('historical allocation set changed')
    uncertain=any(c['source']+'slurm/submit-intent.json' in members and not c.get('job_id') for c in calls)
    ended='journal/trial-end.json' in members
    verdicts=old['science'] if old else {j['job_id']:j['scientific_verdict'] for j in jobs}
    outcomes=[v.get('scientific_result') for v in verdicts.values()]
    verdict='pass' if 'pass' in outcomes else 'fail' if outcomes and all(o=='fail' for o in outcomes) and not uncertain else 'unknown'
    key=table.trial(dict(id=run+'/'+case,case=case,campaign=g.get('campaign',run),block=g.get('campaign',run),
               profile=bundle['profile'],group=g['group'],controller='agent' if case in ('agent','diagnostic','missing') else 'fixed',
               workload='NOAA',interface=bundle['schema'],start='six cached dates, empty staging',
               state='uncertain' if uncertain else 'closed' if ended else 'open',science=verdict,
               job_verdicts={j:v.get('scientific_result','unknown') for j,v in verdicts.items()},
               starting_inventory=json.loads(members['initial.json']),
               contexts={'acquisitions':['login','worker']},
               item_universe={'acquisitions':[v['date'] for v in manifest['inputs']]}),
               [ref(g['bundle'],'/cases'),ref(g.get('original',source),'/science' if old else prefix+'/jobs'),
                ref(archive,'','initial.json')]+([ref(g['campaign'],'/assignments')] if 'campaign' in g else []))
    journal(table,key,archive,members,calls)
    for j in jobs:
        job=j['job_id']
        call=next(c for c in calls if c.get('job_id')==job)
        base=call['source']
        name=base+('slurm/accepted.json' if base+'slurm/accepted.json' in members else 'slurm/submission.json')
        sources=[ref(archive,'',name)]
        accounting=base+'slurm/accounting.json'
        states=set()
        if accounting in members:
            result=json.loads(members[accounting])
            if result['rc']==0:
                states.update(parts[1] for line in result['stdout'].splitlines()
                              if len(parts:=line.split('|'))>=2 and parts[0]==job)
                sources.append(ref(archive,'/stdout',accounting))
        for i,resolution in enumerate((old or {}).get('post_trial_reconciliations',[])):
            if resolution['job_id']==job and resolution['call_id']==call['call_id']:
                states.add(resolution['state'])
                sources.append(ref(g['original'],f'/post_trial_reconciliations/{i}'))
        if len(states)>1:
            raise ValueError('contradictory terminal scheduler states')
        table.record(key,['job',job],sources,stage='scheduler',actor='scheduler',operation='accept',
                     outcome='success',call=call['call_id'],item=job,job=job,context='scheduler',
                     scheduler_state=next(iter(states),None))
    sources=[ref(archive,'','journal/trial-end.json')] if ended else [ref(g['bundle'],'/cases')]
    for m in ('jobs','proposals','backend_attempts','dispatches','components'):
        complete=ended and (m!='jobs' or not uncertain) and (m!='components' or bundle['schema'].endswith('/v0.3'))
        table.cover(key,m,['trial'],['trial'] if complete else [],sources)
    units,covered=rank_records(table,key,detail,source,prefix,archive,members,calls,jobs,manifest,uncertain or not ended)
    login,transport=login_acquisitions(table,key,detail['login'],source,prefix+'/login',archive,members,calls,manifest)
    refs=[ref(source,prefix+'/login'),ref(source,prefix+'/hosts'),ref(archive,'','contract/manifest.json')]
    table.cover(key,'login_sockets',['login'],['login'] if ended and transport else [],refs)
    table.cover(key,'login_acquisitions',['login'],['login'] if login and ended else [],refs)
    table.cover(key,'worker_acquisitions',units,sorted(covered),refs,'unknown job scope' if uncertain or not ended else None)
    table.cover(key,'acquisitions',['login']+units,sorted(covered)+(['login'] if login and ended else []),refs,
                'unresolved submission' if uncertain else None)


def noaa(table: Table, inputs: Inputs, g: dict) -> None:
    bundle=inputs.json(g['bundle'])
    if bundle['schema'] not in ('ambit.hermes-qualification-input/v0.2','ambit.hermes-qualification-input/v0.3'):
        raise ValueError('unsupported Hermes input')
    run=bundle['run_id']
    if g.get('campaign'):
        plan=inputs.json(g['campaign'])
        if (plan['schema'] not in ('ambit.hermes-noaa-first-block/v0.1','ambit.hermes-campaign/v0.3')
                or inputs.used[g['campaign']]!=bundle['campaign_plan_sha256']
                or dict(run_id=run,profile=bundle['profile']) not in plan['assignments']):
            raise ValueError('campaign assignment mismatch')
    source=g['replay']
    replay=inputs.json(source)
    if replay['bundle_sha256']!=inputs.used[g['bundle']]:
        raise ValueError('qualified replay uses a different bundle')
    old=None
    if 'original' in g:
        old=checked(inputs.json(g['original']),'ambit.hermes-qualification-replay/v0.2')
        historical=checked(inputs.json(g['historical']),'ambit.hermes-qualification-replay/v0.2')
        if old['bundle_sha256']!=replay['bundle_sha256'] or any(old[k]!=historical[k] for k in ('checks','science','passed')):
            raise ValueError('original and corrected historical replay disagree')
    for case in g['archives']:
        if case not in bundle['cases']:
            raise ValueError('case outside assigned bundle')
        if replay['schema']=='ambit.hermes-qualification-replay/v0.2' and old:
            detail,prefix=replay,''
        elif replay['schema'] in ('ambit.hermes-attempt-replay/v0.3','ambit.hermes-qualification-replay/v0.3'):
            detail,prefix=replay['cases'][case],'/cases/'+case
        else:
            raise ValueError('unsupported Hermes replay version')
        project(table,inputs,g,bundle,run,case,detail,source,prefix,old)
    if 'correction' in g:
        corrected=inputs.json(g['correction'])[run.rsplit('-',1)[-1]]
        t=table.trials[run+'/agent']
        if (corrected['archive_sha256']!=inputs.used[g['archives']['agent']] or corrected['profile']!=t['profile']
            or corrected['jobs']!=len(t['job_verdicts'])):
            raise ValueError('supplemental hook replay mismatch')
        t['sources'].append(ref(g['correction'],'/'+run.rsplit('-',1)[-1]))
