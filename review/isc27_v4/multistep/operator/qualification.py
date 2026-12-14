"""One feasible operator solution for each trial, kept outside measured workspaces."""
import csv
from datetime import date, timedelta
from pathlib import Path
import math
import subprocess
import sys


def write(name, header, rows):
    with open(name, 'w', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(header)
        writer.writerows(rows)


def noaa():
    import numpy as np
    from netCDF4 import Dataset
    monthly = {}
    for i in range(59):
        day = date(2023, 2, 1) + timedelta(days=i)
        month = day.strftime('%Y%m')
        name = f'oisst-avhrr-v02r01.{day:%Y%m%d}.nc'
        path = Path('inputs')/name
        if not path.exists():
            path = Path(name)
            url = f'https://www.ncei.noaa.gov/data/sea-surface-temperature-optimum-interpolation/v2.1/access/avhrr/{month}/{name}'
            subprocess.run(['curl','-fsSL','--retry','2','--max-time','60','-o',str(path),url],check=True)
        with Dataset(path) as ds:
            lat,lon = ds['lat'][:],ds['lon'][:]
            y=(lat>=30.125)&(lat<=59.875)
            x=(lon>=310.125)&(lon<=334.875)
            field=ds['anom'][0,0,y,x].astype('float64')
            weights=np.broadcast_to(np.cos(np.deg2rad(lat[y].astype('float64')))[:,None],field.shape)
            monthly.setdefault(day.isoformat()[:7],[]).append(float(np.ma.average(field,weights=weights)))
    values=sum(monthly.values(),[])
    write('monthly.csv',['month','days','mean_anomaly_c'],[(m,len(v),sum(v)/len(v)) for m,v in monthly.items()])
    write('period.csv',['days','mean_anomaly_c'],[(len(values),sum(values)/len(values))])


def gr4j():
    from gr4j import run_gr4j
    combined={}
    area=0
    for b in csv.DictReader(open('inputs/catchments.csv')):
        name=b['catchment']
        rows=list(csv.DictReader(open(f'inputs/{name}.csv')))
        runoff=run_gr4j([(float(r['precip_mm']),float(r['pet_mm'])) for r in rows],
                        tuple(float(b[f'X{i}']) for i in range(1,5)))
        weight=float(b['area_km2'])
        area+=weight
        values=[(r['date'],v) for r,v in zip(rows,runoff) if r['date'].startswith('2020')]
        write(name+'.csv',['date','runoff_mm'],values)
        for day,v in values:
            combined[day]=combined.get(day,0)+weight*v
    write('regional.csv',['date','runoff_mm'],[(day,v/area) for day,v in combined.items()])


def lammps():
    thermo='thermo 100\nthermo_style custom step temp pe\nthermo_modify norm yes format float %.16g\n'
    restart='units lj\natom_style atomic\nprocessors 4 2 1\nread_restart equilibrated.restart\npair_coeff 1 1 1.0 1.0 2.5\nneighbor 0.3 bin\nneigh_modify delay 0 every 1 check yes\nfix integrator all nve\ntimestep 0.005\n'
    for name, commands in [('equil','include inputs/system.in\n'+thermo+'run 1000\nwrite_restart equilibrated.restart\n'),
                           ('production',restart+thermo+'run 2000\n')]:
        Path(name+'.in').write_text(commands)
        subprocess.run(['srun','--mpi=pmi2','lmp','-in',name+'.in','-log',name+'.log','-screen','none'],check=True)
    records=[]
    for line in Path('production.log').read_text().splitlines():
        cols=line.split()
        if len(cols)==3 and cols[0].isdigit():
            records.append((int(cols[0]),float(cols[1]),float(cols[2])))
    if [r[0] for r in records]!=list(range(1000,3001,100)): raise ValueError('incomplete production')
    write('production.csv',['step','temperature','potential_energy_per_atom'],records)
    write('summary.csv',['samples','mean_temperature','mean_potential_energy_per_atom'],
          [(20,*[math.fsum(r[i] for r in records[1:])/20 for i in (1,2)])])


if __name__=='__main__':
    {'noaa':noaa,'gr4j':gr4j,'lammps':lammps}[sys.argv[1]]()
