"""Require a single completed control and an ordered first batch and rank exec."""
import json
from pathlib import Path
import sys
from timing import project

work = Path(sys.argv[1]).resolve()
tag = sys.argv[2]
base = work/'review/isc27_v4/stage_campaign/final_freeze/e2e'/tag
raw = work/'temp'/('isc-campaign-shell-'+tag)
text = (base/'accounting.log').read_text()
# Ansible emits stdout as a quoted JSON string in its debug record.
line = next(line for line in text.splitlines() if '"result.stdout":' in line)
window = json.loads(json.loads(line.split(':',1)[1].strip().rstrip(',')))
rows = project(raw,work/'temp/isc-f23-prolog',window)
if len(rows)!=1: raise ValueError(f'Expected exactly one control, got {len(rows)}')
r=rows[0]
if r['state']!='COMPLETED' or not all(r[k] not in ('',None,'Unknown','None') for k in ('submit','eligible','start')):
    raise ValueError(r)
if set(r['nodes'])!={'white-lion-node3'}: raise ValueError(r)
n=r['nodes']['white-lion-node3']
times=[n['entry'],n['ready'],n['release'],n['first_batch']['ns'],n['first_numbered_task']['ns']]
if (not n['boot'] or n['disposition']!='ready' or times!=sorted(times)
        or Path(n['first_numbered_task']['path']).name!='hostname'): raise ValueError(n)
for host in ('white-lion-login',*(f'white-lion-node{i}' for i in range(1,5))):
    if not (raw/(host+'-evidence.tar.gz')).is_file(): raise ValueError(host)
r['gate_seconds']=(times[2]-times[0])/1e9
r['release_to_batch_seconds']=(times[3]-times[2])/1e9
r['release_to_rank_seconds']=(times[4]-times[2])/1e9
print(json.dumps(r,indent=2))
