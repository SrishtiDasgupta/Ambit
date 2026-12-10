"""Independent science checks on login after the timed application step."""
from __future__ import annotations

import ctypes as ct
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile


def read(path):
    return json.loads(path.read_bytes())


def compiler(package: Path) -> Path:
    source=package/'private/airGR_1.7.6.tar.gz'
    if hashlib.sha256(source.read_bytes()).hexdigest()!='0af32c697d5f7830f41fdd4cf188fc2ca0132dc97d414c4a1707ea54cc1daa4f':
        raise ValueError('unrecognized independent airGR version')
    libs=package/'private/compiler'
    result=libs/'airgr.so'
    if result.exists():
        if hashlib.sha256(result.read_bytes()).hexdigest()!=(libs/'binary.sha256').read_text():
            raise ValueError('reference executable changed')
        return result
    libs.mkdir()
    with tarfile.open(source) as bundle:
        for name in ('frun_GR4J.f90','utils_D.f90'):
            (libs/name).write_bytes(bundle.extractfile('airGR/src/'+name).read())
    installs=sorted(Path('/nfshome/user_srishti').glob('ambit-ensemble-airgr-reference-*/compiler/usr/bin/gfortran-11'))
    if not installs:
        raise ValueError('existing isolated airGR compiler is missing')
    exe=installs[-1]
    usr=exe.parent.parent
    env=dict(os.environ, LD_LIBRARY_PATH=str(usr/'lib/x86_64-linux-gnu'))
    subprocess.run([exe,'-O2','-fPIC','-c','frun_GR4J.f90','utils_D.f90'],env=env,cwd=libs,check=True)
    subprocess.run(['/usr/bin/gcc','-shared','-Wl,--no-undefined','-o',result,'frun_GR4J.o','utils_D.o',
                    '-L'+str(usr/'lib/gcc/x86_64-linux-gnu/11'),'-L'+str(usr/'lib/x86_64-linux-gnu'),
                    '-lgfortran','-lm'],env=env,cwd=libs,check=True)
    (libs/'binary.sha256').write_text(hashlib.sha256(result.read_bytes()).hexdigest())
    return result


def airgr_model(so: Path, weather):
    run=ct.CDLL(str(so)).frun_gr4j_
    run.restype=None
    n=len(weather)
    array=ct.c_double*n
    rain=array(*(r for _,r,_ in weather))
    pet=array(*(p for _,_,p in weather))
    def model(_drivers,params):
        output=array()
        run(ct.byref(ct.c_int(n)),rain,pet,ct.byref(ct.c_int(4)),(ct.c_double*4)(*params),
            ct.byref(ct.c_int(67)),(ct.c_double*67)(),ct.byref(ct.c_int(1)),ct.byref(ct.c_int(18)),output,(ct.c_double*67)())
        return output
    return model


def check(package: Path, case: Path, route: str, units: int, job: str, hosts: list[str], *,
          nranks: int | None = None, noaa_rank_offset: int = 0, noaa_repeat: bool = False) -> dict:
    from collections import Counter
    work=case/('route/work' if route=='noaa' else 'work')
    spec=read(package/'spec.json')[route]
    sys.path[:0]=[str(case/'contract'),str(package/'private'),
                  '/nfshome/user_srishti/ambit-oisst-20261120t205347z/venv/lib/python3.10/site-packages']
    import science
    import workflow
    nranks=nranks if nranks is not None else (1 if route=='gr4j' else 8)
    views=[read(work/f'view-{i}.json') for i in range(nranks)]
    identities=[read(work/f'enforcement-{i}.json') for i in range(nranks)] if route=='lammps' else views
    if route=='lammps' and any(v.get('verified') is not True for v in identities):
        raise ValueError('LAMMPS rank policy check failed')
    if (Counter(v['host'] for v in views)!=dict.fromkeys(hosts,nranks//len(hosts)) or
            any((v['job_id'],v['step_id'],v['rank'],v['profile'])!=(job,'0',i,'B' if route=='noaa' else 'A')
                for i,v in enumerate(identities))):
        raise ValueError('job or mount witness differs from intended ranks and policy')
    if route=='lammps':
        import trajectory_science as trajectory
        per,avg=[(work/name).read_bytes() for name in ('per.dat','mean.dat')]
        counts=[[round(x) for x in row] for row in trajectory.read_histograms(per.decode(),trajectory.STEPS,
                trajectory.BINS,trajectory.CUTOFF,trajectory.ATOMS)]
        if (trajectory.pin(json.dumps(counts,separators=(',',':')).encode())!=spec['counts_sha256'] or
                not trajectory.check(per,avg,dict(contract=spec['contract'],counts=counts))['passed']):
            raise ValueError('T001 independent 12-step histogram mismatch')
        log=(work/'lammps.log').read_text()
        loops=re.findall(r'Loop time of (\S+) on (\d+) procs for (\d+) steps with (\d+) atoms',log)
        if not loops or tuple(map(int,loops[-1][1:]))!=(8,units,256*6**3):
            raise ValueError('incomplete production integration')
        state=[float(s) for s in (work/'final-state.txt').read_text().split()]
        if (len(state)!=4 or int(state[0])!=units+12 or int(state[1])!=256*6**3 or
                not all(math.isfinite(x) for x in state) or state[2]<=0):
            raise ValueError('final step, atom count or temperature differs')
        return dict(passed=True,reference_counts_sha256=spec['counts_sha256'],final_state=state,
                    body_ns=round(float(loops[-1][0])*1e9),checked_ranks=nranks)
    records=[read(work/f'science-{r}.json') for r in range(nranks)]
    if any((r['job'],r['step'],r['rank'],r['host'])!=(job,'0',i,views[i]['host']) for i,r in enumerate(records)):
        raise ValueError('scientific identity differs')
    if route=='noaa':
        original={r['date']:r for r in read(case/'contract/reference.json')['days']}
        entries = workflow.read_manifest(case/'contract/manifest.json')
        if noaa_repeat and (len(entries) != 8 or noaa_rank_offset):
            raise ValueError('invalid independent NOAA scaling rank map')
        for index,rec in enumerate(records, start=noaa_rank_offset):
            rank = index % len(entries) if noaa_repeat else index
            if noaa_repeat and rec.get('scientific_rank') != rank:
                raise ValueError('worker computed a different NOAA lane')
            day,pin=entries[rank]
            stage=day.isoformat() in ('2023-05-03','2023-05-07')
            operand=('/job-inputs/' if stage else '/shared-project/')+workflow.input_name(day)
            if (rec['path']!=operand or rec['sha256']!=pin or rec['date']!=day.isoformat() or
                    rec['valid_cells']!=original[rec['date']]['valid_cells'] or
                    not math.isclose(rec['mean_anomaly_c'],original[rec['date']]['mean_anomaly_c'],abs_tol=1e-9,rel_tol=0)):
                raise ValueError('RF914 input or public regional result differs')
            source=(case/'route/view/job-inputs' if stage else case/'route/project')/workflow.input_name(day)
            truth=package/'private'/f'noaa-check-{rank}-{units}.json'
            if not truth.exists():
                raw=source.read_bytes()
                workflow.require_digest(raw,pin,day)
                sky=science.noaa_results(*workflow.read_grid(raw,day),rank,units,True)
                science.save(truth,dict(input_sha256=pin,values=sky))
            reference=read(truth)
            r=rec['regions']
            target=reference['values']
            if (reference['input_sha256']!=pin or r['units']!=target['units'] or
                    r['cell_counts']!=target['cell_counts'] or not all(science.compare_blocks(r[k],target[k])
                    for k in ('sum_mean','sum_squared_mean'))):
                raise ValueError('scaled spatial means disagree with independent prefix-table checks')
    else:
        import ensemble_science as ensemble
        rec,=records
        if rec['sha256']!=spec['forcing_sha256'] or rec['units']!=units or rec['member_count']!=4*units:
            raise ValueError('GR4J input or ensemble size differs')
        private=read(package/'private/airgr-reference.json')['series']
        for member,series in rec['base_daily'].items():
            if not science.compare_blocks(series,[v for _,v in sorted(private[member].items())]):
                raise ValueError('original E912 daily runoff differs from airGR')
        if rec['base_daily'].keys()!=private.keys():
            raise ValueError('expected four E912 daily member series')
        truth=package/'private'/f'gr4j-{units}.json'
        if not truth.exists():
            weather=ensemble.forcing((package/'inputs/USW00014739.dly').read_bytes())
            predicted=science.gr4j_results(weather,units,airgr_model(compiler(package),weather))
            science.save(truth,dict(forcing_sha256=spec['forcing_sha256'],values=predicted['annual_mean_runoff']))
        reference=read(truth)
        if reference['forcing_sha256']!=spec['forcing_sha256'] or not science.compare_blocks(
                rec['annual_mean_runoff'],reference['values']):
            raise ValueError('scaled GR4J annual discharges differ from airGR')
    return dict(passed=True,checked_ranks=nranks,units_per_rank=units,
                body_ns=max(r['body_end_ns']-r['body_start_ns'] for r in records))
