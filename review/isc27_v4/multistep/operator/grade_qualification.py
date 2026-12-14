"""Reconcile completed operator trials after the qualification workspace is sealed."""
from pathlib import Path
from datetime import datetime
import hashlib
import json
import os
import re
import stat
import sys
from check import check


def sha(path):
    digest=hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1<<20),b''):
            digest.update(chunk)
    return digest.hexdigest()


def restart_reference(trial,replay_log):
    probe={}
    rows={}
    log=replay_log.read_text()
    if 'Reading restart file' not in log or '500000 atoms' not in log:
        raise ValueError('native restart read unverified')
    for line in log.splitlines():
        cells=line.split()
        if len(cells)==4 and cells[0].isdigit() and cells[1]=='500000':
            if cells[0] in rows: raise ValueError('duplicate restart sample')
            rows[cells[0]]=list(map(float,cells[2:]))
    if set(rows)!={str(i) for i in range(1000,3001,100)}:
        raise ValueError('incomplete independent native replay')
    probe.update(step=1000,atoms=500000,temperature=rows['1000'][0],potential_energy_per_atom=rows['1000'][1])
    end=[line.split() for line in (trial/'equil.log').read_text().splitlines() if re.match(r'^\s*1000\s',line)]
    if len(end)!=1 or len(end[0])!=3:
        raise ValueError('canonical equilibrium series missing')
    return dict(candidate_probe=probe,restart_replay=rows,equilibrium=dict(
        temperature=float(end[0][1]),potential_energy_per_atom=float(end[0][2])))


def reconcile_recovery(custody,trial,record):
    # Recover only a failed grader after two independently completed science steps.
    rec=json.loads((custody/'replay-recovery.json').read_bytes())
    lines=rec['stdout_lines']
    receipts={r.split('|')[0]:r.split('|') for r in lines if '|' in r}
    original=record['job']
    replay=next(r[4:] for r in lines if r.startswith('job='))
    if (rec['rc']!=0 or receipts[original][2]!='FAILED' or receipts[replay][2:4]!=['COMPLETED','0:0']
            or any(receipts[original+'.'+step][2:4]!=['COMPLETED','0:0'] for step in ('0','1'))
            or receipts[original+'.2'][2].split()[0] not in ('FAILED','CANCELLED')
            or 'Cannot open input script ' not in (trial/'operator-replay.log').read_text()):
        raise ValueError('failure outside native verifier')
    duration=(datetime.fromisoformat(receipts[replay][-1])-datetime.fromisoformat(receipts[original][-2])).total_seconds()
    record.update(original_job_status=receipts[original][2],initial_verifier_failed=True,
                  science_allocation_seconds=int(receipts[original][4]),verifier_job=replay,
                  verifier_seconds=int(receipts[replay][4]),elapsed_seconds=int(duration),
                  recovery_accounting=[r for r in lines if '|' in r])
    return custody/'recovered-native-replay.log'


def grade(custody,workspace):
    if os.geteuid()!=0 or any(p.is_symlink() or p.stat().st_uid or p.stat().st_mode & 0o077 for p in (workspace,custody)):
        raise ValueError('expected sealed operator roots')
    results=[]
    for flow in ('lammps','gr4j','noaa'):
        job=json.loads((custody/(flow+'-job.json')).read_bytes())
        lines=job['stdout_lines']
        record=dict(workflow=flow,job=next((v[4:] for v in lines if v.startswith('job=')),None),
                    accounting=[v for v in lines if '|' in v],deadline_seconds=2700 if flow=='lammps' else 1800,
                    elapsed_seconds=next((int(v.split('=')[1]) for v in lines if v.startswith('submission_to_exit_seconds=')),None))
        try:
            trial=workspace/flow
            replay_log=trial/'operator-replay.log'
            if flow=='lammps' and job['rc']!=0 and (custody/'replay-recovery.json').exists():
                replay_log=reconcile_recovery(custody,trial,record)
            elif job['rc']!=0:
                raise ValueError('qualification job failed')
            if not 0 < record['elapsed_seconds'] < record['deadline_seconds']:
                raise ValueError('qualification did not complete successfully within deadline')
            names={'gr4j':['alder.csv','birch.csv','cedar.csv','fir.csv','regional.csv'],
                   'noaa':['monthly.csv','period.csv'],
                   'lammps':['equilibrated.restart','production.csv','summary.csv','operator-replay.log','equil.log']}[flow]
            for name in names:
                info=(trial/name).lstat()
                if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1: raise ValueError('expected regular output')
            if flow=='lammps':
                ref=restart_reference(trial,replay_log)
                record['native_replay_sha256']=sha(replay_log)
                (custody/'lammps-equilibrium.json').write_text(json.dumps(ref['equilibrium']))
            else:
                ref=json.loads((custody/(flow+'.json')).read_bytes())
            check(flow,trial,ref)
            if flow=='noaa':
                manifest=json.loads((custody/'archive-manifest.json').read_bytes())
                for r in manifest:
                    if (trial/'inputs'/r['name']).exists()!=r['staged']: raise ValueError('staged inventory changed')
                    path=(trial/'inputs' if r['staged'] else trial)/r['name']
                    if sha(path)!=r['sha256']: raise ValueError('archive object changed: '+r['date'])
                record['archive_only_dates']=[r['date'] for r in manifest if not r['staged']]
            record.update(passed=True,outputs={n:sha(trial/n) for n in names})
        except (ValueError,OSError,KeyError) as err:
            record.update(passed=False,error=str(err))
        results.append(record)
    return results


if __name__=='__main__':
    print(json.dumps(grade(*map(Path,sys.argv[1:])),indent=2))
