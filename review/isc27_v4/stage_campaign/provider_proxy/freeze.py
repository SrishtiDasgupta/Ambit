"""Refreeze only the campaign runtime and site profile; keep the offline reader pin."""
from hashlib import sha256
import json
from pathlib import Path

here = Path(__file__).resolve().parent
repo = here.parents[3]
campaign = here.parent
def digest(path):
    return sha256(path.read_bytes()).hexdigest()

def write(path, data):
    path.write_text(json.dumps(data, sort_keys=True, indent=2) + '\n')

site_path = campaign/'readiness_round1/site.json'
site = json.loads(site_path.read_bytes())
profile = json.loads((campaign/'operator_calls/profile.json').read_bytes())
profile.update(controller_playbook_sha256=digest(repo/'deploy/ansible/isc_campaign_shell_control.yml'),
               provider_transport='localhost over AF_UNIX; supervised PID, UID, pidfd and pinned exe',
               provider_credential='/etc/ambit/provider/blablador.key',
               receipt_plugin='/opt/ambit/hermes-plugins/ambit-campaign-receipt')
live = '/nfshome/ambit-live-round1/'
pins = {live+'entry.py': digest(campaign/'option_b/entry.py')}
for name in ('isc_campaign_pinned_plugin', 'isc_campaign_provider_proxy', 'isc_campaign_shell_agent',
             'isc_campaign_call_witness', 'isc_campaign_v4_launcher', 'isc_scope_s1_live'):
    rel = 'src/ambit/'+name+'.py'
    pins[live+rel] = digest(repo/rel)
for name in ('__init__.py', 'plugin.yaml'):
    pins[profile['receipt_plugin']+'/'+name] = digest(repo/'deploy/ansible/files/ambit_campaign_receipt'/name)
pins['/etc/tmpfiles.d/ambit-provider.conf'] = sha256(b'd /run/ambit-provider 0711 root root -\n').hexdigest()
profile['provider_runtime_files'] = pins
write(here/'profile.json', profile)
site['login'].update(pins)
site['login']['/var/lib/ambit-readiness/profile.json'] = digest(here/'profile.json')
write(site_path, site)
