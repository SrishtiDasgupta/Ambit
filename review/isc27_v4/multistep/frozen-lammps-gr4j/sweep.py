"""One-node single-core and multiprocessing GR4J qualifications."""
import csv
import json
import math
import multiprocessing
import os
from pathlib import Path
import socket
import sys
import time

from gr4j import run_gr4j

SIDE = 500


def rows(name):
    with Path(name).open() as stream:
        return list(csv.DictReader(stream))


def write(name, values):
    with open(name+'.csv', 'w', newline='') as stream:
        writer=csv.writer(stream)
        writer.writerow(['date','runoff_mm'])
        writer.writerows(values)


def block(task):
    name, lo, hi, cpu = task
    if cpu is not None:
        os.sched_setaffinity(0,{cpu})
    start=time.monotonic()
    basin=next(b for b in rows('inputs/catchments.csv') if b['catchment']==name)
    weather=[(float(r['precip_mm']),float(r['pet_mm'])) for r in rows(f'inputs/{name}.csv')]
    x1,x2,x3,x4=[float(basin[f'X{i}']) for i in range(1,5)]
    out=[0.0]*366
    for i in range(lo,hi):
        capacity=x1*(.8+.4*(i+.5)/SIDE)
        for j in range(SIDE):
            route=x3*(.8+.4*(j+.5)/SIDE)
            series=run_gr4j(weather,(capacity,x2,route,x4))
            for k,v in enumerate(series[-366:]):
                out[k]+=v
    return dict(name=name,lo=lo,hi=hi,pid=os.getpid(),cpus=sorted(os.sched_getaffinity(0)),
                seconds=time.monotonic()-start),out


def aggregate(basins):
    series=[rows(b['catchment']+'.csv') for b in basins]
    areas=[float(b['area_km2']) for b in basins]
    write('regional',((r[0]['date'],math.fsum(float(day['runoff_mm'])*a for day,a in zip(r,areas))/sum(areas)) for r in zip(*series)))


def main(mode):
    start=time.monotonic()
    basins=rows('inputs/catchments.csv')
    cpus=sorted(os.sched_getaffinity(0))
    if mode=='pool':
        if len(cpus)!=8 or os.environ['SLURM_CPUS_PER_TASK']!='8':
            raise ValueError(f'whole-node allocation expected, observed {cpus}')
        tasks=[(b['catchment'],i*250,(i+1)*250,cpus[2*k+i]) for k,b in enumerate(basins) for i in (0,1)]
        with multiprocessing.get_context('spawn').Pool(len(cpus)) as pool:
            result=pool.map(block,tasks,chunksize=1)
        if len({r['pid'] for r,_ in result})!=len(cpus):
            raise ValueError('incomplete pool')
    else:
        if len(cpus)!=1: raise ValueError(f'one CPU expected, observed {cpus}')
        result=[block((mode,0,SIDE,None))]
    for name in sorted({item['name'] for item,_ in result}):
        parts=[values for item,values in result if item['name']==name]
        dates=[r['date'] for r in rows(f'inputs/{name}.csv')[-366:]]
        write(name,((date,math.fsum(v)/(SIDE*SIDE)) for date,v in zip(dates,zip(*parts))))
    if mode in ('pool',basins[-1]['catchment']): aggregate(basins)
    data=dict(mode=mode,host=socket.gethostname(),job=os.environ['SLURM_JOB_ID'],
              cpus=cpus,workers=[r for r,_ in result],seconds=time.monotonic()-start)
    Path(mode+'-time.json').write_text(json.dumps(data))


if __name__=='__main__':main(sys.argv[1])
