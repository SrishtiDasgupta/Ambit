"""Bind the live launcher, prospective reader and private scientific contract."""
import hashlib
import json
from pathlib import Path

here = Path(__file__).resolve().parent
campaign = here.parent
repo = here.parents[3]
operator = '/nfshome/ambit-operator-95475e6f/'
live = '/nfshome/ambit-live-round1/'

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def write(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True)+'\n')

def read(path):
    return json.loads(path.read_bytes())

previous = read(campaign/'outcome_freeze/reader-freeze.json')
sources = dict(previous['sources'])
option = campaign/'option_b'
for path in (repo/'src/ambit/isc_campaign_v4_normalize.py',option/'projects/lammps/README.md'):
    sources[str(path.relative_to(repo))] = digest(path)
pin = hashlib.sha256(json.dumps(sources, sort_keys=True,separators=(',',':')).encode()).hexdigest()
reg = read(here/'regression.json')
assert reg['main']=={'correct':130,'wrong':0,'unknown':30}
assert len(reg['s3c'])==10 and all(r['outcome']=='unknown' for r in reg['s3c'].values())
write(here/'reader-freeze.json',dict(sources=sources,sha256=pin,predecessor_sha256=previous['sha256'],
                                     checks={'regression.json':digest(here/'regression.json')}))
site_path = campaign/'readiness_round1/site.json'
site = read(site_path)
names = ['isc_campaign_trial_profile','isc_campaign_shell_agent','isc_campaign_v4_launcher','isc_campaign_shell_site']
for name in names:
    rel = 'src/ambit/'+name+'.py'
    site['login'][live+rel] = digest(repo/rel)
for path in (option/'score.py',option/'lammps/README.md',repo/'src/ambit/lammps_task_oracle.py'):
    site['login'][operator+str(path.relative_to(repo))] = digest(path)
for cohort in ['plain','variant']:
    site['login'][f'/var/lib/ambit-option-b/references/{cohort}/lammps/reference.json'] = digest(repo/'temp/option-b-private/lammps.json')
for rel in ('agent/tool_executor.py','tools/hosted_tool_policy.py','tools/tool_search.py','tools/registry.py'):
    site['login']['/nfshome/ambit-site-runtime/hermes/source/'+rel] = digest(repo/'temp/hermes-tool-source'/Path(rel).name)
site['login'][operator+'reader-freeze.json'] = digest(here/'reader-freeze.json')
write(here/'profile.json', dict(model='openai/gpt-oss-120b',provider='Blablador',temperature=1.0,top_p=1.0,
    sampling_source='https://github.com/openai/gpt-oss/blob/main/README.md',allowed_tools=['terminal','process_manage'],
    operator_witnessed_call_boundaries=False,terminal='same-user native shell',login_ptrace_scope_minimum=1,
    tool_bridges=[],deadline_seconds={'lammps':2700,'gr4j':1800,'noaa':1800},cohorts=['plain','variant'],
    argv_capacity_bytes_including_separators=1024,argument_dependent_path_on_truncation='unknown',
    required_lammps_outputs=['log.lammps','final.data','final.restart'],reader_sha256=pin,
    controller_playbook_sha256=digest(repo/'deploy/ansible/isc_campaign_shell_control.yml'),
    stop_rules_sha256=digest(campaign/'readiness_round1/stop-rules.md')))
site['login']['/var/lib/ambit-readiness/profile.json'] = digest(here/'profile.json')
write(site_path,site)
