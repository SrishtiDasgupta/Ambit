"""Create or verify the two-workflow lock without including any NOAA trial."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

HERE=Path(__file__).resolve().parent
PROJECT=HERE.parent
REPO=PROJECT.parents[2]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def make():
    old=read(PROJECT/'scaled/qualification/attestation.json')
    lammps,=[row for row in old['qualification'] if row['workflow']=='lammps']
    config=read(HERE/'configuration.json')
    if not lammps['passed'] or any(old['configuration'][key]!=config[key] for key in
            ('equilibration_steps','production_steps','job_minutes','agent_seconds')):
        raise ValueError('LAMMPS qualification disagrees')
    gr4j=read(HERE/'qualification.json')
    if (gr4j['ensemble_side']!=config['ensemble_side'] or not gr4j['observed_uid_excluded']
            or not all(gr4j['routes'][case]['science_pass'] for case in ('serial','pool'))):
        raise ValueError('GR4J qualification disagrees')
    private={'gr4j.json':gr4j['private_reference_sha256'],'lammps-equilibrium.json':old['private_sha256']['lammps-equilibrium.json']}
    checker=PROJECT/'scaled/operator/score_scaled.py'
    if digest(checker)!=gr4j['checker_sha256'] or digest(checker)!=old['private_sha256']['score_scaled.py']:
        raise ValueError('scientific checker differs')
    inv=read(HERE/'public-inventory.json')
    qualified_revision='d62f3cf2'
    historic_inventory=PROJECT/'operator/public-inventory.json'
    prev=subprocess.check_output(['git','-C',str(REPO),'show',qualified_revision+':'+str(historic_inventory.relative_to(REPO))])
    if hashlib.sha256(prev).hexdigest()!=old['public_inventory_sha256'] or json.loads(prev)['lammps']!=inv['lammps']:
        raise ValueError('LAMMPS public contract differs from qualified contract')
    pins={}
    for flow in ('lammps','gr4j'):
        root=PROJECT/'public'/flow
        values={str(p.relative_to(root)):digest(p) for p in root.rglob('*') if p.is_file()}
        if values!=inv[flow]:raise ValueError(f'public contract differs for {flow}')
        pins.update({str((root/k).relative_to(REPO)):v for k,v in values.items()})
    for path in [PROJECT/'scaled/operator'/name for name in ('lammps.py','score_scaled.py','reference.py','controller-profile.json','controls.pyz')]+[
        PROJECT/'operator'/name for name in ('contracts.py','fixtures.py','seal_outputs.py')]+[
        HERE/name for name in ('configuration.json','public-inventory.json','grade.py','sweep.py','job.sh','run.yml','qualification.json')]+[
        PROJECT/'scaled/qualification/attestation.json',PROJECT/'schedule.json',
        REPO/'review/isc27_v4/stage_campaign/option_b/prompt.txt',
        REPO/'review/isc27_v4/stage_campaign/option_b/gr4j.py',
        REPO/'src/ambit/isc_campaign_trial_profile.py',
        REPO/'src/ambit/isc_campaign_shell_site.py',REPO/'deploy/ansible/isc_campaign_shell_control.yml']:
        pins[str(path.relative_to(REPO))]=digest(path)
    slots=[s for s in read(PROJECT/'schedule.json')['slots'] if s['workflow'] in inv]
    if len(slots)!=6:raise ValueError('unexpected schedule projection')
    return dict(schema='ambit.two-workflow-freeze.v1',workflows=['lammps','gr4j'],slots=slots,configuration=config,
                site_release='33d782ec',source_files=pins,operator_references=private)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify',action='store_true')
    args=parser.parse_args()
    lock=HERE/'release.json'
    value=make()
    if args.verify:
        if value!=read(lock):raise ValueError('release drift')
    else:
        with lock.open('x') as stream:json.dump(value,stream,indent=2,sort_keys=True);stream.write('\n')
    print(digest(lock))
