"""Bind the revised dispatch to the previously reviewed proxy and reader."""
import hashlib
import json
import tempfile
from bundle import build
from pathlib import Path

here = Path(__file__).resolve().parent
campaign = here.parents[1]
repo = here.parents[4]
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def write(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True)+'\n')

profile = json.loads((campaign/'provider_proxy/profile.json').read_bytes())
site_path = campaign/'readiness_round1/site.json'
site = json.loads(site_path.read_bytes())
for name in ('isc_scope_s1_live','isc_scope_e1_live','isc_campaign_trial_lifecycle','isc_campaign_shell_site','hermes_science_trial'):
    rel = 'src/ambit/'+name+'.py'
    pin = digest(repo/rel)
    key = '/nfshome/ambit-live-round1/'+rel
    profile['provider_runtime_files'][key] = pin
    site['login'][key] = pin
key = '/nfshome/ambit-live-round1/entry.py'
profile['provider_runtime_files'][key] = site['login'][key] = digest(campaign/'option_b/entry.py')
profile['controller_playbook_sha256'] = digest(repo/'deploy/ansible/isc_campaign_shell_control.yml')
profile['dispatch_files'] = {str(p.relative_to(repo)):digest(p) for p in (
    here/'run.sh',here/'prepare.py',here/'bundle.py',here.parent/'dispatch.yml',
    campaign/'readiness_round1/prepare.py',campaign/'option_b/placement.py',campaign/'option_b/prompt.txt')}
with tempfile.TemporaryDirectory() as work:
    package = Path(work)/'controls.pyz'
    build(package)
    profile['controller_bundle_sha256'] = digest(package)
write(here/'profile.json',profile)
site['login']['/var/lib/ambit-readiness/profile.json'] = digest(here/'profile.json')
site['login']['/var/lib/ambit-readiness/prepare.py'] = digest(campaign/'readiness_round1/prepare.py')
write(site_path,site)
