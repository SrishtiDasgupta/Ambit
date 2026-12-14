"""Create the multi-step lock once from a clean, qualified source tree."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

HERE=Path(__file__).resolve().parents[1]
REPO=HERE.parents[2]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest():
    receipt=json.loads((HERE/'qualification/attestation.json').read_bytes())
    expected={'noaa':1800,'gr4j':1800,'lammps':2700}
    checks=receipt['qualification']
    if (len(checks)!=3 or {r['workflow'] for r in checks}!=set(expected)
            or not all(r['passed'] and 0<r['elapsed_seconds']<expected[r['workflow']] for r in checks)
            or not receipt['private_workspace_inaccessible']):
        raise ValueError('science or isolation qualification failed')
    if digest(HERE/'operator/check.py')!=receipt['private_sha256']['check.py']:
        raise ValueError('checker differs from qualification')
    inventory_path=HERE/'operator/public-inventory.json'
    if digest(inventory_path)!=receipt['public_inventory_sha256']: raise ValueError('fixture manifest differs')
    for flow,inputs in json.loads(inventory_path.read_bytes()).items():
        for name,pin in inputs.items():
            path=HERE/'public'/flow/name
            if flow=='noaa' and name.startswith('inputs/'): continue
            if digest(path)!=pin: raise ValueError(f'public contract changed: {path}')
    schedule=json.loads((HERE/'schedule.json').read_bytes())
    for i in range(1,4):
        rows=[r for r in schedule['slots'] if r['round']==i]
        order=sorted(expected,key=lambda flow:hashlib.sha256(f"{schedule['seed']}/{i}/{flow}".encode()).digest())
        if [r['workflow'] for r in rows]!=order: raise ValueError('schedule differs from draw')
    if len(schedule['slots'])!=9 or len({r['slot'] for r in schedule['slots']})!=9:
        raise ValueError('schedule length or duplicate slot')
    def git(*args):
        return subprocess.check_output(['git','-C',str(REPO),*args],text=True).strip()
    directory=str(HERE.relative_to(REPO))
    if git('status','--porcelain','--',directory): raise ValueError('commit review materials first')
    tracked=git('ls-files','--',directory).splitlines()
    prompt=REPO/'review/isc27_v4/stage_campaign/option_b/prompt.txt'
    return dict(source_revision=git('rev-parse','HEAD'),population='multi-step',deadlines_seconds=expected,
                lammps_time_limit_minutes=20,prior_site_release='33d782ec',prompt_sha256=digest(prompt),
                site_release_manifest_sha256=hashlib.sha256(subprocess.check_output(
                    ['git','-C',str(REPO),'show','33d782ec:review/isc27_v4/stage_campaign/final_freeze/release.json'])).hexdigest(),
                files={name:digest(REPO/name) for name in tracked},protected_references=receipt['private_sha256'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination',type=Path)
    args=parser.parse_args()
    lock=manifest()
    with args.destination.open('x') as stream:
        json.dump(lock,stream,indent=2,sort_keys=True)
        stream.write('\n')
