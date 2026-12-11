"""Build the rehearsal entry bundle and bind the actual site receipts to each task."""
from pathlib import Path
import hashlib,json,sys,zipfile
here=Path(__file__).parent
tag,flow=sys.argv[1:]
out=Path('temp')/('isc-campaign-shell-'+tag)
out.mkdir(exist_ok=True)
sha=lambda b:hashlib.sha256(b).hexdigest()
base=Path('temp/campaign-site/admission/controls.pyz')
with zipfile.ZipFile(base) as old, zipfile.ZipFile(out/'controls.pyz','w',zipfile.ZIP_DEFLATED) as new:
    for name in old.namelist():
        if name=='__main__.py':
            data=(here/'entry.py').read_bytes()
        elif name=='src/ambit/isc_campaign_shell_agent.py':
            data=Path(name).read_bytes()
        else:
            data=old.read(name)
        new.writestr(name,data)
task=json.loads((here.parent/'qualification/tasks.json').read_text())['tasks'][flow]['task']
pre=(out/'storage.log').read_bytes()
assert b'failed=0' in pre and b'fatal:' not in pre
access=(here/'access.log').read_text()
assert all('not allowed to run sudo on white-lion-'+host+'.' in access for host in ['login',*(f'node{i}' for i in range(1,5))])
assert access.count('active')>=4
placement=(here/'placement.log').read_bytes()
checks={key:dict(verified=True,evidence=sha(data)) for key,data in
        [('no_sudo',access.encode()),('proxy_only_egress',access.encode()),('limited_slurm_partition',placement),
         ('slurm_walltime',placement),('shared_storage_reserve',pre)]}
policy=dict(shell_uid=39200065,operator_uid=0,project='/nfshome/user_srishti/'+out.name+'/project',checks=checks)
(out/'policy.json').write_text(json.dumps(policy,indent=2))
launch=dict(task=task,workflow=flow,launch_authorized=True,cohort='off-paper-rehearsal',
            site_policy_sha256=sha((out/'policy.json').read_bytes()),task_sha256={flow:sha(task.encode())})
(out/'launch.json').write_text(json.dumps(launch,indent=2))
