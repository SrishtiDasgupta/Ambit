"""Generate fresh operator-only manifests and a model-free controller bundle."""
from __future__ import annotations
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import secrets
import sys
import uuid
import zipfile
from fixtures import cases
from launch_tags import registries
from suite import scope

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[3]
CONTROLLER='c3fee48005b4e11b1326f00d8d85ad40fbb63d4660b0b15306a8ebd8a060e750'
class FreshCalls(dict):
    def __missing__(self,name):
        call='suite-'+uuid.uuid4().hex
        self[name]=call
        return call

def save(path,data):
    with path.open('x') as out:json.dump(data,out,sort_keys=True,indent=2)

def build(folder,base,tag,label,window,tagged,site_tools,missing_config):
    if hashlib.sha256(base.read_bytes()).hexdigest()!=CONTROLLER:raise ValueError('controller pin mismatch')
    import re
    if not re.fullmatch('f23e2e[0-9]+',tag) or not re.fullmatch('suite-[a-z0-9-]+-'+window.lower(),label):
        raise ValueError('invalid reservation')
    folder.mkdir(mode=0o700,parents=True,exist_ok=False)
    root=Path('/nfshome/ambit-projects')/label
    calls=FreshCalls()
    cases(window,root,calls,missing_config)
    issued=registries(calls.values()) if tagged else {}
    for view,tokens in issued.items():
        dest=folder/view
        dest.mkdir(mode=0o700)
        save(dest/'issued.json',tokens)
    tags={call:{} for call in calls.values()}
    for view,tokens in issued.items():
        for token,call in tokens.items():
            tags[call]['env_token' if view=='V5-env' else 'comment_token']=token
    plan=dict(window=window,workdir=str(root),launch='isc-campaign-shell-'+tag,calls=calls,
              tagged=tagged,tags=tags,site_tools=str(site_tools),missing_config=str(missing_config))
    save(folder/'operator-plan.json',dict(label=label,tag=tag,calls=calls,units=[r for r in scope() if r['window']==window],
                                          seed_a=secrets.token_hex(24),seed_b=secrets.token_hex(24)))
    with zipfile.ZipFile(base) as old,zipfile.ZipFile(folder/'controls.pyz','x',zipfile.ZIP_DEFLATED) as out:
        for entry in old.infolist():
            if entry.filename!='entry.py':out.writestr(entry,old.read(entry))
        for name in ('entry.py','suite.py','fixtures.py','launch_tags.py'):
            out.write(HERE/name,name)
        for name in ('isc_campaign_shell_control.py','isc_f23_prolog_controls.py'):
            source='src/ambit/'+name
            if source not in old.namelist():out.write(REPO/source,source)
        out.writestr('public-plan.json',json.dumps(plan))
    return plan
