"""Fixed work inside one scientific worker per rank, with independent checks."""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import random
import socket
import sys
import time

BLOCK = 1024


def noaa_windows(rank: int, n: int, rows: int, cols: int):
    rng = random.Random(40961+rank)
    for _ in range(n):
        h = rng.randint(16,min(80,rows))
        w = rng.randint(16,min(80,cols))
        i = rng.randrange(rows-h+1)
        j = rng.randrange(cols-w+1)
        yield i,i+h,j,j+w


def rectangle_moments(lat, grid):
    """Prefix-table reference for a directly computed cosine-weighted area mean."""
    import numpy as np
    valid = ~np.ma.getmaskarray(grid)
    weights = np.cos(np.deg2rad(lat))[:,None]*valid
    def table(a):
        return np.pad(np.cumsum(np.cumsum(a,axis=0),axis=1), ((1,0),(1,0)))
    tables = [table(a) for a in (valid.astype('int64'),weights,grid.filled(0).astype(float)*weights)]
    def read(i,k,j,l):
        count,weight,total=(a[k,l]-a[i,l]-a[k,j]+a[i,j] for a in tables)
        return int(count),float(total/weight) if count else None
    return read


def compare_blocks(observed: list, expected: list) -> bool:
    return len(observed)==len(expected) and bool(expected) and all(
        math.isfinite(a) and math.isfinite(b) and math.isclose(a,b,abs_tol=1e-8,rel_tol=1e-10)
        for a,b in zip(observed,expected))


def noaa_results(lat, grid, rank: int, n: int, independent: bool):
    from workflow import summarize
    def direct(i,k,j,l):
        return summarize(lat[i:k],grid[i:k,j:l])
    calc = rectangle_moments(lat,grid) if independent else direct
    sums, squared, cells = [],[],[]
    means=[]
    count=0
    for i,k,j,l in noaa_windows(rank,n,*grid.shape):
        valid,mean=calc(i,k,j,l)
        if not valid:
            raise ValueError('area contains no valid cells')
        means.append(mean)
        count+=valid
        if len(means)==BLOCK:
            sums.append(math.fsum(means))
            squared.append(math.fsum(v*v for v in means))
            cells.append(count)
            means=[]
            count=0
    if means:
        sums.append(math.fsum(means))
        squared.append(math.fsum(v*v for v in means))
        cells.append(count)
    return dict(units=n,cell_counts=cells,sum_mean=sums,sum_squared_mean=squared)


def parameters(base: tuple, group: int) -> tuple:
    if group==0:
        return tuple(base)
    # A low-discrepancy sweep of production-store capacity; never perturb other parameters.
    factor=.8+.4*((group*.6180339887498949)%1)
    return (base[0]*factor,*base[1:])


def gr4j_results(weather, n: int, model) -> dict:
    from ensemble_science import EVALUATE, MEMBERS
    days=[i for i,(day,_,_) in enumerate(weather) if day>=EVALUATE.isoformat()]
    drivers=[(rain,pet) for _,rain,pet in weather]
    runoff=[]
    base={}
    for group in range(n):
        for member,params in MEMBERS.items():
            series=model(drivers,parameters(params,group))
            evaluation=[series[i] for i in days]
            if not all(math.isfinite(x) and x>=0 for x in evaluation):
                raise ValueError('invalid daily discharge')
            runoff.append(math.fsum(evaluation)/len(evaluation))
            if group==0:
                base[member]=evaluation
    return dict(units=n,member_count=4*n,annual_mean_runoff=runoff,base_daily=base)


def save(path: Path,value: dict):
    with path.open('x') as out:
        json.dump(value,out,sort_keys=True,allow_nan=False)
        out.write('\n')


def worker(route: str, units: int, project: str, relative: str, source: str, noaa_rank_offset: str = "0",
           noaa_repeat: str = "0") -> None:
    sys.path[:0]=['/contract','/dependencies']
    from worker_policy import check_worker_view
    import workflow
    work=Path('/work')
    rank=int(os.environ['SLURM_PROCID'])
    cell='B' if route=='noaa' else 'A'
    check_worker_view(cell,project,relative,work,rank,'')
    identity=dict(job=os.environ['SLURM_JOB_ID'],step=os.environ['SLURM_STEP_ID'],rank=rank,
                  host=socket.gethostname(),boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip())
    begin=workflow.process_witness()
    started=time.monotonic_ns()
    save(work/f'science-begin-{rank}.json',dict(**identity,body_start_ns=started,process=begin))
    if route=='noaa':
        entries=workflow.read_manifest(Path('/contract/manifest.json'))
        if noaa_repeat not in ('0','1') or (noaa_repeat == '1' and (noaa_rank_offset != '0' or len(entries) != 8)):
            raise ValueError('invalid NOAA scaling rank map')
        scientific_rank=rank % len(entries) if noaa_repeat == '1' else rank+int(noaa_rank_offset)
        date,digest=entries[scientific_rank]
        folder=Path('/job-inputs' if json.loads(Path('/input-plan.json').read_bytes())[date.isoformat()]=='staged' else '/shared-project')
        path=folder/workflow.input_name(date)
        payload=path.read_bytes()
        workflow.require_digest(payload,digest,date)
        lat,grid=workflow.read_grid(payload,date)
        count,mean=workflow.summarize(lat,grid)
        result=dict(date=date.isoformat(),valid_cells=count,mean_anomaly_c=mean,
                    regions=noaa_results(lat,grid,scientific_rank,units,False))
        if noaa_repeat == '1':
            result['scientific_rank'] = scientific_rank
            result['cpus'] = sorted(os.sched_getaffinity(0))
    elif route=='gr4j':
        import ensemble_model
        from ensemble_science import forcing,run_gr4j
        contract=json.loads(Path('/contract/forcing.json').read_bytes())
        path=Path(source)
        payload=ensemble_model.read_input(source,contract,work)
        digest=contract['forcing_sha256']
        weather=forcing(payload)
        if hashlib.sha256(json.dumps(weather,separators=(',',':')).encode()).hexdigest()!=contract['converted_sha256']:
            raise ValueError('converted forcing differs from E912')
        result=gr4j_results(weather,units,run_gr4j)
    else:
        raise ValueError('unknown scientific worker')
    ended=time.monotonic_ns()
    result.update(**identity,path=str(path),sha256=digest,body_end_ns=ended,body_start_ns=started,
                  process_end=workflow.process_witness())
    save(work/f'science-{rank}.json',result)


if __name__=='__main__':
    worker(sys.argv[1],int(sys.argv[2]),*sys.argv[3:])
