"""Replay the scenario adapters with both job-key projections over the same sealed opens."""
import csv
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from src.ambit.isc_campaign_job_identity import job_vertex,job_graph
from src.ambit.isc_campaign_v4_normalize import make_units
from src.ambit.isc_campaign_v4_analysis import score
from src.ambit.slurm_observer_capture import capture_channels

here=Path(__file__).resolve().parent
repo=here.parents[2]
adapter=here.parent/'stage_campaign/scorer_v5_review'
sys.path.insert(0,str(adapter))
import scenarios
import s3c
import review_io
from datetime import datetime,timezone

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def digest(obj):return hashlib.sha256(json.dumps(obj,sort_keys=True,default=str).encode()).hexdigest()
receipt=json.loads((here.parent/'stage_h/scoped_inheritance/scenario_receipt.json').read_bytes())
cases=json.loads((scenarios.F2/'runs.json').read_bytes())['rows']
with (s3c.VALIDATION/'host_time_population.psv').open() as stream:pop=list(csv.DictReader(stream,delimiter='|'))
with Path('temp/f21-validation/accounting.psv').open() as stream:accounts={r['JobIDRaw']:r for r in csv.DictReader(stream,delimiter='|')}
out=here/'scenario-replays';out.mkdir(exist_ok=True)
for name,mod,args in [*[(c['case'],scenarios,lambda p,c=c:(c,p)) for c in cases],*[(s,s3c,lambda p,s=s:(s,p,accounts,pop)) for s in s3c.SLOTS]]:
    record=dict(case=name,profiles=[],reader={m:sha(Path(sys.modules[m].__file__)) for m in (
        'src.ambit.isc_campaign_v4_normalize','src.ambit.isc_campaign_job_identity','src.ambit.isc_campaign_v4_analysis',
        'scenarios','s3c','review_io')})
    original=mod.read_operations
    def read(replay,*a,**kw):
        cfg=json.loads(replay.members['capture-profile.json'])
        outer=sha(replay.path)
        assert outer==receipt['inputs_sha256'][str(replay.path)]
        record['profiles'].append(dict(job=replay.job,host=replay.host,archive=outer,profile=replay.pins['capture-profile.json'],channels=capture_channels(cfg),nfs_handle='nfs-open-handles-v1' in cfg,release=Path(cfg['filesystem_bpf']).parent.name,native_sha256={k:v for k,v in cfg.items() if k.endswith('_sha256')},closed=json.loads(replay.members['capture-terminal.json'])['capture_lifecycle_complete']))
        return original(replay,*a,**kw)
    def units(root,manifest,calls,jobs,ops,notices,owners,*a,**kw):
        baseline=make_units(root,manifest,calls,jobs,ops,notices,owners,*a,**kw)
        after=[]
        for j in jobs:
            timestamp=j.get('submit') or review_io.ACCT.get(j['job'],{}).get('submit') or accounts.get(j['job'],{}).get('Submit')
            after.append(dict(j,job_key=job_vertex('white-lion',j['job'],[timestamp])))
        updated=make_units(root,manifest,calls,after,ops,notices,owners,*a,**kw)
        rows=score(baseline)['rows'];new=score(updated)['rows']
        record.update(before=digest(rows),after=digest(new),equal=rows==new,rows=len(rows),graph=job_graph(after,owners,ops))
        return updated
    with TemporaryDirectory() as loc,patch.object(mod,'read_operations',read),patch.object(mod,'make_units',units),patch.object(review_io,'OUT',Path(loc)):
        mod.replay(*args(Path(loc)))
    assert record['equal'] and record['profiles']
    (out/(name+'.json')).write_text(json.dumps(record,indent=2))
