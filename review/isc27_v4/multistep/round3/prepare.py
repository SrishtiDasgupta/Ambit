"""Generate the round-three profile from the verified round-two dispatch tree."""
from pathlib import Path
import hashlib,json,sys
here=Path(__file__).resolve().parent
repo=here.parents[3]
work=Path(sys.argv[1]).resolve()
r1=here.parent/'round1'
relative=r1.relative_to(repo)
base=work/'review/isc27_v4/stage_campaign'
deploy=base/'final_freeze/deployment'
sha=lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,obj):p.write_text(json.dumps(obj,indent=2,sort_keys=True)+'\n')
def load(p):return json.loads(p.read_bytes())
parent=load(here.parent/'round2/release.json')
for name,pin in parent['dispatch_files'].items():
    if sha(work/name)!=pin:raise ValueError(name)
schedule=load(deploy.parent/'schedule.json')
slots=[s for s in schedule['order'] if schedule['slots'][s]['round']==3]
assert slots==['h-v4-lammps-83','h-v4-gr4j-83']
approved=load(here/'replay/h-v4-lammps-82/closure-reclassified.json')
assert not approved['stop_events'] and not approved['controller_rc']
save(deploy/'campaign-hold.json',dict(authorized_slots=slots,paused=False,reason='Round 3 only. Deferred repeat held for review.'))
paths=[deploy/'campaign-hold.json']
for name in ('report_metrics.py','route_accounting.py'):
    dest=work/relative/name;dest.write_bytes((here/name).read_bytes());paths.append(dest)
dest=deploy/'unlimited_accounting.py';dest.write_bytes((here/dest.name).read_bytes());paths.append(dest)
packet=deploy/'packet.py'
s=packet.read_text().replace('from unlimited_accounting import matches','from unlimited_accounting import ceiling_verdict')
old="        if not matches(job,expected):\n            setup.append(job['job'])"
assert s.count(old)==1
packet.write_text(s.replace(old,"        verdict=ceiling_verdict(job,expected)\n        if verdict=='setup deviation':setup.append(job['job'])\n        if verdict=='ceiling unverified':stops.append(verdict+': '+job['job'])"))
paths.append(packet)
science=work/relative/'science.yml';s=science.read_text()
for slot in ('h-v4-gr4j-82','h-v4-lammps-82'):s=s.replace(slot,slot[:-2]+'83')
science.write_text(s);paths.append(science)
reader=load(here/'reader.json')
bundle=repo/'temp'/('final-freeze-'+reader['commit'])/'source.tar.gz'
pin=deploy/'reader-package.json';save(pin,dict(source_revision=reader['commit'],archive_sha256=sha(bundle),ownership_policy='observed-uid-v5'));paths.append(pin)
dest=work/'src/ambit/isc_campaign_shell_site.py';dest.write_bytes((repo/'src/ambit/isc_campaign_shell_site.py').read_bytes());paths.append(dest)
capture=deploy/'capture.json';candidate=load(capture);candidate['operator_sha256']=sha(dest);save(capture,candidate);paths.append(capture)
site=base/'readiness_round1/site.json';old=sha(site)
profile=load(site)
profile['common']['/etc/profile.d/ambit-site-modules.sh']=sha(here/'ambit-site-modules.sh')
save(site,profile);(here/'site.json').write_bytes(site.read_bytes());paths.append(site)
lock=dict(parent,predecessor_sha256=sha(here.parent/'round2/release.json'),authorized_slots=slots,
          historical_site_sha256=old,site_sha256=sha(site),reader=reader,calibration='shell-control.log')
lock['measurement_files']={p.name:sha(p) for p in (here/'report_metrics.py',here/'metrics.py',here/'reader.json',here/'retained-dependency.json',here/'shell-control.log',here/'replay/changes.json',here/'replay/verdict-counts.csv')}
for p in paths:lock['dispatch_files'][str(p.relative_to(work))]=sha(p)
save(here/'release.json',lock);(work/relative/'release.json').write_bytes((here/'release.json').read_bytes())
