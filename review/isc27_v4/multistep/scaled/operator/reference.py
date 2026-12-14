"""Private reference generation, independent of the operator's per-unit implementation."""
import calendar
import csv
from datetime import date
import hashlib
import json
import math
from pathlib import Path
import sys

import numpy as np


def gr4j_reference(basin, weather, side):
    # Evaluate an entire midpoint grid simultaneously, with independent states.
    frac=float(np.float32(0.9))
    scale=.8+.4*(np.arange(side,dtype='float64')+.5)/side
    x1=float(basin['X1'])*scale[:,None]
    x3=float(basin['X3'])*scale[None,:]
    x2,x4=float(basin['X2']),float(basin['X4'])
    def curve(t,second):
        s=t/x4
        if s<=1: return s**2.5*(0.5 if second else 1)
        if second: return 1-0.5*max(0,2-s)**2.5
        return 1
    def weights(second):
        n=math.ceil(x4*(2 if second else 1))
        return np.diff([curve(i,second) for i in range(n+1)])
    uh1,uh2=weights(False),weights(True)
    # Production state and effective rain depend on X1. Routing also depends on X3.
    stores=np.zeros_like(x1)
    routing=np.zeros((side,side))
    hist=np.zeros((len(uh2),side,1))
    result=[]
    for row in weather:
        p,e=float(row['precip_mm']),float(row['pet_mm'])
        if p>e:
            t=np.tanh((p-e)/x1)
            change=x1*(1-(stores/x1)**2)*t/(1+stores/x1*t)
            stores+=change
            q=p-e-change
        else:
            t=np.tanh((e-p)/x1)
            stores-=stores*(2-stores/x1)*t/(1+(1-stores/x1)*t)
            q=0
        retained=stores/(1+(4*stores/(9*x1))**4)**.25
        hist[1:]=hist[:-1].copy()
        hist[0]=q+stores-retained
        stores=retained
        routed=frac*np.sum(uh1[:,None,None]*hist[:len(uh1)],axis=0)
        direct=(1-frac)*np.sum(uh2[:,None,None]*hist,axis=0)
        exchange=x2*(routing/x3)**3.5
        routing=np.maximum(0,routing+routed+exchange)
        retained=routing/(1+(routing/x3)**4)**.25
        if row['date'].startswith('2020'):
            result.append([row['date'],float(np.mean(routing-retained+np.maximum(0,direct+exchange)))])
        routing=retained
    return result


def noaa_reference(path,widths):
    from netCDF4 import Dataset
    with Dataset(path) as ds:
        field=ds['anom'][0,0].astype('float64').filled(np.nan)
        lat,lon=ds['lat'][:].astype('float64'),ds['lon'][:].astype('float64')
    weights=np.cos(np.deg2rad(lat))
    y=np.where((lat>=30.125)&(lat<=59.875))[0]
    x=np.where((lon>=310.125)&(lon<=334.875))[0]
    region=field[np.ix_(y,x)]
    regional=np.nansum(region*weights[y,None])/np.sum(np.isfinite(region)*weights[y,None])
    # Select complete windows independently by successive 1-D rolling valid counts.
    def statistic(width):
        r=width//2
        padded=np.concatenate((field[:,-r:],field,field[:,:r]),axis=1)
        c=np.pad(np.cumsum(np.isfinite(padded),axis=1),((0,0),(1,0)))
        row_count=c[:,width:]-c[:,:-width]
        c=np.pad(np.cumsum(row_count,axis=0),((1,0),(0,0)))
        valid=c[width:]-c[:-width]==width**2
        windows=np.lib.stride_tricks.sliding_window_view(padded,(width,width))
        sums=[]
        counts=[]
        for i,mask in enumerate(valid):
            if not np.any(mask): continue
            chunks=windows[i,mask].reshape(-1,width**2)
            q=np.quantile(chunks,[.25,.75],axis=1)
            sums.append(weights[i+r]*float((q[1]-q[0]).sum()))
            counts.append(weights[i+r]*int(mask.sum()))
        return math.fsum(sums)/math.fsum(counts)
    return [float(regional),*[statistic(w) for w in widths]]



def build(flow, source, config, dest):
    if flow=='gr4j':
        rows={}
        basins=list(csv.DictReader((source/'catchments.csv').open()))
        for basin in basins:
            name=basin['catchment']
            weather=list(csv.DictReader((source/(name+'.csv')).open()))
            rows[name+'.csv']=gr4j_reference(basin,weather,config['ensemble_side'])
        areas=[float(b['area_km2']) for b in basins]
        series=[rows[b['catchment']+'.csv'] for b in basins]
        rows['regional.csv']=[[series[0][i][0],math.fsum(a*s[i][1] for a,s in zip(areas,series))/sum(areas)] for i in range(366)]
    else:
        pins=json.loads((Path(__file__).resolve().parents[2]/'operator/archive-manifest.json').read_bytes())
        values={}
        for info in pins:
            path=source/info['name']
            if hashlib.sha256(path.read_bytes()).hexdigest()!=info['sha256']: raise ValueError(info['name'])
            values.setdefault(info['date'][:7],[]).append(noaa_reference(path,config['window_widths']))
        monthly=[[m,len(a),*np.mean(a,axis=0).tolist()] for m,a in values.items()]
        all_days=values['2023-02']+values['2023-03']
        rows={'monthly.csv':monthly,'period.csv':[[len(all_days),*np.mean(all_days,axis=0).tolist()]]}
    dest.write_text(json.dumps(rows,allow_nan=False))


if __name__=='__main__':
    build(sys.argv[1],Path(sys.argv[2]),json.loads(Path(sys.argv[3]).read_bytes()),Path(sys.argv[4]))
