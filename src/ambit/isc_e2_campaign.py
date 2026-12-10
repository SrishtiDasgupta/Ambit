"""Operate the fixed Stage E schedule and publish the ordinary and native evidence."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import time

from .isc_e2_report import distribution, paired, summarize
from .isc_e2_sizing import CASES, DEST, WORK
from .isc_e_writer_review import load, save
from .isc_perf_p3b import abba, platform_record

HOSTS = ['white-lion-login'] + [f'white-lion-node{n}' for n in range(1, 6)]
REVIEW = DEST.parent
PLATFORM = Path('temp/isc-e-platform')
WRAPPER = './deploy/ansible/run_white_lion_ansible.sh'
SEED = 'obs-live-e2-anchor-01'
PREDICTION_COMMIT = '0bf64e16994aa16f4050c0aa7529a99489aab785'


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def specs() -> dict:
    writer = load(REVIEW/'writer/results.json')
    tags = sorted({tag for r in writer['arms'] for group in r['program_tags'].values() for tag in group})
    driver = Path('deploy/ansible/files/slurm_observer_session_v01.py')
    result = {}
    (WORK/'host-spec').mkdir(exist_ok=True)
    for h in HOSTS:
        guest = load(PLATFORM/'guest-before'/(h+'.json'))
        nova = load(PLATFORM/'guest-before'/(h+'.nova.json'))
        staged = load(REVIEW/'writer/evidence/staged'/(h+'.json'))
        before = load(PLATFORM/'runtime-before'/(h+'.json'))
        if platform_record(guest,nova)!=staged['platform'] or before['host']!=h:
            raise ValueError(f'guest, Nova or release disagrees on {h}')
        result[h] = dict(before=before, nova=nova, staged=staged, driver_sha256=sha(driver), qualified_sensor_tags=tags)
        save(WORK/'host-spec'/(h+'.json'),result[h])
    return result


def play(name: str, args: dict, label: str, hosts: list[str], *, strict=True) -> bool:
    with (WORK/(label+'.log')).open('xb') as log:
        proc=subprocess.run([WRAPPER,'deploy/ansible/isc_e2_'+name+'.yml','-e',json.dumps(args)],
                            env=dict(os.environ,AMBIT_ANSIBLE_LIMIT=','.join(hosts)),stdout=log,stderr=subprocess.STDOUT)
    if proc.returncode and strict:
        raise RuntimeError(f'{label} failed; inspect {log.name}')
    return proc.returncode==0


def observe(action: str, session: str, mode: str, label: str, *, ordinary=None, strict=True, hosts=None) -> tuple[dict,list[str]]:
    hosts=HOSTS if hosts is None else hosts
    directory=WORK/label
    directory.mkdir()
    args=dict(action=action,session=session,mode=mode,label=label)
    if action=='start':
        args['site_decision']='temporary-passive-hook'
    if ordinary:
        args['ordinary_label']=ordinary
    good=play('capture',args,label,hosts,strict=False)
    responses={}
    errors=[]
    for h in hosts:
        path=directory/(h+'.json')
        if path.exists():
            raw=load(path)
            if raw.get('rc')==0:
                responses[h]=json.loads(raw['stdout'])
                continue
            errors.append(f"{action} {h} {raw.get('stderr') or raw.get('msg')}")
        else:
            errors.append(f'{action} {h} supplied no receipt')
    if strict and (errors or not good):
        raise RuntimeError(f'{label} failed: {errors}')
    return responses,errors


def live_layout(label: str, root=WORK, *, expected_hosts=HOSTS) -> dict:
    queue=root/'layout-requests'
    queue.mkdir(exist_ok=True)
    marker=queue/(label+'.request')
    with marker.open('x') as out:
        out.write(label+'\n')
    receipt=marker.with_suffix('.json')
    for _ in range(360):
        if receipt.is_file():
            layout=load(receipt)
            if set(layout['hosts'])!=set(expected_hosts) or layout['begin_realtime_ns']<marker.stat().st_mtime_ns:
                raise ValueError('stale or incomplete Nova layout')
            return layout
        time.sleep(1)
    raise RuntimeError('No fresh Nova layout: check the authenticated isc_e2_cloud play')


def frozen() -> dict:
    remote=subprocess.check_output(['git','ls-remote','private','refs/heads/isc27-v4-scenarios'],text=True).split()[0]
    subprocess.run(['git','merge-base','--is-ancestor',PREDICTION_COMMIT,remote],check=True)
    for name in ('prediction.md','prediction.json','frozen-work.json','sizing.md'):
        path=DEST/name
        pushed=subprocess.check_output(['git','show',remote+':'+str(path)])
        if pushed!=path.read_bytes():
            raise ValueError(f'{path} differs from the pushed design')
    work=load(DEST/'frozen-work.json')
    if work['preregistration_sha256']!=sha(DEST/'prediction.md') or work['package_sha256']!=sha(WORK/'workload-c03.tar.gz'):
        raise ValueError('preregistration or scientific package changed')
    return work


def scientific(slot: str, route: str, units: int) -> dict:
    manifest=(DEST/'sizing/workload-members.sha256.json').read_bytes().rstrip(b'\n')
    args=dict(e2_action='job',package_id='c03',route=route,slot=slot,units=units,
              member_manifest_sha256=hashlib.sha256(manifest).hexdigest())
    path=WORK/(slot+'.json')
    # The controller creates the local intent before calling Ansible. Never submit twice under an uncertain reply.
    with (WORK/(slot+'.intent')).open('x') as out:
        json.dump(args,out)
    if not play('workload',args,slot+'-submit',HOSTS[:1],strict=False) or not path.exists():
        for attempt in range(3):
            if play('workload',dict(e2_action='recover',package_id='c03',slot=slot),
                    slot+f'-recover-{attempt}',HOSTS[:1],strict=False) and path.exists():
                break
            time.sleep(10)
        else:
            raise RuntimeError(f'{slot} has an uncertain submission; reconcile its existing intent before continuing')
    result=load(path)
    if (result['slot'],result['route'],result['units'])!=(slot,route,units):
        raise ValueError('ordinary reply belongs to a different assignment')
    return result


def measure(route: str, mode: str, index: int, units: int, *, pilot: bool=False, poll100: bool=False) -> dict:
    slot=(f'pilot-qual-{mode}-{route}' if pilot else f'arm-{route}-{index+1:02d}')
    session='obs-live-e2-'+(f'q-{mode}' if pilot else f'{route}-{index+1:02d}')
    layout_root=WORK
    if poll100:
        slot=slot.replace('pilot-qual-', 'pilot-e2b-').replace('arm-', 'arm-e2b-')
        session=session.replace('obs-live-e2-', 'obs-live-e2-p100-e2b-')
        layout_root=Path('temp/isc-e2b')
    row=dict(mode=mode,index=index,diagnostics=[],before={},after={},health={},sources={},operands={})
    observed=mode!='off'
    try:
        if observed:
            observe('start',session,mode,slot+'-start')
        row['layout_before']=live_layout(slot+'-before',layout_root)
        row['before'],_=observe('before',session,mode,slot+'-before')
        row['ordinary']=scientific(slot,route,units)
        row['after'],errors=observe('after',session,mode,slot+'-after',strict=False)
        row['diagnostics'].extend(errors)
        try:
            row['layout_after']=live_layout(slot+'-after',layout_root)
        except RuntimeError as err:
            row['diagnostics'].append(str(err))
    finally:
        if observed:
            observe('rollback',session,mode,slot+'-restore')
    path=WORK/(slot+'.operands.json')
    if play('workload',dict(e2_action='operands',package_id='c03',slot=slot),slot+'-extract',HOSTS[:1],strict=False):
        row['operands']=load(path)
    else:
        row['diagnostics'].append('missing ordinary rank and object witnesses')
    if observed:
        row['health'],errors=observe('health',session,mode,slot+'-health',strict=False)
        row['diagnostics'].extend(errors)
        if path.exists() and row['ordinary'].get('job'):
            row['sources'],errors=observe('sources',session,mode,slot+'-sources',ordinary=slot,strict=False)
            row['diagnostics'].extend(errors)
    save(WORK/(slot+'.record.json'),row)
    print(slot,mode,row['ordinary'].get('job'),row['ordinary'].get('science',row['ordinary'].get('error')),flush=True)
    return row


def verify_control(row: dict, hosts: dict) -> None:
    result=summarize(row,hosts)
    if not result['science_pass'] or row['diagnostics'] or set(row['after'])!=set(HOSTS):
        raise ValueError('ordinary scientific or placement qualification failed')
    if row['mode']!='off':
        if (not all(v['zero_loss'] and not v['profile_error'] for v in result['delivery'].values())
                or result['questions']['Q1']['observed_rank_operands']==0 or
                len(row['sources']['white-lion-login']['submission_records'])!=1):
            raise ValueError('short control lacks lossless delivery, bound submission or a native scientific input')


def select_seed(states: dict) -> tuple[str, bool]:
    if set(states)!=set(HOSTS):
        raise ValueError('incomplete guest inventory for the common hook')
    choices={row['state'] for row in states.values()}
    if choices=={'selected'}:
        return SEED,False
    if choices=={'original'}:
        return SEED,True
    if choices<={'original','restored'}:
        return f'obs-live-e2-anchor-{time.time_ns():x}',True
    raise ValueError('guest hooks disagree about the active Stage E selection')


def campaign() -> None:
    work=frozen()
    hosts=specs()
    if any(WORK.glob('arm-*.intent')) or any(WORK.glob('pilot-qual-*.intent')):
        raise ValueError('this series already has submissions; reconcile its existing evidence before resuming')
    live_layout('probe-'+str(time.time_ns()))
    play('capture',dict(action='stage',session=SEED,mode='default',label='deploy'), 'deploy-measured-tools',HOSTS)
    play('reservation',dict(reservation_action='acquire',reservation_minutes=900),'extend-for-e2',HOSTS[:1])
    try:
        states,_=observe('anchor-state',SEED,'default','e2-hook-state')
        seed,establish=select_seed(states)
    except Exception:
        play('reservation',dict(reservation_action='release'),'e2-reservation-hook-precheck-release',HOSTS[:1])
        raise
    try:
        if establish:
            observe('start',seed,'default','e2-establish-anchor')
            observe('stop',seed,'default','e2-idle-anchor')
        observe('before',seed,'off','e2-check-idle-hook')
        for mode,route,units in [('off','noaa',25000),('default','noaa',25000),('full','lammps',200)]:
            verify_control(measure(route,mode,-1,units,pilot=True),hosts)
        for route in CASES:
            for index,mode in enumerate(abba()):
                measure(route,mode,index,work['units'][route])
    finally:
        observe('rollback',seed,'default','e2-restore-original')
        observe('baseline',seed,'default','e2-original-verified')
        play('reservation',dict(reservation_action='release'),'e2-reservation-released',HOSTS[:1])
    (WORK/'layout-requests/stop').touch()


def publish() -> None:
    hosts={h:load(WORK/'host-spec'/(h+'.json')) for h in HOSTS}
    rows=[]
    out=DEST/'runs'
    out.mkdir(exist_ok=True)
    for route in CASES:
        for index,mode in enumerate(abba()):
            name=f'arm-{route}-{index+1:02d}'
            raw=WORK/(name+'.record.json')
            record=load(raw)
            if (record['index'],record['mode'],record['ordinary']['slot'])!=(index,mode,name):
                raise ValueError('arm record differs from frozen schedule')
            rows.append(summarize(record,hosts))
            (out/(name+'.json.gz')).write_bytes(gzip.compress(raw.read_bytes(),mtime=0))
    pairs=paired(rows)
    stats=[]
    lines=['# Stage E application overhead', '',
           'DEFAULT uses the shared 128 MiB filesystem ring and elevated collector priority. FULL also observes '
           'network transfers. Each percentage compares one arm with its assigned adjacent OFF run. The table '
           'reports median slowdown and the inclusive interquartile range across scientifically passing pairs.', '',
           '| Route | Profile | Paired n | Application %, median [Q1, Q3] | Total %, median [Q1, Q3] |',
           '|---|---|---:|---|---|']
    for route in CASES:
        for mode in ('default','full'):
            selected=[p for p in pairs if p['route']==route and p['mode']==mode]
            dist={k:distribution([p[k] for p in selected if p[k] is not None]) for k in ('phase_percent','total_percent')}
            stats.append(dict(route=route,mode=mode,**dist))
            def fmt(s):
                return f"{s['median']:.3f} [{s['q1']:.3f}, {s['q3']:.3f}]" if s['n'] else 'unavailable'
            lines.append(f"| {route.upper()} | {mode.upper()} | {dist['phase_percent']['n']} | "
                         f"{fmt(dist['phase_percent'])} | {fmt(dist['total_percent'])} |")
    save(DEST/'results.json',dict(runs=rows,pairs=pairs,distributions=stats))
    frozen_work=load(DEST/'frozen-work.json')
    lines+=['','## Prediction and measurement','',
            'Application slowdown uses the scientific body. Total time runs from preparation to terminal scheduler '
            'accounting. The foreground Slurm step time is also available for each run. Host steal covers the '
            'observer samples bracketing the dispatched arm. Per-run evidence includes the realized numeric step '
            'allocation, Nova hostIds, worker witnesses, release identity, source loss and question applicability.', '']
    for item in stats:
        r,m=item['route'],item['mode']
        expectation=frozen_work['predictions'][r.upper()][m]['expected_extra_seconds']
        measured=[p for p in pairs if p['route']==r and p['mode']==m and p['phase_percent'] is not None]
        arm_times={row['slot']:row['phase_seconds'] for row in rows}
        if measured:
            actual=median(arm_times[p['slot']]-arm_times[p['adjacent_off']] for p in measured)
            lines.append(f"- {r.upper()} {m.upper()} predicted {expectation:.4f} s added, measured {actual:.4f} s median paired difference.")
    for label,items in [('Failed scientific checks',[r['slot'] for r in rows if not r['science_pass']]),
                        ('Phases outside 180–300 s',[r['slot'] for r in rows if r['phase_in_range'] is False]),
                        ('Incomplete enabled channels',[r['slot'] for r in rows if r['mode']!='off' and any(v['zero_loss']!=True for v in r['delivery'].values())]),
                        ('Arms with steal above 5%',[r['slot'] for r in rows if any(v and v['above_five_percent'] for v in r['steal'].values())])]:
        lines+=['',f"{label} ({len(items)}). "+(', '.join(items) if items else 'None recorded.')]
    (DEST/'summary.md').write_text('\n'.join(lines)+'\n')
    save(DEST/'receipt.json',dict(preregistration_commit=PREDICTION_COMMIT, arms=len(rows), platform=hosts,
         files={str(p.relative_to(DEST)):sha(p) for p in sorted(DEST.rglob('*')) if p.is_file() and p!=DEST/'receipt.json'}))


def publish_controls() -> None:
    hosts={h:load(WORK/'host-spec'/(h+'.json')) for h in HOSTS}
    out=DEST/'qualification'
    out.mkdir(exist_ok=True)
    controls=[]
    for mode,route in [('off','noaa'),('default','noaa'),('full','lammps')]:
        name=f'pilot-qual-{mode}-{route}'
        path=WORK/(name+'.record.json')
        row=load(path)
        if (row['ordinary']['slot'],row['mode'],row['ordinary']['route'],row['index'])!=(name,mode,route,-1):
            raise ValueError('control identity differs from its fixed slot')
        verify_control(row,hosts)
        result=summarize(row,hosts)
        raw=out/(name+'.json.gz')
        raw.write_bytes(gzip.compress(path.read_bytes(),mtime=0))
        controls.append(dict(slot=name,mode=mode,job=result['job'],science_pass=result['science_pass'],
                             allocated_hostIds=result['allocated_hostIds'],confirmed_after=not result['layout_unconfirmed_hosts'],
                             changed_hosts=result['layout_changed_hosts'],matched_input_ranks=result['questions']['Q1']['matched_object_ranks'],
                             zero_loss_by_host={h:d['zero_loss'] for h,d in result['delivery'].items()},
                             evidence=raw.name,sha256=sha(raw)))
    save(out/'receipt.json',dict(controls=controls,measured_slots_consumed=0))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['prepare','campaign','publish','publish-controls'])
    parser.add_argument('--site-decision',choices=['temporary-passive-hook'])
    args=parser.parse_args()
    if args.action=='prepare':
        specs()
    elif args.action=='publish':
        publish()
    elif args.action=='publish-controls':
        publish_controls()
    elif args.site_decision=='temporary-passive-hook':
        campaign()
    else:
        parser.error('the temporary replacement of the required AMBIT hook on nodes 1–3 needs an operator decision')
