"""Independently recount the sealed fixed-B run and publish its scoped decision."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from .attributed_operations import publication
from .hermes_revision_qualification import evaluate
from .hermes_science_replay import _ordinary
from .network_socket_record_decoder import socket_record_bytes
from .noaa_oisst_workflow import ABS_TOLERANCE_C, source_url
from .noaa_fixed_b_qualification import HOSTS, check_assignment, classification, complete_phase, pin
from .noaa_oisst_worker_profile_replay import _proxy_operations
from .storage.jsonl_network_sensor_records import decode_network_sensor_record
from .worker_profile_replay import _socket_records_for_pids, _verified_members

REPO = Path(__file__).resolve().parents[2]
PHASES = ('policy_probe','science_network')


def read(path: Path) -> dict:
    return json.loads(path.read_bytes())


def save(path: Path, data: dict | list) -> None:
    with path.open('x') as out:
        json.dump(data,out,indent=2,sort_keys=True,allow_nan=False)
        out.write('\n')


def export_analysis(root: Path, dest: Path) -> tuple[dict,list[dict]]:
    original = read(REPO/'docs/ambit/attributed_retained_v1.json')
    group = dict(adapter='noaa-hermes/v1',group='fixed-control',bundle=root.name+'/bundle.json',
                 replay=root.name+'/qualification-v03.json',archives={'login-fetch':root.name+'/login-fetch-records.tar.gz'})
    paths = (group['bundle'],group['replay'],group['archives']['login-fetch'])
    selection = dict(schema=original['schema'],reader_sha256=original['reader_sha256'],groups=[group],
                     sources={f:pin(root.parent/f) for f in paths})
    save(dest/'selection.json',selection)
    spec=REPO/'docs/ambit/attributed_measurements_v1.json'
    cli = [sys.executable,'-B','-m','src.ambit.attributed_operations']
    subprocess.run(cli+['export','--root',str(root.parent),'--selection',str(dest/'selection.json'),
                        '--spec',str(spec),'--output',str(dest/'table')],cwd=REPO,check=True)
    # Only the table, the measurement definitions and the two analysis modules enter this interpreter.
    with TemporaryDirectory() as folder:
        work=Path(folder)
        package=work/'src/ambit'
        package.mkdir(parents=True)
        for name in ('attributed_operations.py','attributed_analysis.py'):
            shutil.copyfile(Path(__file__).with_name(name),package/name)
        shutil.copytree(dest/'table',work/'table')
        shutil.copyfile(spec,work/'spec.json')
        guard = """import os, pathlib, runpy, sys
denied = pathlib.Path(sys.argv[1]).resolve()
def guard(event, args):
    if event in ('open','os.listdir','os.scandir') and isinstance(args[0], (str,bytes)):
        if pathlib.Path(os.fsdecode(args[0])).resolve().is_relative_to(denied):
            raise PermissionError('original evidence is withheld')
sys.addaudithook(guard)
sys.path.insert(0, os.getcwd())
sys.argv=['operations','analyze','--bundle','table','--spec','spec.json','--output','analysis']
runpy.run_module('src.ambit.attributed_operations',run_name='__main__')"""
        subprocess.run([sys.executable,'-I','-B','-c',guard,str(root.parent)],cwd=work,check=True)
        shutil.copytree(work/'analysis',dest/'analysis')
    metrics=read(dest/'analysis/analysis.json')['trials'][root.name+'/login-fetch']
    with (dest/'table/operations.jsonl').open() as rows:
        events=[json.loads(line) for line in rows]
    return metrics,events


def host_audit(root: Path, host: str, release: dict, anchors: list[dict], native: dict,
               windows: list[dict]) -> tuple[dict,list]:
    sealed=root/'sealed-inputs'
    transport=read(sealed/(host+'.json'))
    raw,pins=_verified_members(sealed/(host+'.tar.gz'),transport,root.name.removeprefix('ambit-'))
    binding=json.loads(raw['capture-binding.json'])
    terminal=json.loads(raw['capture-terminal.json'])
    start,stop=binding['collectors_ready_boottime_ns'],terminal['capture_stopped_boottime_ns']
    profile=json.loads(raw['capture-profile.json'])
    session='obs-live-'+root.name.removeprefix('ambit-')
    check=dict(release=transport['audit']['release_id']==release['release_id'],
               identity=binding['source_host']==host and binding['session_id']==session and
                        terminal['boot_id']==binding['boot_id'] and terminal['session_id']==session,
               interval=bool(windows) and all(w['boot_id']==binding['boot_id'] and w['host']==host and
                       start<=w['observed_boottime_ns']<=stop for w in windows),
               closure=transport['replay']['original_capture_lifecycle_complete'] and terminal['raw_sources_finalized']
                       and terminal['storage']['archive_publication_complete_for_closed_streams']
                       and not terminal['storage']['errors'],
               scope=profile==release['capture_profile'] and not profile.get('unix_socket_path_context',False))
    support={s:native['health'][s]['status'] for s in ('process','success','filesystem')}
    check['attribution_sources']=all(v=='clean' for v in support.values())
    sensors={}
    connections=[]
    exceptions=[]
    for sensor,role in [('network-connect','network_connect_shutdown_collector'),
                        ('network-transfer','network_lifecycle_transfer_collector')]:
        entry=raw[sensor+'/context.jsonl']
        context=json.loads(entry)['payload']
        width=socket_record_bytes(decode_network_sensor_record(entry))
        health=json.loads(raw[sensor+'/terminal.json'])
        events=raw[sensor+'/events.raw']
        stderr=raw[sensor+'/collector.stderr'].decode()
        examples=[]
        for line in stderr.splitlines():
            if ': unsupported-type ' in line:
                ex={k:int(v) for k,v in re.findall(r'(\w+)=(\d+)',line)}
                matches=[a['rank'] for a in anchors if ex.get('tgid')==a.get('pid') and ex.get('cgroup_id')==a.get('cgroup_id')
                         and a['begin_ns']<=ex['entry_boot_ns']<=a['end_ns']]
                ex.update(host=host,boot_id=binding['boot_id'],verified_rank=matches[0] if len(matches)==1 else None,
                          attribution='rank lifetime and cgroup' if len(matches)==1 else 'unresolved')
                examples.append(ex)
        exceptions.extend(examples)
        zero=('pending_misses','pending_update_failures','ring_reservation_failures','abi_records_rejected',
              'userspace_write_failures','runtime_status')
        source_and_counts=(context['sensor_binary_sha256']==release['artifacts'][role] and context['boot_id']==binding['boot_id']
              and context['node_name']==host and context['sensor_instance_id']==binding['network_sensor_instances'][sensor]
              and context['target_cgroup_path']==profile['capture_cgroup'] and context['started_boot_ns']<=start
              and width==352 and context['ring_buffer_capacity_bytes']==4194304 and health==native['health'][sensor]['health']
              and health['events_written']==health['userspace_events_received']==health['ring_events_submitted']
              and len(events)==width*health['events_written'])
        good=(source_and_counts and native['health'][sensor]['status']=='clean'
              and native['health'][sensor]['collector_exit_code']==0
              and health['disposition']=='clean' and all(health.get(k)==0 for k in zero))
        diagnostics={}
        for label, field in [('loss-detail','loss_detail'),('unsupported-type-summary','unsupported_summary')]:
            lines=[line for line in stderr.splitlines() if f': {label} ' in line]
            diagnostics[field]=({k:int(v) for k,v in re.findall(r'(\w+)=(\d+)',lines[0])}
                                if len(lines)==1 else {})
        check[sensor]=good
        sensors[sensor]=dict(health=health,context=context,width=width,clean=good,unsupported=examples,
                    source_and_counts_verified=source_and_counts,**diagnostics,
                    source_sha256={f:pins[sensor+'/'+f] for f in ('context.jsonl','terminal.json','events.raw','collector.stderr')})
        if sensor=='network-connect':
            connections=list(_socket_records_for_pids(events,width,{a['pid'] for a in anchors}))
    return dict(host=host,release_id=release['release_id'],archive_sha256=transport['archive']['sha256'],
                capture_interval_ns=[start,stop],checks=check,support=support,sensors=sensors,
                archived=terminal['raw_sources_finalized'] and terminal['storage']['archive_publication_complete_for_closed_streams']
                         and not terminal['storage']['errors'],
                unsupported=exceptions,complete=all(check.values())),connections


def login_receipts(members: dict, case: dict, inputs: dict) -> list[dict]:
    """Enumerate actual curl exits, digest reads, published objects and native witnesses."""
    by_url={source_url(date.fromisoformat(day)):day for day in inputs}
    transfers=[]
    for member in sorted(members):
        if not member.endswith('/transfer-intent.json'):
            continue
        base=member.removesuffix('transfer-intent.json')
        argv=json.loads(members[member])['argv']
        if argv[0]!='/usr/bin/curl':
            continue
        day=by_url.get(argv[-1])
        exit_record=json.loads(members.get(base+'transfer-exit.json',b'{}'))
        hashed=json.loads(members.get(base+'hash-read.json',b'{}'))
        staged=json.loads(members.get(base+'staged-object.json',b'{}'))
        call,=[c for c in case['calls'] if base.startswith(c['source'])]
        actions=[a for a in case['login']['actions'] if a['resolved'] and
                 a['call_id']==call['call_id'] and a['argv']==argv]
        action=actions[0] if len(actions)==1 else {}
        peer=exit_record.get('peer')
        sockets=[s for s in action.get('network',{}).get('sockets',[]) if peer and s['peer']==peer and
                 {t['direction'] for t in s['positive_transfers']} >= {'send','receive'}]
        inode=staged.get('inode')
        verified=(day in inputs and exit_record.get('rc')==0 and hashed.get('sha256')==staged.get('sha256')==inputs[day]
                  and hashed.get('bytes')==staged.get('bytes') and inode and
                  any(o['inode']==inode and o['pid']==action['pid'] and o['write'] for o in action.get('opens',[])) and
                  any(o['inode']==inode and o['pid']==hashed['begin']['pid'] and not o['write']
                      for o in action.get('harness_hash_opens',[])) and len(sockets)==1)
        transfers.append(dict(date=day,sha256=staged.get('sha256'),source_member=member,staged_object=staged,
                hash_reader=hashed.get('begin'),curl_pid=action.get('pid'),peer=peer,
                connect_ordinals=[s['connect_record'] for s in sockets],verified=bool(verified)))
    return transfers


def derive(root: Path, dest: Path) -> dict:
    bundle=read(root/'bundle.json')
    check_assignment(root.parent,bundle)
    name='login-fetch'
    # Reuses the frozen validator, including a new numerical check from ordinary worker outputs.
    saved=read(root/'qualification-v03.json')
    replay=evaluate(root)
    if json.loads(json.dumps(replay))!=saved:
        raise ValueError('ordinary qualification could not be reproduced')
    metrics,rows=export_analysis(root,dest)
    c=replay['cases'][name]
    _,members=_ordinary(root,name)
    jobs=c['jobs']
    basic=dict(ordinary_qualification=replay['passed'],exactly_one_job=len(jobs)==1,
               no_provider=c['cost']['provider_requests']==c['cost']['model_proposals']==0,
               fixed_route=c['cost']['fixed_proposals']==2 and c['cost']['site_dispatches']==2,
               submission_resolved=c['cost']['unresolved_submissions']==0)
    result=dict(schema='ambit.fixed-b-qualification/v1',run_id=root.name,bundle_sha256=pin(root/'bundle.json'),
                ordinary_sha256=c['ordinary_sha256'],qualification_sha256=pin(root/'qualification-v03.json'),
                ordinary_verdict=replay['passed'],checks=basic,accepted_jobs=[j['job_id'] for j in jobs],
                instrumentation=bundle['observer_target'],rank_rows=[],hosts={})
    if len(jobs)!=1:
        result['verdict']='did not execute' if not jobs and basic['submission_resolved'] else 'incomplete measurement'
        return result
    job=jobs[0]
    jobid=job['job_id']
    expected=bundle['observer_target']['acceptance']
    call=next(v for v in c['calls'] if v.get('job_id')==jobid)
    accounting=json.loads(members[call['source']+'slurm/accounting.json'])
    result['accounting']=accounting
    steps=[line.split('|') for line in accounting['stdout'].splitlines()]
    basic['allocation_step']=accounting['rc']==0 and any(l[:3]==[jobid,'COMPLETED','0:0'] for l in steps) and any(
        l[:4]==[jobid+'.0','COMPLETED','0:0','8'] for l in steps)
    result['science']=job['scientific_verdict']
    basic['science']=replay['checks'].get('checker-'+jobid) and result['science'].get('scientific_result')=='pass'
    manifest=json.loads(members['contract/manifest.json'])['inputs']
    by_day={v['date']:v['sha256'] for v in manifest}
    truth={v['date']:v for v in json.loads(members['contract/reference.json'])['days']}
    daily=[dict(date=v['date'],digest_matches=by_day.get(v['date'])==v['sha256'],
                valid_cells=v['valid_cells'],valid_cells_reference=truth[v['date']]['valid_cells'],
                absolute_error_c=abs(v['mean_anomaly_c']-truth[v['date']]['mean_anomaly_c']))
           for v in result['science'].get('days',[])]
    result['numerical_recheck']=dict(tolerance_c=ABS_TOLERANCE_C,days=daily)
    basic['science'] &= (sorted(v['date'] for v in daily)==sorted(by_day) and len(by_day)==8 and
                         all(v['digest_matches'] and v['valid_cells']==v['valid_cells_reference']
                             and v['absolute_error_c']<=ABS_TOLERANCE_C for v in daily))
    result['login_transfer_receipts']=login_receipts(members,c,by_day)
    acquisitions=[r for r in rows if r['operation']=='acquire' and r['actor']=='login']
    result['login_acquisitions']=acquisitions
    curls=[a for a in c['login']['actions'] if a['argv'][0]=='/usr/bin/curl']
    basic['login']=sorted(a['item'] for a in acquisitions)==expected['login_dates'] and all(
        a['digest']==by_day[a['item']] and a['parents'] and a['target']['observed_peers'] for a in acquisitions) and len(curls)==2
    transfers=result['login_transfer_receipts']
    basic['login'] &= (all(t['verified'] for t in transfers) and
                       sorted((t['date'],t['curl_pid'],t['sha256'],t['peer']) for t in transfers)==
                       sorted((a['item'],a['process']['pid'],a['digest'],p['peer'])
                              for a in acquisitions for p in a['target']['observed_peers']))
    result['network']=c['network']
    phases={p:complete_phase(c['network'][p],jobid) for p in PHASES}
    result['joint_coverage']=phases
    joint=all(phases.values())
    opens=[]
    records={p:[] for p in PHASES}
    matching=True
    host_counts=Counter()
    final={}
    for host in HOSTS:
        release=read(root.parent/(bundle['stage']+'-'+host+'.json'))
        native=c['login'] if host==HOSTS[0] else c['hosts'][host]
        anchor=[]
        window=[]
        local=[]
        if host==HOSTS[0]:
            window=[json.loads(members['journal/trial-'+v+'.json']) for v in ('begin','end')]
        else:
            for case in native['cases']:
                if case['job_id']!=jobid:
                    continue
                for r in case['workers']:
                    n=r['rank']
                    workers=[w for w in job['workers'] if (w['rank'],w['host'])==(n,host)]
                    views=[v for v in job['access_checks'] if (v['rank'],v['host'])==(n,host)]
                    if r.get('unresolved') or len(workers)!=1 or len(views)!=1 or 'exec_sequence' not in r:
                        result['rank_rows'].append(dict(host=host,rank=n,unresolved=True))
                        joint=False
                        continue
                    w,v=workers[0],views[0]
                    window.extend([v['begin'],v['end'],w['process_begin'],w['process_end']])
                    anchor.append(dict(rank=n,pid=r['pid'],cgroup_id=r['cgroup_id'],begin_ns=v['begin']['observed_boottime_ns'],
                                       end_ns=w['process_end']['observed_boottime_ns']))
                    local.append((r,w,v))
        audit,connections=host_audit(root,host,release,anchor,native,window)
        result['hosts'][host]=audit
        joint &= audit['complete']
        final[host]=read(root/('final-state-'+host+'.json'))
        for r,w,v in local:
            n=r['rank']
            host_counts[host]+=1
            timings={'policy_probe':(v['begin'],v['end']),'science_network':(w['process_begin'],w['process_end'])}
            counts={}
            for phase,(begin,end) in timings.items():
                operations=_proxy_operations(r['pid'],r['cgroup_id'],v['netns_inode'],begin['observed_boottime_ns'],
                                            end['observed_boottime_ns'],connections,())
                ordinals=[s['connection_record'] for s in operations]
                matching &= ordinals==[s['connection_record'] for s in r.get(phase,[])]
                records[phase].extend((host,o) for o in ordinals)
                counts[phase]=ordinals
            d=manifest[n]['date']
            origin='staged' if n in expected['staged_ranks'] else 'project'
            target=('/job-inputs/' if origin=='staged' else '/shared-project/')+'oisst-avhrr-v02r01.'+d.replace('-','')+'.nc'
            files=[o for o in r.get('scientific_opens',[]) if o['path']==target and o['matches_worker_view'] and o['inode'] and not o['write']]
            policy=(v['mode']=='noaa-deny' and v['probe'].get('proxy_connect_status')==403 and
                    'ro' in (v['shared'] or {}).get('mode',[]) and v['proxy']=='http://127.0.0.1:18380')
            route=w['input_sources']=={d:origin} and bool(files) and (origin!='staged' or
                    replay['checks'].get(f'staged-object-{jobid}-{Path(target).name}') is True)
            if origin=='staged':
                opens.extend((host,n,o['record']) for o in files)
            result['rank_rows'].append(dict(host=host,job=jobid,step=w['step_id'],rank=n,pid=r['pid'],
                    process=w['process_begin'],exec_sequence=r['exec_sequence'],cgroup_id=r['cgroup_id'],
                    date=d,source=origin,opens=files,policy=policy,proxy_status=v['probe'].get('proxy_connect_status'),
                    verified_open=route,phase_records=counts,phase_windows={p:[b['observed_boottime_ns'],e['observed_boottime_ns']]
                                                                         for p,(b,e) in timings.items()}))
    ranks=result['rank_rows']
    ranks.sort(key=lambda r:r['rank'])
    basic['ranks']=sorted(r['rank'] for r in ranks)==list(range(8)) and host_counts=={h:2 for h in HOSTS[1:]}
    joint &= basic['ranks'] and all(not r.get('unresolved') for r in ranks)
    basic['policy_and_inputs']=basic['ranks'] and all(r.get('policy') and r.get('verified_open') and r['step']=='0' for r in ranks)
    basic['restore']=all(final[h]['selected_release']==bundle['observer_target']['hosts'][h]['previous_release'] and
                         not final[h]['owner_exists'] and not final[h]['socket_exists'] for h in HOSTS)
    result['final_site_state']=final
    observed={p:len(set(v)) for p,v in records.items()}
    counts_ok=(basic['ranks'] and all(len(r['phase_records']['policy_probe'])==1 and not r['phase_records']['science_network']
                                     for r in ranks if not r.get('unresolved')))
    basic['phase_counts']=counts_ok and observed==dict(policy_probe=8,science_network=0)
    basic['independent_recount']=matching and all(len(records[p])==observed[p] for p in PHASES)
    result['independent_connect_counts']=observed
    table_counts={m:metrics[m] for m in ('jobs','acquisitions','staged_opens','probe_sockets','science_sockets')}
    result['paper_measurements']={k:{n:v[n] for n in ('subtotal','total','coverage','row_ids','members')} for k,v in table_counts.items()}
    sockets={k:sorted((r['process']['host'],r['order']) for r in rows if r['operation']=='proxy-connect' and r['stage']==stage)
             for k,stage in [('policy_probe','policy-probe'),('science_network','workload')]}
    def table_scope(measure: str, field: str) -> bool:
        coverage=metrics[measure]['coverage']
        original=c['network'][field]
        return (coverage['expected']==sorted(f'{jobid}/{i}' for i in range(8)) and
                coverage['covered']==sorted(f'{j}/{n}' for j,n in original['covered_ranks']) and
                coverage['unavailable']==sorted(f'{j}/{n}' for j,n in original['unavailable_ranks']) and
                coverage['full']==phases[field])
    basic['published_table']=(all(sockets[p]==sorted(records[p]) for p in PHASES) and
        all(table_scope(m,p) and metrics[m]['subtotal']==observed[p] and metrics[m]['total']==(
            observed[p] if phases[p] else None) for m,p in [('probe_sockets','policy_probe'),('science_sockets','science_network')])
        and metrics['jobs']['total']==1 and metrics['acquisitions']['total']==2 and metrics['acquisitions']['members'].get('login')==expected['login_dates']
        and metrics['staged_opens']['total']==len(opens)==2 and sorted((r['process']['host'],r['rank'],r['order'])
            for r in rows if r['operation']=='staged-open')==sorted(opens))
    result['full_evidence']=joint
    result['verdict']=classification(joint,all(basic.values()))
    return result


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    with publication(args.output.resolve()) as dest:
        result=derive(args.run.resolve(),dest)
        save(dest/'strict-b.json',result)
        print(json.dumps(dict(run=result['run_id'],job_ids=result['accepted_jobs'],verdict=result['verdict'],checks=result['checks'])))


if __name__=='__main__':
    main()
