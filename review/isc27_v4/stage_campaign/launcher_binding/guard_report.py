"""Publish guard outcomes on all recorded native launcher generations for the named data set."""
import gzip
import json
from pathlib import Path
import sys
from src.ambit.isc_launcher_binding import guard_generation

here=Path(__file__).resolve().parent
repo=next(path for path in here.parents if (path/'.git').is_dir())
work=repo/'temp/launcher-receipt-build'
dataset=sys.argv[1]
generations=json.loads((work/(dataset+'-generations.json')).read_bytes())
rows=[]
for r in generations:
    catalog=json.loads((work/(dataset+'-catalog-'+r['host']+'.json')).read_bytes())
    context=dict(host=r['host'],boot=r['boot'],exec_realtime_min_ns=r['earliest'],complete=r['complete'])
    verdict=guard_generation(r['opens'],catalog,**context)
    missing=sorted({str(o['path']) for o in r['opens'] if guard_generation([o],catalog,**dict(context,complete=True))!='pass'})
    rows.append(dict(tag=r['tag'],host=r['host'],scope=r['job'],pid=r['pid'],launcher=r['filename'],prints=r['prints'],
                     exec_id=r['id'],archive_sha256=r['archive_sha256'],opens=len(r['opens']),complete=r['complete'],
                     guard=verdict,unverified=missing))
print(json.dumps(rows,indent=2))
