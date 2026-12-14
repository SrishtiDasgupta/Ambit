"""Numerical checks for the scaled cohort. Inputs are sealed operator files."""
import csv
import json
import math
from pathlib import Path


def table(path,columns):
    with path.open(newline='') as stream:
        rows=csv.reader(stream)
        if next(rows,[])!=columns: raise ValueError(f'{path.name}: header')
        result={}
        for row in rows:
            if len(row)!=len(columns) or row[0] in result: raise ValueError(f'{path.name}: malformed or duplicate')
            values=list(map(float,row[1:]))
            if not all(map(math.isfinite,values)):raise ValueError(f'{path.name}: nonfinite')
            result[row[0]]=values
        if not result:raise ValueError(f'{path.name}: empty')
        return result


def compare(actual,expected,tolerances):
    if actual.keys()!=expected.keys():raise ValueError('missing or extra keys')
    for key in actual:
        if len(expected[key])!=len(tolerances) or len(actual[key])!=len(tolerances):
            raise ValueError(f'{key}: column count')
        for x,y,t in zip(actual[key],expected[key],tolerances):
            if not math.isfinite(y) or abs(x-y)>t:raise ValueError(f'{key}: value differs')


def grade(flow,work,config,ref):
    if flow=='lammps':
        probe=ref['candidate_probe']
        first=config['equilibration_steps']
        if (probe['step'],probe['atoms'])!=(first,500000):raise ValueError('restart scope')
        compare({'equil':probe['state']},{'equil':ref['equilibrium']},[1e-6]*2)
        samples=table(work/'production.csv',['step','temperature','potential_energy_per_atom'])
        steps=list(range(first,first+config['production_steps']+1,300))
        if set(samples)!=set(map(str,steps)):raise ValueError('sample grid')
        compare(samples,ref['restart_replay'],[1e-6]*2)
        mean=[math.fsum(samples[str(i)][k] for i in steps[1:])/(len(steps)-1) for k in (0,1)]
        compare(table(work/'summary.csv',['samples','mean_temperature','mean_potential_energy_per_atom']),
                {str(len(steps)-1):mean},[1e-7]*2)
        return
    cols=['mean_anomaly_c',*[f'mean_iqr_{w}_c' for w in config['window_widths']]]
    files={'monthly.csv':['month','days',*cols],'period.csv':['days',*cols]} if flow=='noaa' else {
        n+'.csv':['date','runoff_mm'] for n in ('alder','birch','cedar','fir','regional')}
    if ref.keys()!=files.keys():raise ValueError('reference file inventory differs')
    for name,header in files.items():
        required=[[str(row[0]),row[1:]] for row in ref[name]]
        tolerance=[0 if col=='days' else 1e-9 for col in header[1:]]
        compare(table(work/name,header),dict(required),tolerance)
