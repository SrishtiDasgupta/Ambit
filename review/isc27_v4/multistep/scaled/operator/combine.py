"""Aggregate completed units in the same allocation."""
import csv
import json
import math
from pathlib import Path
import sys


def save(name,header,rows):
    with open(name,'w') as stream:
        writer=csv.writer(stream)
        writer.writerow(header)
        writer.writerows(rows)


def read(unit):
    return json.loads(Path(str(unit)+'-unit.json').read_bytes())['answer']


def combine(flow):
    if flow=='noaa':
        sizes=json.loads(Path('configuration.json').read_bytes())['window_widths']
        cols=['mean_anomaly_c',*[f'mean_iqr_{w}_c' for w in sizes]]
        months=[[f'2023-{m:02}',n,*read(m)] for m,n in [(2,28),(3,31)]]
        save('monthly.csv',['month','days',*cols],months)
        save('period.csv',['days',*cols],[[59,*[math.fsum(r[1]*r[i] for r in months)/59 for i in range(2,len(cols)+2)]]])
    else:
        basins=list(csv.DictReader(open('inputs/catchments.csv')))
        series=[read(b['catchment']) for b in basins]
        areas=[float(b['area_km2']) for b in basins]
        for b,values in zip(basins,series):
            save(b['catchment']+'.csv',['date','runoff_mm'],values)
        regional=[]
        for rows in zip(*series):
            day=rows[0][0]
            if any(row[0]!=day for row in rows):raise ValueError('catchment date mismatch')
            regional.append([day,math.fsum(a*r[1] for a,r in zip(areas,rows))/sum(areas)])
        save('regional.csv',['date','runoff_mm'],regional)


if __name__=='__main__': combine(sys.argv[1])
