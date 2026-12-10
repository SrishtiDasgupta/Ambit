"""Submit exactly one Stage E scientific job and retain independent timing and accounting."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shlex
import shutil
import socket
import subprocess
import sys
import time

HOSTS={'noaa':[1,2,3,4], 'lammps':[1,2,4,5], 'gr4j':[1]}
# A single scientific worker consumes four GR4J parameter sets per sweep group.
IMAGE='/opt/ambit-workflow-script-qualification/qmpi-20261113-225448/workflow.sif'
LAUNCH='/usr/local/bin/flexcluster-ambit-srun'
TERMINAL={'BOOT_FAIL','CANCELLED','COMPLETED','DEADLINE','FAILED','NODE_FAIL','OUT_OF_MEMORY',
          'PREEMPTED','REVOKED','TIMEOUT'}
SHIM='''set -eu
for key in APPTAINER_BIND APPTAINER_BINDPATH APPTAINER_MOUNT SINGULARITY_BIND SINGULARITY_BINDPATH SINGULARITY_MOUNT; do
  [[ ! -v $key ]] || exit 72
done
for key in SLURM_PROCID SLURM_NTASKS SLURM_JOB_ID SLURM_STEP_ID SLURMD_NODENAME; do
  export "APPTAINERENV_$key=${!key}"
done
exec "$@"
'''
TIMER='''import json,os,socket,subprocess,sys,time
from pathlib import Path
before=time.monotonic_ns()
rc=subprocess.call(sys.argv[1:])
after=time.monotonic_ns()
with Path("scientific-timing.json").open("x") as f:
    json.dump(dict(job=os.environ["SLURM_JOB_ID"],host=socket.gethostname(),rc=rc,start_ns=before,end_ns=after),f)
raise SystemExit(rc)
'''


def save(path,value):
    with path.open('x') as out:
        json.dump(value,out,sort_keys=True,allow_nan=False)
        out.write('\n')


def measure(package: Path, series: Path, slot: str, route: str, units: int, reservation: str, node: str = "",
            *, noaa_shape: tuple[tuple[str, ...], int] | None = None) -> dict:
    if (socket.gethostname()!='white-lion-login' or os.geteuid()==0 or
            not re.fullmatch(r'(?:pilot|arm)-[a-z0-9-]{1,28}',slot) or route not in HOSTS or
            units<1 or not re.fullmatch(r'ambit-e[23]-[a-z0-9-]+',reservation)
            or (not noaa_shape and not reservation.startswith('ambit-e2-'))):
        raise ValueError('invalid Stage E slot or controller')
    spec=json.loads((package/'spec.json').read_bytes())[route]
    if node and (node not in ('white-lion-node1','white-lion-node2','white-lion-node3') or
                 route != 'noaa' or reservation != 'ambit-e2-d3-20261206'):
        raise ValueError('invalid single-node NOAA assignment')
    if noaa_shape:
        assigned, ranks_per_node = noaa_shape
        valid_shape = (len(assigned), ranks_per_node) in {(1,8),(2,8),(4,8),(8,8),(8,1)}
        pilot = assigned == ('white-lion-node9',) and slot.startswith('pilot-e3-')
        cohort = {f'white-lion-node{i}' for i in range(1,9)}
        valid_nodes = len(set(assigned)) == len(assigned) and set(assigned) <= cohort
        if (route != 'noaa' or node or not valid_shape or not (pilot or valid_nodes)
                or reservation != ('ambit-e3-fixture' if pilot else 'ambit-e3-20261209')):
            raise ValueError('invalid E3 NOAA scaling assignment')
        hosts, nranks = list(assigned), len(assigned) * ranks_per_node
    else:
        hosts=[node] if node else [f'white-lion-node{n}' for n in HOSTS[route]]
        nranks=2 if node else 8 if len(hosts)==4 else 1
    case=series/slot
    case.mkdir(mode=0o700)
    info=dict(route=route,slot=slot,units=units,hosts=hosts,ranks=nranks,reservation=reservation,job=None)
    helpers=runpy.run_path(str(package/'fixed_noaa.py'))
    deps=helpers['DEPENDENCIES']
    resultdir=case/'work'
    contract=case/'contract'
    shutil.copytree(package/route/'contract',contract)
    sys.path[:0]=[str(contract),str(deps),str(package)]
    import workflow
    import importlib.util
    modspec=importlib.util.spec_from_file_location('ambit_e2_policy',contract/'profile.py')
    policy=importlib.util.module_from_spec(modspec)
    sys.modules[modspec.name]=policy
    modspec.loader.exec_module(policy)
    cell='B' if route=='noaa' else 'A'
    begin=time.monotonic_ns()
    info['total_begin_ns']=begin
    try:
        if route=='noaa':
            for name,pin in spec['fixture_pins'].items():
                raw=(helpers['RETAINED']/'frozen'/name).read_bytes()
                if hashlib.sha256(raw).hexdigest()!=pin:
                    raise ValueError('RF914 input definition changed')
                (contract/name).write_bytes(raw)
            # fresh_case creates a private subdirectory for the established eight-date fixture.
            original,project,stage,scratch,resultdir=helpers['fresh_case'](case,'route',contract/'manifest.json',vars(workflow))
            routes={day.isoformat():'staged' if day.isoformat() in helpers['MISSING'] else 'project'
                    for day,_ in workflow.read_manifest(contract/'manifest.json')}
            prep=helpers['prepare'](vars(workflow),contract/'manifest.json',project,stage,'mixed',routes)
            save(case/'preparation.json',prep)
            save(case/'input-plan.json',routes)
        else:
            project,stage,scratch=(case/d for d in ('project','view/job-inputs','scratch'))
            for folder in (project,stage,scratch,resultdir):
                folder.mkdir(parents=True,mode=0o700)
            (stage/'stage-marker').write_text('job-staged\n')
            (stage/'stage-marker').chmod(0o444)
            source='USW00014739.dly' if route=='gr4j' else 'system.data'
            source_file=package/'inputs'/source
            target=(project if route=='gr4j' else stage)/source
            shutil.copyfile(source_file,target)
            target.chmod(0o444)
            save(case/'preparation.json',dict(input=str(source_file),output=str(target),bytes=target.stat().st_size,
                 sha256=hashlib.sha256(target.read_bytes()).hexdigest(),inode=target.stat().st_ino,device=target.stat().st_dev))
        mode=policy.flexcluster_egress_mode(cell)
        bind=list(policy.approved_mounts(cell,stage,project,site_policy=policy.FLEXCLUSTER_EGRESS_REVISION))
        bind.extend([f'{contract}:/contract:ro',f'{resultdir}:/work:rw',f'{scratch}:/scratch:rw'])
        if route=='noaa':
            bind.extend([f'{deps}:/dependencies:ro',f'{case / "input-plan.json"}:/input-plan.json:ro'])
        if route=='lammps':
            bind.append(f'{resultdir}:/output:rw')
        appt=['/usr/bin/apptainer','exec','--contain','--cleanenv','--no-eval','--no-home',
              '--no-mount','home,cwd,hostfs,bind-paths','--pwd','/work']
        for target in bind:
            appt+=['--bind',target]
        base=[f'--nodes={len(hosts)}',f'--ntasks={nranks}',f'--ntasks-per-node={nranks//len(hosts)}','--cpus-per-task=1']
        if noaa_shape:
            base.append('--distribution=block:block')
        step=[LAUNCH,mode,*base,'--cpu-bind=cores']
        if route=='lammps':
            step+=['--mpi=pmi2']
            extra=('unfix single\nunfix mean\nuncompute pairs\nunfix integrator\nreplicate 6 6 6\n'
                   'fix integrator all nve\nthermo 100\nthermo_style custom step atoms temp pe ke etotal press\n'
                   f'run {units}\nprint "$(step) $(atoms) $(temp) $(etotal)" file /work/final-state.txt screen no\n')
            (contract/'in-run.in').write_text((package/'lammps/in-run.in').read_text()+extra)
            cmd=['/usr/bin/python3','-I','-B','/contract/worker.py',cell,str(project),os.path.relpath(project,stage),
                 spec['probe_url'],'in-run']
            shim=(package/'lammps/shim.sh').read_text()
            import uuid
            prefix=['/usr/bin/bash','-c',shim,'e2-rank',str(uuid.uuid4())]
        else:
            step+=['--mpi=none']
            cmd=['/usr/bin/python3','-I','-B','/contract/science.py',route,str(units),str(project),
                 os.path.relpath(project,stage),'/shared-project/USW00014739.dly' if route=='gr4j' else '-']
            if node:
                cmd.append('2')
            elif noaa_shape:
                cmd.extend(('0', '1'))
            prefix=['/usr/bin/bash','-c',SHIM,'e2-rank']
        step+=['--',*prefix,*appt,IMAGE,*cmd]
        (case/'timer.py').write_text(TIMER)
        batch=case/'work.sbatch'
        batch.write_text('#!/bin/bash\nset -eu\nexec '+shlex.join(['/usr/bin/python3.10',str(case/'timer.py'),*step])+'\n')
        submit=['/usr/bin/sbatch','--parsable','--exclusive','--export=NIL',*base,'--time=00:20:00','--mem=3072M',
                '--nodelist='+','.join(hosts),'--reservation='+reservation,'--job-name=e2-'+slot,
                '--chdir='+str(resultdir),'--output='+str(resultdir/'slurm.out'),'--error='+str(resultdir/'slurm.err'),str(batch)]
        save(case/'intent.json',dict(argv=submit,step=step,bindings=bind))
        submitted=subprocess.run(submit,text=True,capture_output=True,timeout=30)
        save(case/'reply.json',dict(rc=submitted.returncode,stdout=submitted.stdout,stderr=submitted.stderr))
        match=re.fullmatch(r'([1-9][0-9]*)(?:;[^;\s]+)?\s*',submitted.stdout)
        if submitted.returncode or not match:
            raise ValueError('no accepted scheduler reply')
        job=info['job']=match[1]
        q=subprocess.run(['scontrol','show','job','-o',job],capture_output=True,text=True,timeout=15)
        save(case/'live-job.json',dict(rc=q.returncode,stdout=q.stdout,stderr=q.stderr))
        deadline=time.monotonic()+1260
        while time.monotonic()<deadline:
            account=subprocess.run(['sacct','-j',job,'-n','-P','-o','JobIDRaw,State,ExitCode,NTasks,NodeList,Start,End'],
                                   text=True,capture_output=True,timeout=10)
            rows=[s.split('|') for s in account.stdout.splitlines()]
            if any(r[0]==job and r[1].split()[0] in TERMINAL for r in rows):
                break
            time.sleep(.5)
        else:
            raise TimeoutError('job has no terminal accounting')
        info.update(total_end_ns=time.monotonic_ns(),accounting=rows)
        info['timer']=json.loads((resultdir/'scientific-timing.json').read_bytes())
        if (info['timer']['rc'] or info['timer']['job']!=job or not any(r[:3]==[job,'COMPLETED','0:0'] for r in rows)
                or not any(r[:4]==[job+'.0','COMPLETED','0:0',str(nranks)] for r in rows)):
            raise ValueError('scientific step or scheduler failed')
        from isc_e2_site_check import check
        info['science']=check(package,case,route,units,job,hosts, nranks=nranks,
                              noaa_rank_offset=2 if node else 0, noaa_repeat=noaa_shape is not None)
    except Exception as exc:
        info['error']=repr(exc)
        for key in ('slurm.err','slurm.out'):
            p=resultdir/key
            if p.exists():
                info[key]=p.read_bytes()[-4096:].decode(errors='replace')
    info['controller_end_ns']=time.monotonic_ns()
    save(case/'ordinary.json',info)
    return info


if __name__=='__main__':
    args=sys.argv[1:]
    print(json.dumps(measure(Path(args[0]),Path(args[1]),args[2],args[3],int(args[4]),args[5],*args[6:]),sort_keys=True))
