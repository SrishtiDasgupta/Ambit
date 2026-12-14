"""Reconcile Slurm jobs, independent numerical references, inputs and runtime for each unit."""
import hashlib
import json
import re
from pathlib import Path
import subprocess
from score_scaled import grade


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    result=hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1<<20),b''):result.update(chunk)
    return result.hexdigest()


def native(path):
    rows={}
    for line in path.read_text().splitlines():
        c=line.split()
        if len(c)==4 and c[0].isdigit() and c[1]=='500000':
            if c[0] in rows:raise ValueError('duplicate thermodynamic sample')
            rows[c[0]]=list(map(float,c[2:]))
    return rows


def main():
    private=Path('/var/lib/ambit-multistep-scaled')
    if private.stat().st_uid or private.stat().st_mode & 0o077: raise PermissionError(private)
    config=read(private/'configuration.json')
    inventory=read(private/'public-inventory.json')
    roots={'lammps':Path('/nfshome/ambit-scaled-qualification-lammps')}
    for flow in ('gr4j','noaa'): roots[flow]=Path('/nfshome/ambit-scaled-qualification-units')/flow
    tasks={}
    accounting={}
    for stem in ('lammps','unit'):
        for line in (private/(stem+'-jobs')).read_text().splitlines():
            stage,job,start,end=line.split()
            tasks[stage]=dict(job=job,submit_epoch=int(start),accounted_epoch=int(end))
        for line in (private/(stem+'-accounting')).read_text().splitlines():
            job,limit,state,code,elapsed,nodes=line.split('|')
            accounting[job]=dict(limit_minutes=limit,state=state,exit_code=code,elapsed_seconds=int(elapsed),nodes=nodes)
    if set(tasks)!={'equil','production','replay','gr4j','noaa'}:raise ValueError('qualification job inventory')
    for task in tasks.values():
        acct=accounting[task['job']]
        if (acct['limit_minutes'],acct['state'],acct['exit_code'])!=('20','COMPLETED','0:0'):raise ValueError(acct)
        task.update(acct)
    refs={}
    results=[]
    for flow,project in roots.items():
        if subprocess.run(['runuser','-u','user_srishti','--','test','-x',str(project)]).returncode!=1:raise ValueError('unsealed qualification workspace')
        pins={str(p.relative_to(project)):sha(p) for p in (project/'inputs').iterdir()}
        if pins!={k:v for k,v in inventory[flow].items() if k.startswith('inputs/')}:raise ValueError('staged inputs differ')
        if flow=='lammps':
            first=str(config['equilibration_steps'])
            for stage in ('equil','production','replay'):
                log=(project/(stage+'.log')).read_text()
                loop=re.search(r'Loop time of [^\n]+ on 8 procs for 6000 steps with 500000 atoms',log)
                if loop is None or '4 by 2 by 1 MPI processor grid' not in log:
                    raise ValueError(f'{stage}: rank, step count or grid unverified')
                tasks[stage]['mpi_run']=loop.group()
            replay=native(project/'replay.log')
            if 'Reading restart file' not in (project/'replay.log').read_text():raise ValueError('native readback missing')
            ref=dict(equilibrium=native(project/'equil.log')[first],candidate_probe=dict(step=int(first),atoms=500000,state=replay[first]),restart_replay=replay)
            (private/'lammps-equilibrium.json').write_text(json.dumps(ref['equilibrium']))
            measurements={stage:read(project/(stage+'-measurement.json'))['seconds'] for stage in ('equil','production','replay')}
            science=['equil','production']
            elapsed=tasks['production']['accounted_epoch']-tasks['equil']['submit_epoch']
            outputs=['equilibrated.restart','production.csv','summary.csv']
        else:
            ref=read(private/(flow+'.json'))
            units=('alder','birch','cedar','fir') if flow=='gr4j' else ('2','3')
            measurements={name:read(project/(name+'-unit.json'))['seconds'] for name in units}
            science=[flow]
            elapsed=tasks[flow]['accounted_epoch']-tasks[flow]['submit_epoch']
            outputs=list(ref)
            if flow=='noaa':
                manifest=read(private/'archive-manifest.json')
                for item in manifest:
                    consumed=(project/'inputs' if item['staged'] else project)/item['name']
                    if sha(consumed)!=item['sha256']:raise ValueError('archive mismatch: '+item['name'])
        grade(flow,project,config,ref)
        if elapsed>=config['agent_seconds']:raise ValueError('trial deadline exceeded: '+flow)
        results.append(dict(workflow=flow,passed=True,deadline_seconds=config['agent_seconds'],elapsed_seconds=elapsed,
                            jobs=[tasks[s]['job'] for s in science],unit_wall_seconds=measurements,
                            outputs={n:sha(project/n) for n in outputs}))
    for n in ('noaa.json','gr4j.json','lammps-equilibrium.json','score_scaled.py','archive-manifest.json'):
        path=private/n
        if path.stat().st_uid or subprocess.run(['runuser','-u','user_srishti','--','test','-r',str(path)]).returncode!=1:
            raise ValueError('operator custody failed')
        refs[n]=sha(path)
    print(json.dumps(dict(qualification=results,tasks=tasks,accounting=accounting,configuration=config,
                          configuration_sha256=sha(private/'configuration.json'),public_inventory_sha256=sha(private/'public-inventory.json'),
                          private_sha256=refs,private_workspace_inaccessible=True),indent=2))


if __name__=='__main__':main()
