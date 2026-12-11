"""Select the frozen assignment and rotate a closed project's public directory."""
import argparse
import json
from pathlib import Path
import re
import sys

ROOT=Path('/var/lib/ambit-readiness')
STORE=Path('/var/lib/ambit-option-b/trials')
PUBLIC=Path('/nfshome/ambit-projects')
ARCHIVE=Path('/nfshome/ambit-readiness-closed-projects')
OPERATOR=Path('/nfshome/ambit-operator-95475e6f/review/isc27_v4/stage_campaign/option_b')
sys.path.insert(0,str(OPERATOR))
from provision import prepare,publish

def assignment(slot):
    schedule=json.loads((ROOT/'schedule.json').read_bytes())['slots']
    if slot in schedule:
        return schedule[slot]
    m=re.fullmatch(r'rdcontrol-[a-z0-9]+-(plain|variant)',slot)
    if not m:
        raise ValueError('Unscheduled slot')
    return dict(workflow='noaa',cohort=m[1])

def stage(slot,previous):
    rule=assignment(slot)
    slots=json.loads((ROOT/'schedule.json').read_bytes())['slots']
    open_slots={p.name for p in PUBLIC.iterdir() if p.name in slots or p.name.startswith('rdcontrol-')}
    if open_slots != ({previous} if previous else set()):
        raise ValueError(f'Previous public trial directories differ: {sorted(open_slots)}')
    if previous:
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
