"""Build operator reference tables from immutable source data."""
import csv
from datetime import date
import hashlib
import json
from math import fsum
from pathlib import Path
import sys

from src.ambit.isc_noaa_oisst_workflow import days_between, input_name, read_grid, reference_summary, source_url
from gr4j import run_gr4j

out, archive, inputs = map(Path, sys.argv[1:])
out.mkdir(mode=0o700, exist_ok=True)
manifest = []
monthly = {}
for day in days_between(date(2023, 2, 1), date(2023, 3, 31)):
    name = input_name(day)
    data = (archive / name).read_bytes()
    count, value = reference_summary(*read_grid(data, day))
    month = day.isoformat()[:7]
    monthly.setdefault(month, []).append(value)
    manifest.append(dict(date=day.isoformat(), name=name, url=source_url(day),
                         sha256=hashlib.sha256(data).hexdigest(),
                         staged=day.day not in (11, 23), valid_cells=count))
all_days = monthly['2023-02'] + monthly['2023-03']
noaa = {'monthly.csv': [[m, len(v), fsum(v)/len(v)] for m, v in monthly.items()],
        'period.csv': [[len(all_days), fsum(all_days)/len(all_days)]]}
gr4j = {}
regional = {}
areas = []
for basin in csv.DictReader((inputs/'catchments.csv').open()):
    name = basin['catchment']
    rows = list(csv.DictReader((inputs/(name+'.csv')).open()))
    area = int(basin['area_km2'])
    areas.append(area)
    weather = [(float(r['precip_mm']), float(r['pet_mm'])) for r in rows]
    series = run_gr4j(weather, tuple(float(basin['X'+str(i)]) for i in range(1,5)))
    gr4j[name+'.csv'] = []
    for r, value in zip(rows, series, strict=True):
        if r['date'].startswith('2020'):
            gr4j[name+'.csv'].append([r['date'],value])
            regional.setdefault(r['date'],[]).append(area*value)
gr4j['regional.csv'] = [[d,fsum(values)/sum(areas)] for d,values in regional.items()]
for name, data in [('noaa',noaa),('gr4j',gr4j),('archive-manifest',manifest)]:
    (out/(name+'.json')).write_text(json.dumps(data,indent=2,allow_nan=False)+'\n')
