"""Attest both observed GR4J routes and reconcile them with Slurm accounting."""
import hashlib
import json
from pathlib import Path
import subprocess

from score_scaled import grade


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def grade_routes(custody, work):
    refs=read(custody/'gr4j.json')
    config=read(custody/'configuration.json')
    if config['ensemble_side']!=500 or config['job_minutes']!=20: raise ValueError('qualification profile differs')
    for folder in (custody,work):
        if folder.is_symlink() or folder.stat().st_uid or folder.stat().st_mode & 0o077:
            raise PermissionError(folder)
    for name in ('gr4j.json','score_scaled.py','grade.py'):
        f=custody/name
        if f.stat().st_uid or subprocess.run(['runuser','-u','user_srishti','--','test','-r',str(f)]).returncode!=1:
            raise PermissionError(f)
    result={}
    for mode in ('serial','pool'):
        project=work/mode
        inv=read(custody/'public-inventory.json')['gr4j']
        actual={str(f.relative_to(project)):digest(f) for f in (project/'inputs').iterdir()}
        actual['README.md']=digest(project/'README.md')
        if actual!=inv:raise ValueError('public inputs differ')
        # The shared scorer also accepts a NOAA column list; it is unused for GR4J.
        grade('gr4j',project,dict(config,window_widths=[]),refs)
        timings={}
        account={}
        jobs=[row.split() for row in (custody/(mode+'-times')).read_text().splitlines()]
        for row in (custody/(mode+'-accounts')).read_text().splitlines():
            job,limit,state,exitcode,elapsed,cpus,node=row.split('|')
            account[job]=dict(limit=limit,state=state,exitcode=exitcode,elapsed=int(elapsed),cpus=int(cpus),node=node)
        expected=['alder','birch','cedar','fir'] if mode=='serial' else ['pool']
        if [unit for unit,*_ in jobs]!=expected:raise ValueError('missing job')
        cores=1 if mode=='serial' else 8
        last_end=0
        for unit,job,start,end in jobs:
            a=account[job]
            t=read(project/(unit+'-time.json'))
            if (a['limit'],a['state'],a['exitcode'],a['cpus'])!=('20','COMPLETED','0:0',cores):
                raise ValueError(a)
            if (int(start)<last_end or t['job']!=job or len(t['cpus'])!=cores or a['node']!=t['host'].split('.')[0]
                    or sorted(cpu for w in t['workers'] for cpu in w['cpus'])!=sorted(t['cpus'])):
                raise ValueError('job identity, CPU affinity or timing mismatch')
            parts={}
            for w in t['workers']:parts.setdefault(w['name'],[]).append((w['lo'],w['hi']))
            correct={unit:[(0,500)]} if mode=='serial' else {k:[(0,250),(250,500)] for k in ('alder','birch','cedar','fir')}
            if {k:sorted(v) for k,v in parts.items()}!=correct:raise ValueError('incomplete parameter grid')
            last_end=int(end)
            timings[unit]=dict(t,submit_epoch=int(start),accounted_epoch=int(end))
        result[mode]=dict(science_pass=True,elapsed_wall_seconds=last_end-int(jobs[0][2]),
                          workload_seconds=sum(t['seconds'] for t in timings.values()),timings=timings,
                          accounting=account,outputs={n:digest(project/n) for n in refs})
    return dict(routes=result,ensemble_side=500,parameter_pairs_per_catchment=250000,
                private_reference_sha256=digest(custody/'gr4j.json'),checker_sha256=digest(custody/'score_scaled.py'),
                observed_uid_excluded=True)


if __name__=='__main__':
    print(json.dumps(grade_routes(Path('/var/lib/ambit-gr4j500'),Path('/nfshome/ambit-gr4j500-qualification')),indent=2))
