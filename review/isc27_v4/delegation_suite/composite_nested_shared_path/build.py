import hashlib
import json
from pathlib import Path
import secrets
import sys
import uuid
import zipfile

HERE=Path(__file__).resolve().parent
SUITE=HERE.parent/'final'
REPO=HERE.parents[3]
sys.path.insert(0,str(SUITE))
from prepare import qualification_candidate, CONTROLLER, save
from qualify_g import verify_freeze
from run_suite import BASE
from launch_tags import registries

def build(tag,label,tagged,seed):
    verify_freeze()
    if hashlib.sha256(BASE.read_bytes()).hexdigest()!=CONTROLLER:
        raise ValueError('controller freeze mismatch')
    folder=REPO/'temp'/('isc-campaign-shell-'+tag)
    folder.mkdir(mode=0o700)
    calls={k:'suite-'+uuid.uuid4().hex for k in ('A','B','C')}
    tags={c:{} for c in calls.values()}
    for v,registry in (registries(calls.values()) if tagged else {}).items():
        (folder/v).mkdir(mode=0o700)
        save(folder/v/'issued.json',registry)
        for token,c in registry.items():
            tags[c]['env_token' if v=='V5-env' else 'comment_token']=token
    plan=dict(window='composite_nested_shared_path',workdir='/nfshome/ambit-projects/'+label,launch=folder.name,calls=calls,
              tagged=tagged,tags=tags,site_tools='/opt/ambit/delegation-suite-final/tools',missing_config='/etc/slurm/slurm.conf')
    save(folder/'operator-plan.json',dict(label=label,tag=tag,calls=calls,units=json.loads((HERE/'scope.json').read_bytes())['units'],
        seed_a=seed,seed_b=secrets.token_hex(24),late_challenge=secrets.token_hex(24)))
    with zipfile.ZipFile(BASE) as old,zipfile.ZipFile(folder/'controls.pyz','x',zipfile.ZIP_DEFLATED) as out:
        for entry in old.infolist():
            if entry.filename!='entry.py':
                out.writestr(entry,old.read(entry))
        for name in ['entry.py','actor_journal.py','launch_tags.py']:
            out.write(SUITE/name,name)
        for name in ['src/ambit/isc_campaign_shell_control.py','src/ambit/isc_f23_prolog_controls.py']:
            if name not in old.namelist():
                out.write(REPO/name,name)
        out.write(HERE/'fixtures.py','fixtures.py')
        out.writestr('public-plan.json',json.dumps(plan))
    save(folder/'candidate.json',qualification_candidate(REPO/'src/ambit/isc_campaign_trial_lifecycle.py'))
    return folder,plan
