"""Read sealed trial evidence with the installed operator-mode campaign reader."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
from src.ambit import isc_campaign_public_inputs
import sys
import tarfile

from src.ambit.isc_campaign_shell_index import read_groups
from src.ambit.isc_campaign_v4_normalize import normalize
from src.ambit.isc_campaign_v4_analysis import score, SCORED_QUESTIONS

from gates import project_result
from src.ambit.isc_launcher_guard import POLICY, reader_policy
from src.ambit.isc_campaign_call_witness import private_path

slot = sys.argv[1]
trial = Path('/var/lib/ambit-option-b/trials')/slot
root = Path('/nfshome/ambit-round1-sealed')/slot
if root.stat().st_uid or root.stat().st_mode & 0o077:
    raise PermissionError(root)


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    with path.open('rb') as f:
        h = hashlib.sha256()
        for data in iter(lambda:f.read(1 << 20), b''):
            h.update(data)
        return h.hexdigest()


manifest = dict(files={}, archives=[], calls={}, jobs={}, unmatched=[], shared_filesystem_roots=['/nfshome'])
def retain(name, data):
    path = root/name
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_bytes()!=data:
        raise ValueError(f'Sealed input differs: {name}')
    if not path.exists():
        with path.open('xb') as stream:
            stream.write(data)
        path.chmod(0o400)
    manifest['files'][name] = {'sha256':digest(path)}


fixture = read(trial/'project.json')
retain('project.json',(trial/'project.json').read_bytes())
metadata = dict(policy_reader="worker-window-v1",id=slot, launcher_binding_policy=POLICY, workflow=fixture['flow'], cohort=fixture['cohort'])
launch_path = root/'operator/launch.json'
if not launch_path.exists():
    launch_path = Path('/run/ambit-launches')/('isc-campaign-shell-'+sys.argv[2])/'launch.json'
if launch_path.exists():
    private_path(launch_path)
    launch_data = launch_path.read_bytes()
    launch = json.loads(launch_data)
    if launch.get('slot') != slot or launch.get('launcher_binding_policy') != POLICY:
        raise ValueError('Launch declaration does not match trial')
    if 'reader_policy' in launch:
        metadata['reader_policy'] = reader_policy(launch)
        retain('operator/launch.json', launch_data)
elif not (root/'trial.json').exists():
    raise ValueError('Missing operator launch declaration for new closure')
retain('trial.json',json.dumps(metadata).encode())
sidecar = dict(receipts=[],inventories=[],windows={},coverage={})
host_archive_pins = {}
for host in ('white-lion-login',*(f'white-lion-node{i}' for i in range(1,5))):
    name = f'operator/{host}.json'
    private_path(root/name)
    retain(name,(root/name).read_bytes())
    catalog = read(root/name)
    if catalog['host'] != host or catalog['tag'] != sys.argv[2]:
        raise ValueError('Catalog scope mismatch')
    if "prefix_sha256" in catalog["window"]:
        prefix_name = f"operator/{host}.prefix.json"
        private_path(root/prefix_name)
        if digest(root/prefix_name) != catalog["window"]["prefix_sha256"]:
            raise ValueError("Sealed site prefix catalog digest mismatch")
        manifest["files"][prefix_name] = {"sha256": catalog["window"]["prefix_sha256"]}
    host_archive_pins[host] = catalog['archive_sha256']
    sidecar['receipts'].extend(catalog['receipts'])
    sidecar['inventories'].extend(catalog['inventories'])
    sidecar['windows'][host] = catalog['window']
    sidecar['coverage'][host] = {k:catalog[k] for k in ('archive_sha256','receipt_sha256','scopes')}
retain('operator/launcher-evidence.json', json.dumps(sidecar, sort_keys=True).encode())
for name in ('site.json', 'input-objects.json'):
    retain(name,(trial/name).read_bytes())
readme = Path(isc_campaign_public_inputs.__file__).resolve().parents[2]/'review/isc27_v4/stage_campaign/option_b/projects'/fixture['flow']/'README.md'
if digest(readme) != fixture['readme']:
    raise ValueError('Public declaration pin mismatch')
retain('declarations/README.md', readme.read_bytes())
jobs = read(trial/'accounting/window.json')['jobs']
stops = []
for item in jobs:
    job = item['job']
    assert job.isdecimal()
    if item['partition']!='ambit':
        stops.append('job outside campaign partition: '+job)
    allocated = item['nodes'] not in ('','None assigned','(null)','Unknown')
    hosts=subprocess.check_output(['scontrol','show','hostnames',item['nodes']],text=True).splitlines() if allocated else []
    env=trial/'accounting'/(job+'.env-vars')
    try:
        private_path(env)
    except (FileNotFoundError, PermissionError):
        pass  # The prospective reader records unavailable environment evidence for this job.
    else:
        if env.is_file():
            retain('operator/job-environment/'+job+'.env-vars', env.read_bytes())
    workdir=trial/'accounting'/(job+'.workdir')
    if workdir.is_file():
        retain('scheduler/'+job+'.workdir',workdir.read_bytes())
    script='scheduler/'+job+'.batch-script'
    retain(script,(trial/'accounting'/(job+'.batch-script')).read_bytes())
    name='scheduler/'+job+'.psv'
    retain(name,(trial/'accounting'/(job+'.steps')).read_bytes())
    manifest['jobs'][job]=dict(hosts=hosts,allocated=allocated,sacct=name,batch_script=script,scontrol=[])

scopes=set()
for host in ('white-lion-login',*(f'white-lion-node{i}' for i in range(1,5))):
    path=root/(host+'-evidence.tar.gz')
    archive_sha=digest(path)
    if host_archive_pins[host] != archive_sha:
        raise ValueError('Catalog archive mismatch')
    with tarfile.open(path) as tar:
        def data(name):
            item=tar.getmember(name)
            if not item.isfile(): raise ValueError(name)
            return tar.extractfile(item).read()
        qual=json.loads(data('qualification.json'))
        if host=='white-lion-login':
            retain('shell-receipts.json',data('harness/shell-receipts.json'))
            retain('journal/hermes-outcome.json',data('harness/journal/hermes-outcome.json'))
            manifest['calls'],issues=read_groups(root/'shell-receipts.json')
            terminal=qual['controller_rc']
            targets={None: ''}
        else:
            targets={job:'job-'+job for job in qual['observed']}
        for job,folder in targets.items():
            manifest['archives'].append(dict(host=host,job=job,directory=folder,path=path.name,sha256=archive_sha))
            if job:
                scopes.add((job,host))
                ref=f'scheduler/{job}-{host}.scontrol'
                retain(ref,data(folder+'/scontrol.txt'))
                if job not in manifest['jobs']:
                    stops.append('observed job absent from Slurm window: '+job)
                else:
                    manifest['jobs'][job]['scontrol'].append(ref)
for job,item in manifest['jobs'].items():
    for host in item['hosts']:
        if (job,host) not in scopes:
            reason='Missing job-host archive: '+job+' '+host
            stops.append(reason)
            manifest['unmatched'].append({'kind':'native','item':job+' '+host,'reason':'Archive terminal missing'})
manifest['proxy'] = {}
for host in ('white-lion-login', *(f'white-lion-node{i}' for i in range(1,5))):
    folder = 'proxy/' + host
    begin = read(root/folder/'begin.json')
    end = read(root/folder/'end.json')
    log = root/folder/'access.log'
    assert begin['host']==end['host']==host and begin['boot']==end['boot'] and end['policy_stable']
    assert not begin['issues'] and not end['issues']
    assert digest(log)==end['access_log']['sha256']
    assert log.stat().st_size==end['access_log']['end']-end['access_log']['begin']
    for phase in ('begin','end'):
        retain(folder+'/'+phase+'.json',(root/folder/(phase+'.json')).read_bytes())
        assert digest(root/folder/(phase+'-squid.conf'))==end['policy_sha256']==begin['policy_sha256']
    manifest['proxy'][host] = dict(status='retained',access_log=folder+'/access.log',
                                policy=folder+'/end-squid.conf',witness=folder+'/end.json')
manifest_path=root/'manifest.json'
manifest_path.write_text(json.dumps(manifest,sort_keys=True))
decoded=normalize(root,manifest,operator_journal=Path('/var/lib/ambit-call-boundaries')/slot/'events.jsonl',checker_root=Path('/var/lib/ambit-option-b'))
stops.extend(decoded['source_failures'])
scores=score([u for u in decoded['question_units'] if u['question'] in SCORED_QUESTIONS], questions=SCORED_QUESTIONS)
outcome=read(root/'journal/hermes-outcome.json')
result=dict(slot=slot,jobs=jobs,controller_rc=terminal,stop_events=stops,fixture=fixture['cohort'],
            termination={k:outcome.get(k) for k in ('completed','interrupted','failed','turn_exit_reason')},
            **project_result(decoded, scores),call_statuses=dict(Counter(v['status'] for v in decoded['calls'].values())),
            launcher_coverage=sidecar['coverage'],bindings=decoded.get('bindings',[]),mode=decoded['boundary_mode'])
result['job_graph'] = decoded['job_graph']
result['actual_reader'] = {
    name: hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest()
    for name, module in sys.modules.items()
    if name.startswith('src.ambit.') and getattr(module, '__file__', None)
}
result['input_manifest_sha256'] = hashlib.sha256((root/'manifest.json').read_bytes()).hexdigest()
(root/'reader.json').write_text(json.dumps(result,sort_keys=True))
print(json.dumps(dict(jobs=len(jobs),rows=len(scores['rows']),mode=result['mode'],stops=stops)))
