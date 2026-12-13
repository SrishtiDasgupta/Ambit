"""Select the frozen assignment and rotate a closed project's public directory."""
import hashlib
import argparse
import json
from pathlib import Path
import re
import sys

ROOT=Path('/var/lib/ambit-final-freeze')
STORE=Path('/var/lib/ambit-option-b/trials')
PUBLIC=Path('/nfshome/ambit-projects')
ARCHIVE=Path('/nfshome/ambit-readiness-closed-projects')
OPERATOR=Path('/nfshome/ambit-operator-95475e6f/review/isc27_v4/stage_campaign/option_b')
sys.path.insert(0,str(OPERATOR))
from provision import prepare,publish
from gates import assignment as scheduled_assignment

def assignment(slot):
    schedule=json.loads((ROOT/'schedule.json').read_bytes())['slots']
    if slot in schedule:
        return scheduled_assignment(json.loads((ROOT/'schedule.json').read_bytes()), slot)[0]
    m=re.fullmatch(r'rdcontrol-[a-z0-9]+-(plain|variant)',slot)
    if not m:
        raise ValueError('Unscheduled slot')
    return dict(workflow='noaa',cohort=m[1])

def stage(slot,previous):
    global PUBLIC, ARCHIVE
    if slot.startswith('rdcontrol-'):
        # Disposable projects share storage and the provisioner with real slots.
        # Their private namespace leaves the last pilot project intact.
        group = re.fullmatch(r'rdcontrol-(fr[0-9]+)[abc]-(plain|variant)',slot)
        if not group or previous and not previous.startswith('rdcontrol-'+group[1]):
            raise ValueError('Invalid reset control sequence')
        base=Path('/nfshome/ambit-final-reset')/group[1]
        PUBLIC, ARCHIVE = base/'public', base/'closed'
        for folder in (base.parent,base,PUBLIC,ARCHIVE):
            folder.mkdir(mode=0o700,exist_ok=True)
            if folder.is_symlink() or folder.stat().st_uid or folder.stat().st_mode & 0o077:
                raise PermissionError(folder)

    rule=assignment(slot)
    if slot.startswith('h-v4-'):
        _, required = scheduled_assignment(json.loads((ROOT/'schedule.json').read_bytes()), slot)
        if required != previous:
            raise ValueError('Previous scheduled slot differs')
        if previous:
            from gates import approve
            approve(json.loads((ROOT/'schedule.json').read_bytes()), previous, json.loads((STORE/previous/'closure-approved.json').read_bytes()))
    slots=json.loads((ROOT/'schedule.json').read_bytes())['slots']
    open_slots={p.name for p in PUBLIC.iterdir() if p.name.startswith('h-v4-') or p.name.startswith('rdcontrol-')}
    if not previous and open_slots == {slot} and slot in slots:
        trial = STORE/slot
        project = PUBLIC/slot/'project'
        if ((trial/'dispatch-claimed').exists() or (Path('/var/lib/ambit-call-boundaries')/slot).exists()
                or (trial/'closure-approved.json').exists()):
            raise ValueError('Slot already attempted')
        fixture = json.loads((trial/'project.json').read_bytes())
        def digest(path):
            if path.is_symlink() or not path.is_file():
                raise ValueError(f'Unexpected fixture file {path}')
            return hashlib.sha256(path.read_bytes()).hexdigest()
        if (project.is_symlink() or (project/'inputs').is_symlink()
                or {p.name for p in project.iterdir()} != {'README.md','inputs'}
                or fixture['project'] != str(project) or fixture['flow'] != rule['workflow']
                or fixture['cohort'] != rule['cohort'] or digest(project/'README.md') != fixture['readme']
                or {p.name:digest(p) for p in (project/'inputs').iterdir()} != fixture['inputs']):
            raise ValueError('Preserved slot differs from recorded assignment')
        return fixture
    if open_slots != ({previous} if previous else set()):
        raise ValueError(f'Previous public trial directories differ: {sorted(open_slots)}')
    if previous:
        if previous != "h-v4-lammps-32":
            assignment(previous)
        if slot==previous or not (STORE/previous/'project.json').is_file():
            raise ValueError('Invalid previous trial')
        ARCHIVE.mkdir(mode=0o700,exist_ok=True)
        if ARCHIVE.is_symlink() or ARCHIVE.stat().st_uid or ARCHIVE.stat().st_mode & 0o077:
            raise PermissionError(ARCHIVE)
        if not previous.startswith('rdcontrol-') and not (STORE/previous/'closure-approved.json').is_file():
            raise ValueError('Missing previous trial closure approval')
        if (PUBLIC/previous).exists() and not (ARCHIVE/previous).exists():
            (PUBLIC/previous).rename(ARCHIVE/previous)
        if (PUBLIC/previous).exists() or not (ARCHIVE/previous).is_dir():
            raise ValueError('Previous public directory was not archived')
    if (PUBLIC/slot).exists() or (STORE/slot).exists():
        raise FileExistsError(slot)
    STORE.mkdir(mode=0o700,parents=True,exist_ok=True)
    (STORE/slot).mkdir(mode=0o700)
    publish(STORE/slot/'assignment.json',dict(flow=rule['workflow'],cohort=rule['cohort']))
    (PUBLIC/slot).mkdir(mode=0o755)
    prepare(STORE/slot,rule['workflow'],PUBLIC/slot/'project')
    return json.loads((STORE/slot/'project.json').read_bytes())

if __name__=='__main__':
    print(json.dumps(stage(*sys.argv[1:])))
