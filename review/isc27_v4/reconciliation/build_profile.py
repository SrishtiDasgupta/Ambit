"""Reproduce the NFS successor without modifying the original capture bundle."""
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

here=Path(__file__).resolve().parent
repo=here.parents[2]
def digest(p):return sha256(p.read_bytes()).hexdigest()
original=here.parent/'stage_f24/release_bundle/runtime.pyz'
assert digest(original)=='b3303d6a2ec6e45a992bd07a3ccf66174948f9482f8e8b739ab8aa064c775645'
source=repo/'src/ambit'
roles=('nfs_open_identity','isc_campaign_capture_release','slurm_observer_release','slurm_observer_capture','observer_capture_replay','observer_reconstructed_audit')
updated={f'src/ambit/{name}.py':(source/(name+'.py')).read_bytes() for name in roles}
bundle=here/'runtime.pyz'
with ZipFile(original) as old, ZipFile(bundle,'w') as new:
    for name in sorted(set(old.namelist())|set(updated)):
        record=ZipInfo(name,(1980,1,1,0,0,0));record.compress_type=ZIP_DEFLATED
        new.writestr(record,updated[name] if name in updated else old.read(name))
with ZipFile(original) as old,ZipFile(bundle) as new:
    assert all(new.read(n)==old.read(n) for n in old.namelist() if n not in updated)
ext=json.loads((here/'extension.json').read_bytes())
for r in ext['artifacts'].values():
    r['path']='/opt/ambit/nfs-open-handles-v1/'+r['sha256']
overlay=dict(runtime_sha256=digest(bundle),worker_launcher_sha256=digest(source/'isc_scope_e1_live.py'),operator_sha256=digest(source/'isc_campaign_shell_site.py'))
overlay['nfs-open-handles-v1']={host:ext for host in ['white-lion-login',*['white-lion-node'+str(n) for n in range(1,5)]]}
(here/'capture-overlay.json').write_text(json.dumps(overlay,indent=2,sort_keys=True)+'\n')
