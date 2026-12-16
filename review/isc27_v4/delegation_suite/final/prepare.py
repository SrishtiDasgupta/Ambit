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
from launch_tags import decorate, registries
from suite import scope

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[3]
CONTROLLER='c3fee48005b4e11b1326f00d8d85ad40fbb63d4660b0b15306a8ebd8a060e750'
# SHA-256 from the final LAMMPS dispatch-release.json at commit 296d8cc9.
LIFECYCLE_PIN = '8312590cb9ce7f7eb18ed26873544e9f64093c2fd1b4c5ee134952a79663d7fd'


def qualification_candidate(helper: Path) -> dict:
    if hashlib.sha256(helper.read_bytes()).hexdigest() != LIFECYCLE_PIN:
        raise ValueError('staged lifecycle helper differs from the final dispatch release')
    path = REPO/'review/isc27_v4/stage_campaign/final_freeze/deployment/capture.json'
    candidate = json.loads(path.read_bytes())
    return dict(candidate, enrolled_qualification=True, trial_lifecycle_sha256=LIFECYCLE_PIN)


class FreshCalls(dict):
    def __missing__(self,name):
        call='suite-'+uuid.uuid4().hex
        self[name]=call
        return call

def save(path,data):
    with path.open('x') as out:json.dump(data,out,sort_keys=True,indent=2)

def fixture_budget(window, root, calls, missing_config):
    """Bound fixture commands, including shell quoting, separators and the V5 decoration."""
    rows = []
    for call, command, _ in cases(window, root, calls, missing_config):
        for arm, text in (('untagged',command), ('tagged',decorate(command,'a'*48,'b'*48))):
            argv = ['/bin/bash','-c',text]
            size = sum(len(arg.encode()) + 1 for arg in argv)
            # Launchers take subsets of the command. Reserve space for run-time
            # job IDs, HOME/PWD expansion and the comment wrapper's injected option.
            expansion = (len(str(root).encode()) if '$PWD' in command else 0)
            expansion += 18 if '$HOME' in command else 0
            expansion += 10 * command.count('$(cat ')
            launcher_bound = len(command.encode()) + expansion + (140 if arm=='tagged' else 12)
            bound = max(size,launcher_bound)
            if bound > 900:
                raise ValueError(f'{window}/{call}/{arm} argv bound {bound} exceeds 900 bytes')
            rows.append(dict(call=call,arm=arm,shell_argv_bytes=size,upper_bound_bytes=bound))
    return rows

def build(folder,base,tag,label,window,tagged,site_tools,missing_config,content_seeds=None):
    if hashlib.sha256(base.read_bytes()).hexdigest()!=CONTROLLER:raise ValueError('controller pin mismatch')
    import re
    if not re.fullmatch('f23e2e[0-9]+',tag) or not re.fullmatch('suite-[a-z0-9-]+-'+window.lower(),label):
        raise ValueError('invalid reservation')
    root=Path('/nfshome/ambit-projects')/label
    calls=FreshCalls()
    budgets=fixture_budget(window,root,calls,missing_config)
    folder.mkdir(mode=0o700,parents=True,exist_ok=False)
    save(folder/'argv-budget.json',budgets)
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
    seeds=content_seeds if content_seeds is not None else [secrets.token_hex(24),secrets.token_hex(24)]
    if len(seeds)!=2 or seeds[0]==seeds[1] or not all(re.fullmatch(r'[0-9a-f]{48}',s) for s in seeds):
        raise ValueError('invalid parity content seeds')
    save(folder/'operator-plan.json',dict(label=label,tag=tag,calls=calls,units=[r for r in scope() if r['window']==window],
                                          seed_a=seeds[0],seed_b=seeds[1],late_challenge=secrets.token_hex(24)))
    with zipfile.ZipFile(base) as old,zipfile.ZipFile(folder/'controls.pyz','x',zipfile.ZIP_DEFLATED) as out:
        for entry in old.infolist():
            if entry.filename!='entry.py':out.writestr(entry,old.read(entry))
        for name in ('entry.py','suite.py','fixtures.py','launch_tags.py','actor_journal.py'):
            out.write(HERE/name,name)
        for name in ('isc_campaign_shell_control.py','isc_f23_prolog_controls.py'):
            source='src/ambit/'+name
            if source not in old.namelist():out.write(REPO/source,source)
        out.writestr('public-plan.json',json.dumps(plan))
    return plan

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('folder',type=Path)
    parser.add_argument('base',type=Path)
    parser.add_argument('tag')
    parser.add_argument('label')
    parser.add_argument('window',choices=list('ABCDEF'))
    parser.add_argument('--paired-contents',type=Path)
    parser.add_argument('--tagged',action='store_true')
    ns=parser.parse_args()
    other=json.loads(ns.paired_contents.read_bytes()) if ns.paired_contents else {}
    build(ns.folder,ns.base,ns.tag,ns.label,ns.window,ns.tagged,
          Path('/opt/ambit/delegation-suite-final/tools'),Path('/etc/slurm/slurm.conf'),[other['seed_a'],other['seed_b']] if other else None)
    candidate=qualification_candidate(REPO/'src/ambit/isc_campaign_trial_lifecycle.py')
    save(ns.folder/'candidate.json',candidate)
