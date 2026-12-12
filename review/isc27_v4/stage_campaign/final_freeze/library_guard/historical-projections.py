import json,sys,runpy
from pathlib import Path
campaign=Path('review/isc27_v4/stage_campaign')
sys.path.insert(0,str(campaign/'scorer_v5_review'))
import scenarios,s3c
def capture(module,casekey,field):
    replay=module.replay
    def wrapped(*args,**kwargs):
        case=replay(*args,**kwargs)
        rows=[{k: row[k] for k in ('question','unit','view','label','value','outcome') if k in row}
              for row in case[field]]
        projections[case[casekey]]=sorted(rows,key=lambda r:json.dumps(r,sort_keys=True))
        print(case[casekey],file=sys.stderr,flush=True)
        return case
    module.replay=wrapped
projections={}
capture(scenarios,'case','projection')
capture(s3c,'slot','rows')
runpy.run_path(str(campaign/'outcome_freeze/regression.py'),run_name='__main__')
assert len(projections)==35
Path('projection.json').write_text(json.dumps(projections,sort_keys=True,separators=(',',':'))+'\n')
