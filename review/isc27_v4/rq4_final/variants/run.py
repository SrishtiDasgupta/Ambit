"""Publish paired CPU-placement experiments after the RQ4 completion event."""
from contextlib import closing
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import select
import subprocess
import sys
import time
from zoneinfo import ZoneInfo
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from campaign import LOCK,REPO,publish,run
from report import report

OUTPUT=HERE/'results'
def await_parent():
    tracking='refs/remotes/private/isc27-v4-scenarios'
    event='review/isc27_v4/rq4_final/results/gate-scaling/wave-counts.json'
    directory=subprocess.check_output(['git','rev-parse','--git-path','refs/remotes/private'],cwd=REPO,text=True).strip()
    fd=os.open(REPO/directory,os.O_RDONLY)
    try:
        with closing(select.kqueue()) as queue:
            queue.control([select.kevent(fd,filter=select.KQ_FILTER_VNODE,flags=select.KQ_EV_ADD|select.KQ_EV_CLEAR,fflags=select.KQ_NOTE_WRITE)],0)
            while subprocess.run(['git','cat-file','-e',tracking+':'+event],cwd=REPO,stderr=subprocess.DEVNULL).returncode:
                queue.control(None,1)
    finally:
        os.close(fd)

def save(file, value):
    with file.open('x') as out:
        json.dump(value,out,indent=2)
        out.write('\n')

def arm(package,variant,mode,steps):
    stamp=str(time.time_ns())
    tag='f23e2e'+stamp
    label='suite-rq4-'+stamp+'-g'
    out=REPO/'temp'/('rq4-final-'+stamp)
    out.mkdir()
    save(package/(mode+'-source.json'),dict(tag=tag,label=label,directory=str(out.relative_to(REPO))))
    with (out/'lock.log').open('x') as log:
        run('bash',LOCK,label,'bash',HERE/'arm.sh',label,tag,variant,mode,out,str(steps),stdout=log,stderr=subprocess.STDOUT)
    row=json.loads((out/'sample.json').read_bytes())
    cpu=row['cpu']
    if cpu['start']['workload_cgroup'] not in cpu['cgroup_cpu_seconds']:
        raise ValueError('job CPU endpoints missing')
    if mode=='on':
        raw=REPO/'temp'/('isc-campaign-shell-'+tag)
        gates=json.loads((out/'gates.json').read_bytes())['samples']
        if len(gates)!=1 or gates[0]['gap'] or gates[0]['job']!=row['job']:
            raise ValueError('capture gate incomplete')
        terminal=json.loads((raw/'white-lion-node1-qualification.json').read_bytes())['observed'][row['job']]['terminal']
        if not (terminal['capture_lifecycle_complete'] and terminal['cgroup_retired_before_close'] and terminal['storage']['archive_publication_complete_for_closed_streams']):
            raise ValueError('capture closure failed')
        expected=[7] if variant=='A' else list(range(8))
        for point in ['start','end']:
            tasks=list(cpu[point]['processes'].values())
            for role,n in [('collector',5),('storage',2),('reader',5),('observer',1)]:
                members=[t for t in tasks if t['role']==role]
                if len(members)<n or any(m['affinity']!=expected for m in members):
                    raise ValueError(f'{role} {point} membership or affinity missing')
        row.update(terminal=terminal,gate=gates[0],exports={})
        for archive in raw.glob('*-evidence.tar.gz'):
            with archive.open('rb') as f:
                row['exports'][archive.name]=dict(bytes=archive.stat().st_size,sha256=hashlib.file_digest(f,'sha256').hexdigest())
    save(package/(mode+'.json'),row)
    return row

def execute():
    await_parent()
    run('shasum','-a','256','-c',HERE/'freeze.sha256')
    from local_opens import run_before_variants
    run_before_variants()
    schedule=json.loads((HERE/'assignment.json').read_bytes())
    for variant,orders in schedule['sequences'].items():
        scope=OUTPUT/variant
        scope.mkdir(parents=True,exist_ok=False)
        now=datetime.now(ZoneInfo('Europe/Berlin'))
        if variant=='B' and now>=datetime(2026,12,17,17,tzinfo=ZoneInfo('Europe/Berlin')):
            save(scope/'disposition.json',dict(status='skipped',time=now.isoformat(),reason='17:00 Europe/Berlin eligibility cutoff'))
            publish(scope,'Record optional partly occupied LAMMPS disposition')
            continue
        package=scope/'sizing'
        package.mkdir()
        try:
            sizing=arm(package,variant,'off',300)
            fixed=sizing['wall_ns']/1e9-sizing['loop_seconds']
            steps=max(100,100*round((150-fixed)*3/sizing['loop_seconds']))
            save(package/'decision.json',dict(steps=steps,fixed_seconds=fixed,excluded=True))
            publish(package,'Freeze sized step count for LAMMPS '+variant)
            pairs=[]
            for i,order in enumerate(orders,1):
                package=scope/f'pair-{i:02}'
                package.mkdir()
                rows={mode:arm(package,variant,mode,steps) for mode in order}
                pairs.append((rows['on'],rows['off']))
                publish(package,'Publish LAMMPS variant '+variant+' pair '+str(i))
            package=scope/'summary'
            package.mkdir()
            save(package/'result.json',report('lammps',pairs))
            publish(package,'Publish LAMMPS variant '+variant+' paired interval')
        except Exception as exc:
            save(package/'stop.json',dict(reason=str(exc)))
            publish(package,'Preserve LAMMPS variant '+variant+' stop')
            raise

if __name__=='__main__':
    execute()
