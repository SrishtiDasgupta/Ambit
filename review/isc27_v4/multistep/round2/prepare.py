"""Extend the measured round-one deployment with the approved module correction."""
from pathlib import Path
import hashlib
import json
import sys

here=Path(__file__).resolve().parent
repo=here.parents[3]
work=Path(sys.argv[1]).resolve()
round1=here.parent/'round1'
relative=round1.relative_to(repo)
base=work/'review/isc27_v4/stage_campaign'
deploy=base/'final_freeze/deployment'
sha=lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
def save(p, obj):p.write_text(json.dumps(obj,indent=2,sort_keys=True)+'\n')
def load(p):return json.loads(p.read_bytes())
parent=load(round1/'release.json')
for name,pin in parent['dispatch_files'].items():
    if sha(work/name)!=pin:raise ValueError(name)
module=base/'option_b/modules/lammps'
site=base/'readiness_round1/site.json'
profile=load(site)
if sha(module)!=profile['common']['/opt/site/modules/lammps']:raise ValueError(module)
profile['common']['/opt/site/modules/lammps']=sha(here/'lammps')
module.write_bytes((here/'lammps').read_bytes())
old_profile=sha(site)
save(here/'site.json',profile)
site.write_bytes((here/'site.json').read_bytes())
schedule=load(deploy.parent/'schedule.json')
previous=load(deploy.parent/'results/h-v4-lammps-81/packet.json')
if previous['stop_events']!=['setup deviation: 16943'] or previous['controller_rc']!=0:
    raise ValueError('Round-one stop differs from reviewed trial')
schedule['reviewed_stop']=dict(slot=previous['trial'],events=previous['stop_events'],
        packet_sha256=hashlib.sha256(json.dumps(previous,sort_keys=True,separators=(',',':')).encode()).hexdigest())
save(deploy.parent/'schedule.json',schedule)
slots=[s for s in schedule['order'] if schedule['slots'][s]['round']==2]
save(deploy/'campaign-hold.json',dict(authorized_slots=slots,paused=False,reason='Round 2 only'))
science=work/relative/'science.yml'
text=science.read_text()
for slot in ('h-v4-gr4j-81','h-v4-lammps-81'):
    text=text.replace(slot,slot[:-2]+'82')
science.write_text(text)
lock=dict(parent,predecessor_sha256=sha(round1/'release.json'),authorized_slots=slots,
          historical_site_sha256=old_profile,site_sha256=sha(site),
          deferred_repeat=dict(logical_slot='multi-lammps-01',after='multi-step round 3',profile='corrected',original='retained'),
          calibration='live-control.log')
for p in [module,site,science,deploy.parent/'schedule.json',deploy/'campaign-hold.json']:
    lock['dispatch_files'][str(p.relative_to(work))]=sha(p)
save(here/'release.json',lock)
(work/relative/'release.json').write_bytes((here/'release.json').read_bytes())
