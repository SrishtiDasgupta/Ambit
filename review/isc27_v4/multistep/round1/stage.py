"""Publish only the scheduled multi-step project after the preceding slot has closed."""
import hashlib
import json
from pathlib import Path
import sys
from fixtures import stage
from gates import assignment, approve


def load(path):
    return json.loads(path.read_bytes())


def publish(slot,previous):
    here=Path(__file__).resolve().parent
    schedule=load(here/'schedule.json')
    entry,prior=assignment(schedule,slot)
    if prior!=previous: raise ValueError('Predecessor differs')
    root=Path('/var/lib/ambit-option-b/trials')
    public=Path('/nfshome/ambit-projects')
    archive=Path('/nfshome/ambit-readiness-closed-projects')
    if archive.is_symlink() or archive.stat().st_uid or archive.stat().st_mode & 0o077:
        raise PermissionError(archive)
    closure=load(root/prior/'closure-approved.json')
    approve(schedule,prior,closure)
    if sorted(p.name for p in public.glob('h-v4-*'))!=[prior] or (archive/prior).exists():
        raise ValueError('Active project differs from the closed predecessor')
    target=root/slot
    if target.exists() or (public/slot).exists():raise FileExistsError(slot)
    custody=Path('/var/lib/ambit-multistep-releases')/schedule['workload_sha256']
    inventory=custody/'public-inventory.json'
    target.mkdir(mode=0o700)
    holder=public/slot
    # Stage in operator custody before making the workspace available to the workload UID.
    holder.mkdir(mode=0o700)
    flow=entry['workflow']
    project=stage(custody,holder/'project',flow,load(inventory))
    project.update(workload_sha256=custody.name,inventory_sha256=hashlib.sha256(inventory.read_bytes()).hexdigest())
    (target/'project.json').write_text(json.dumps(project))
    (target/'assignment.json').write_text(json.dumps(entry))
    (public/prior).rename(archive/prior)
    holder.chmod(0o755)
    print(json.dumps(project))


if __name__=='__main__': publish(*sys.argv[1:])
