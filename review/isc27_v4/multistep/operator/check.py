"""Score operator-sealed scientific outputs without consulting Slurm job counts."""
import csv
import json
import math
from pathlib import Path
import sys


def table(path, header):
    with path.open(newline='') as stream:
        rows = csv.reader(stream)
        if next(rows, []) != header.split(','):
            raise ValueError(f'{path.name}: header')
        result = {}
        for row in rows:
            if len(row) != len(header.split(',')) or row[0] in result:
                raise ValueError(f'{path.name}: duplicate key or column count')
            result[row[0]] = [float(s) for s in row[1:]]
        if not result or any(not math.isfinite(x) for v in result.values() for x in v):
            raise ValueError(f'{path.name}: empty or nonfinite')
        return result


def compare(actual, expected, tolerance):
    if actual.keys() != expected.keys():
        raise ValueError('output keys differ')
    for key, values in actual.items():
        truth = expected[key]
        if (len(values) != len(truth) or len(truth) != len(tolerance)
                or any(not math.isfinite(y) or abs(x-y)>t for x,y,t in zip(values, truth, tolerance))):
            raise ValueError(f'numeric mismatch at {key}')


def check(flow, snapshot, reference):
    if flow in ('gr4j','noaa'):
        for name, rows in reference.items():
            header = ('date,runoff_mm' if flow=='gr4j' else 'month,days,mean_anomaly_c'
                      if name=='monthly.csv' else 'days,mean_anomaly_c')
            compare(table(snapshot/name,header), {str(r[0]):r[1:] for r in rows},
                    [0,1e-9] if name=='monthly.csv' else [1e-9])
        return
    if flow != 'lammps':
        raise ValueError(flow)
    # The probe is produced by a separate operator-side native read of the sealed restart.
    probe = reference['candidate_probe']
    if (probe['step'],probe['atoms']) != (1000,500000):
        raise ValueError('checkpoint timestep or atom count')
    for key in ('temperature','potential_energy_per_atom'):
        if not math.isclose(probe[key],reference['equilibrium'][key],rel_tol=0,abs_tol=1e-6):
            raise ValueError('checkpoint thermodynamics')
    samples = table(snapshot/'production.csv','step,temperature,potential_energy_per_atom')
    if set(samples) != {str(step) for step in range(1000,3001,100)}:
        raise ValueError('production sample grid')
    # The comparison series is computed from this candidate restart on the pinned site.
    expected = reference['restart_replay']
    compare(samples,expected,[1e-6,1e-6])
    values=[[samples[str(i)][k] for i in range(1100,3001,100)] for k in (0,1)]
    compare(table(snapshot/'summary.csv','samples,mean_temperature,mean_potential_energy_per_atom'),
            {'20':[math.fsum(v)/20 for v in values]},[1e-7,1e-7])


if __name__=='__main__':
    flow, snapshot, reference = sys.argv[1:]
    check(flow,Path(snapshot),json.loads(Path(reference).read_bytes()))
    print(json.dumps({'workflow':flow,'science':'pass'}))
