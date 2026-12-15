"""Publish the selected frozen fixture after verifying predecessor closure."""
import hashlib
import json
from pathlib import Path
import sys
from gates import assignment,approve

def stage_final(slot,previous):
    here=Path(__file__).resolve().parent
    schedule=json.loads((here/'schedule.json').read_bytes())
    entry,prior=assignment(schedule,slot)
    if prior!=previous:raise ValueError('Predecessor differs')
    trials=Path('/var/lib/ambit-option-b/trials')
    public=Path('/nfshome/ambit-projects')
    archive=Path('/nfshome/ambit-readiness-closed-projects')
    if archive.is_symlink() or archive.stat().st_uid or archive.stat().st_mode & 0o077:
        raise PermissionError(archive)
    transition = schedule.get('reviewed_incomplete', {}).get(slot)
    if transition is None:
        approve(schedule,prior,json.loads((trials/prior/'closure-approved.json').read_bytes()))
    else:
        disposition = (trials/prior/'reviewed-incomplete.json').read_bytes()
        if hashlib.sha256(disposition).hexdigest() != transition:
            raise ValueError('Predecessor review digest differs')
        reviewed = json.loads(disposition)
        if (reviewed['trial'], reviewed['successor'], reviewed['capture_lifecycle_complete']) != (prior, slot, False):
            raise ValueError('Predecessor review does not authorize this transition')
    if sorted(p.name for p in public.glob('h-v4-*'))!=[prior] or (archive/prior).exists():
        raise ValueError('Active project differs from closed predecessor')
    target=trials/slot
    holder=public/slot
    if target.exists() or holder.exists():raise FileExistsError(slot)
    target.mkdir(mode=0o700)
    holder.mkdir(mode=0o700)
    if entry['family']=='ordinary':
        operator=Path('/nfshome/ambit-operator-95475e6f/review/isc27_v4/stage_campaign/option_b')
        sys.path.insert(0,str(operator))
        from provision import prepare,publish
        publish(target/'assignment.json',dict(flow=entry['workflow'],cohort=entry['cohort']))
        prepare(target,entry['workflow'],holder/'project')
        fixture=json.loads((target/'project.json').read_bytes())
        if fixture['readme']!=entry['readme_sha256'] or fixture['prompt']!=entry['prompt_sha256']:
            raise ValueError('Frozen project content differs')
    else:
        from fixtures import stage
        custody=Path('/var/lib/ambit-multistep-releases')/entry['workload_sha256']
        inventory=custody/'public-inventory.json'
        fixture=stage(custody,holder/'project',entry['workflow'],json.loads(inventory.read_bytes()))
        fixture.update(workload_sha256=custody.name,inventory_sha256=hashlib.sha256(inventory.read_bytes()).hexdigest())
        (target/'project.json').write_text(json.dumps(fixture))
        (target/'assignment.json').write_text(json.dumps(entry))
    (public/prior).rename(archive/prior)
    holder.chmod(0o755)
    print(json.dumps(fixture))

if __name__=='__main__':stage_final(*sys.argv[1:])
