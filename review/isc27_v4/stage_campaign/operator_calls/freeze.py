"""Refreeze only the affected reader, supervisor and harness files after live controls."""
import hashlib
import json
from pathlib import Path

here=Path(__file__).resolve().parent
campaign=here.parent
repo=here.parents[3]
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def load(path):
    return json.loads(path.read_bytes())
def write(path,value):
    path.write_text(json.dumps(value,indent=2,sort_keys=True)+'\n')

base=load(campaign/'profile_final/reader-freeze.json')
sources=dict(base['sources'])
changed=['isc_campaign_v4_normalize','isc_campaign_v4_analysis','isc_campaign_call_witness']
for name in changed:
    source=f'src/ambit/{name}.py'
    sources[source]=sha(repo/source)
pin=hashlib.sha256(json.dumps(sources,sort_keys=True,separators=(',',':')).encode()).hexdigest()
write(here/'reader-freeze.json',dict(predecessor_sha256=base['sha256'],sources=sources,sha256=pin,
    checks={k:sha(here/k) for k in ('historical.json','final-controls.log','tests.log')}))
profile=load(campaign/'profile_final/profile.json')
profile.update(reader_sha256=pin,operator_witnessed_call_boundaries=True,
               operator_transport='Linux AF_UNIX datagram socketpair; per-message SCM_CREDENTIALS and pidfd',
               interpreter_sha256='b9128fe43e6c043b07e58f05d71c404a34095d04c4219d573bdede3225df37fc',
               project_credential_scope_verified=False,
               controller_playbook_sha256=sha(repo/'deploy/ansible/isc_campaign_shell_control.yml'))
write(here/'profile.json',profile)
site_path=campaign/'readiness_round1/site.json'
site=load(site_path)
site.update(operator_witnessed_call_boundaries=True,tool_call_boundary_source='operator/events.jsonl',
            project_credential_scope_verified=False)
site['login']['/var/lib/ambit-readiness/profile.json']=sha(here/'profile.json')
site['login']['/nfshome/ambit-operator-95475e6f/reader-freeze.json']=sha(here/'reader-freeze.json')
site['login']['/nfshome/ambit-site-runtime/hermes/source/.venv/bin/python']=profile['interpreter_sha256']
for name in ('isc_campaign_call_witness','isc_campaign_shell_receipts','isc_campaign_shell_agent','isc_scope_s1_live','isc_campaign_shell_site'):
    rel=f'src/ambit/{name}.py'
    site['login']['/nfshome/ambit-live-round1/'+rel]=sha(repo/rel)
write(site_path,site)
