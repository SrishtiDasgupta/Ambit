"""Refreeze the accepted source inventory with only the outcome-reader delta."""
import hashlib
import json
from pathlib import Path
import subprocess

here=Path(__file__).resolve().parent
repo=here.parents[3]
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

previous=json.loads((here.parent/'strict_admission/reader-freeze.json').read_bytes())
sources=previous['sources'].copy()
changed={'src/ambit/isc_campaign_shell_index.py','src/ambit/isc_campaign_v4_normalize.py'}
for name in sources:
    base=subprocess.check_output(['git','show','26da5eab:'+name],cwd=repo)
    assert hashlib.sha256(base).hexdigest()==sources[name],name
    if name in changed:
        sources[name]=sha(repo/name)
reg=json.loads((here/'regression.json').read_bytes())
assert reg['main']==dict(correct=130,wrong=0,unknown=30) and len(reg['scenarios'])==25
assert len(reg['s3c'])==10 and all(v['outcome']=='unknown' for v in reg['s3c'].values())
assert json.loads((here/'smoke.json').read_bytes())['index']['background_exits']=={'proc_97b755e9e054':17}
checks={f:sha(here/f) for f in ('smoke.json','regression.json','tests.log','semantic.json')}
pin=hashlib.sha256(json.dumps(sources,sort_keys=True,separators=(',',':')).encode()).hexdigest()
sealed=dict(base='26da5eab',predecessor_sha256=previous['sha256'],sources=sources,sha256=pin,checks=checks)
(here/'reader-freeze.json').write_text(json.dumps(sealed,indent=2,sort_keys=True)+'\n')
print(pin)
