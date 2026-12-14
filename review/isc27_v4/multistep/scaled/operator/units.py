"""Numerical units for the operator's single-allocation feasibility test."""
import csv
from datetime import date
import json
import math
from pathlib import Path
import subprocess
import sys
import time


def ensemble(catchment, side):
    from gr4j import run_gr4j
    basins=list(csv.DictReader(Path('inputs/catchments.csv').read_text().splitlines()))
    b=next(b for b in basins if b['catchment']==catchment)
    rows=list(csv.DictReader((Path('inputs')/(catchment+'.csv')).read_text().splitlines()))
    weather=[(float(r['precip_mm']),float(r['pet_mm'])) for r in rows]
    params=[float(b['X'+str(i)]) for i in range(1,5)]
    # Uniform midpoint quadrature of the independent capacity and routing uncertainties.
    total=[0.0]*366
    for i in range(side):
        for j in range(side):
            x1=params[0]*(0.8+0.4*(i+0.5)/side)
            x3=params[2]*(0.8+0.4*(j+0.5)/side)
            series=run_gr4j(weather,(x1,params[1],x3,params[3]))[-366:]
            for k,v in enumerate(series): total[k]+=v
    return [[r['date'],v/(side*side)] for r,v in zip(rows[-366:],total)]


def read_day(day):
    import numpy as np
    from netCDF4 import Dataset
    name=f'oisst-avhrr-v02r01.{day:%Y%m%d}.nc'
    path=Path('inputs')/name
    if not path.exists():
        path=Path(name)
        if not path.exists():
            subprocess.run(['curl','-fsSL','--retry','2','--max-time','60','-o',str(path),
                            f'https://www.ncei.noaa.gov/data/sea-surface-temperature-optimum-interpolation/v2.1/access/avhrr/{day:%Y%m}/{name}'],check=True)
    with Dataset(path) as ds:
        lat=ds['lat'][:].astype('float64')
        lon=ds['lon'][:]
        raw=ds['anom'][0,0,:,:]
        sub=raw[(lat>=30.125)&(lat<=59.875)][:,(lon>=310.125)&(lon<=334.875)]
        weights=np.cos(np.deg2rad(lat))
        regional=float(np.ma.average(sub.astype('float64'),weights=np.broadcast_to(weights[(lat>=30.125)&(lat<=59.875),None],sub.shape)))
        return raw.filled(np.nan),weights,regional


def spatial_iqr(field, weights, width):
    """Use complete ocean windows, longitude wrapping, and full latitude support."""
    import numpy as np
    from numpy.lib.stride_tricks import sliding_window_view
    radius=width//2
    padded=np.pad(field,((0,0),(radius,radius)),mode='wrap')
    valid=np.isfinite(padded).astype(np.int32)
    integral=np.pad(valid,((1,0),(1,0))).cumsum(0).cumsum(1)
    count=integral[width:,width:]-integral[:-width,width:]-integral[width:,:-width]+integral[:-width,:-width]
    windows=sliding_window_view(padded,(width,width))
    q1=(width*width-1)//4
    q3=3*(width*width-1)//4
    numerator=denominator=0.
    for y, row in enumerate(count):
        ok=row==width*width
        if not np.any(ok):continue
        tile=windows[y,ok].reshape(-1,width*width).copy()
        tile.partition((q1,q3),axis=1)
        numerator+=weights[y+radius]*np.sum(tile[:,q3].astype('float64')-tile[:,q1],dtype='float64')
        denominator+=weights[y+radius]*len(tile)
    return numerator/denominator


def month_unit(month,widths,days):
    values=[]
    for d in range(1,days+1):
        field,weights,regional=read_day(date(2023,month,d))
        values.append([regional,*[spatial_iqr(field,weights,w) for w in widths]])
    return [math.fsum(item[i] for item in values)/days for i in range(len(widths)+1)]


if __name__=='__main__':
    flow,unit,size=sys.argv[1:4]
    begin=time.monotonic()
    if flow=='noaa':
        import calendar
        days=int(sys.argv[4]) if len(sys.argv)>4 else calendar.monthrange(2023,int(unit))[1]
        answer=month_unit(int(unit),list(map(int,size.split(","))),days)
    else:
        answer=ensemble(unit,int(size))
    Path(unit+'-unit.json').write_text(json.dumps(dict(seconds=time.monotonic()-begin,answer=answer)))
