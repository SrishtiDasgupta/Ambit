"""Rebuild the candidate from the deployed site bundle and verify every retained member."""
import hashlib
import io
import json
from pathlib import Path
import subprocess
import zipfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
BASE='33d782ec'
CAMPAIGN='review/isc27_v4/stage_campaign'


def git_file(name):
    return subprocess.check_output(['git','-C',str(ROOT),'show',f'{BASE}:{name}'])


def build():
    raw=git_file(CAMPAIGN+'/round4/controls.pyz')
    prior=json.loads(git_file(CAMPAIGN+'/round1/handoff/profile.json'))
    pin=hashlib.sha256(raw).hexdigest()
    if prior['controller_bundle_sha256']!=pin:raise ValueError('prior site bundle pin differs')
    changes={'src/ambit/isc_campaign_trial_profile.py','src/ambit/isc_campaign_shell_agent.py'}
    dest=HERE/'controls.pyz'
    with zipfile.ZipFile(io.BytesIO(raw)) as archive, zipfile.ZipFile(dest,'w') as package:
        if not changes.issubset(archive.namelist()):raise ValueError('missing budget modules')
        for item in archive.infolist():
            content=(ROOT/item.filename).read_bytes() if item.filename in changes else archive.read(item)
            package.writestr(item,content)
    with zipfile.ZipFile(io.BytesIO(raw)) as original,zipfile.ZipFile(dest) as new:
        differing={k for k in original.namelist() if original.read(k)!=new.read(k)}
        if differing!=changes or original.namelist()!=new.namelist():raise ValueError('unexpected controller changes')
    return dict(predecessor_revision=BASE,predecessor_sha256=pin,controller_bundle_sha256=hashlib.sha256(dest.read_bytes()).hexdigest(),
                replaced_members=sorted(changes),agent_seconds=3600,partition_minutes=20)


if __name__=='__main__':
    (HERE/'controller-profile.json').write_text(json.dumps(build(),indent=2)+'\n')
