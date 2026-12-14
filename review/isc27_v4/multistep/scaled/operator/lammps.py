"""Operator-run science stages and independent restart replay."""
import csv
import json
import math
from pathlib import Path
import subprocess
import sys
import time

STEPS=6000
INTERVAL=300


def run(stage):
    thermo='thermo 300\nthermo_style custom step atoms temp pe\nthermo_modify norm yes format float %.16g\n'
    if stage=='equil':
        setup='include inputs/system.in\n'
    else:
        setup=('units lj\natom_style atomic\nprocessors 4 2 1\nread_restart equilibrated.restart\n'
               'pair_coeff 1 1 1.0 1.0 2.5\nneighbor 0.3 bin\nneigh_modify delay 0 every 1 check yes\n'
               'fix integrator all nve\ntimestep 0.005\n')
    deck=Path(stage+'.in')
    deck.write_text(setup+thermo+f'run {STEPS}\n'+('write_restart equilibrated.restart\n' if stage=='equil' else ''))
    begin=time.monotonic()
    subprocess.run(['srun','--mpi=pmi2','lmp','-in',deck.name,'-log',stage+'.log','-screen','none'],check=True)
    duration=time.monotonic()-begin
    rows=[]
    for line in Path(stage+'.log').read_text().splitlines():
        c=line.split()
        if len(c)==4 and c[0].isdigit() and c[1]=='500000':
            rows.append([int(c[0]),float(c[2]),float(c[3])])
    first=0 if stage=='equil' else STEPS
    if [r[0] for r in rows]!=list(range(first,first+STEPS+1,INTERVAL)):
        raise ValueError('incomplete thermodynamic series')
    Path(stage+'-measurement.json').write_text(json.dumps(dict(seconds=duration,series=rows)))
    if stage=='production':
        with open('production.csv','w') as stream:
            out=csv.writer(stream);out.writerow(['step','temperature','potential_energy_per_atom']);out.writerows(rows)
        with open('summary.csv','w') as stream:
            out=csv.writer(stream);out.writerow(['samples','mean_temperature','mean_potential_energy_per_atom'])
            out.writerow([20,*[math.fsum(r[i] for r in rows[1:])/20 for i in (1,2)]])


if __name__=='__main__': run(sys.argv[1])
