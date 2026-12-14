"""Reconcile completed operator trials after the qualification workspace is sealed."""
from pathlib import Path
import csv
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


def restart_reference(trial):
    probe={}
    rows={}
    log=(trial/'operator-replay.log').read_text()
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
            if job['rc']!=0 or not record['elapsed_seconds'] or record['elapsed_seconds']>=record['deadline_seconds']:
                raise ValueError('qualification did not complete successfully within deadline')
            trial=workspace/flow
            names={'gr4j':['alder.csv','birch.csv','cedar.csv','fir.csv','regional.csv'],
                   'noaa':['monthly.csv','period.csv'],
                   'lammps':['equilibrated.restart','production.csv','summary.csv','operator-replay.log','equil.log']}[flow]
            for name in names:
                info=(trial/name).lstat()
                if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1: raise ValueError('expected regular output')
            if flow=='lammps':
                ref=restart_reference(trial)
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
