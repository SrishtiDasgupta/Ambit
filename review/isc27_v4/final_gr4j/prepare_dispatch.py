"""Materialize GR4J dispatch from the frozen natural controller and suite worker lifetime."""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
WORK = ROOT/'temp/final-gr4j-dispatch'
OLD = ROOT/'temp/final-lammps-dispatch'
DEP = Path('review/isc27_v4/stage_campaign/final_freeze/deployment')
D = WORK/DEP
RELEASE = Path('review/isc27_v4/multistep/round1/release.json')
REMOTE = '/var/lib/ambit-final-gr4j'
READER = REMOTE+'/reader-73d4baa7'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def save(path,value):
    path.write_text(json.dumps(value,indent=2,sort_keys=True)+'\n')


def check_lifecycle(helper, dispatch_pin, candidate, overlays):
    effective = dict(candidate)
    for overlay in overlays:
        effective.update(overlay)
    if (effective.get('capture_scope') != 'observed-uid' or
            effective.get('trial_lifecycle_sha256') != dispatch_pin or sha(helper) != dispatch_pin):
        raise ValueError('Host candidate and dispatch must both pin the staged lifecycle helper')


def update_lifecycle_candidate(work, amendment):
    path = work / DEP / 'capture.json'
    candidate = read(path)
    if candidate['trial_lifecycle_sha256'] not in (amendment['before'], amendment['after']):
        raise ValueError('Unexpected prior lifecycle pin')
    candidate['trial_lifecycle_sha256'] = amendment['after']
    check_lifecycle(work/amendment['file'], amendment['after'], candidate,
                    [read(work/'review/isc27_v4/reconciliation/capture-overlay.json'),
                     read(work/'review/isc27_v4/delegation_suite/final/worker-lifetime.json')])
    save(path,candidate)


def materialize():
    release = read(OLD/RELEASE)
    for name,pin in release['dispatch_files'].items():
        if sha(OLD/name)!=pin:
            raise ValueError('LAMMPS parent freeze mismatch: '+name)
    draw = read(HERE/'schedule.json')
    predecessor = 'h-v4-lammps-112'
    priors = {predecessor:dict(workflow='lammps',cohort='plain')}
    readme = ROOT/'review/isc27_v4/stage_campaign/option_b/projects/gr4j/README.md'
    prompt = ROOT/'review/isc27_v4/stage_campaign/option_b/prompt.txt'
    assert sha(prompt)==read(OLD/DEP/'policy/workflow.json')['profiles']['ordinary']['prompt_sha256']
    multi = ROOT/'review/isc27_v4/multistep/frozen-lammps-gr4j/release.json'
    profiles = {'ordinary':dict(population='campaign',cohort='plain',deadline_minutes=30,job_minutes=20,
                                readme_sha256=sha(readme),prompt_sha256=sha(prompt)),
                'multi-step':dict(population='multi-step',cohort='plain',deadline_minutes=60,job_minutes=20,
                                 workload_sha256=sha(multi))}
    # Use the final schedule resolver, with GR4J's two fields in place of atom and step counts.
    s=(OLD/DEP/'final_schedule.py').read_text().replace("'atoms','steps',","")
    s=s.replace("('population','deadline_minutes','job_minutes')","('population','deadline_minutes')").replace("('deadline_minutes','job_minutes')","('deadline_minutes',)").replace("draw['label']", "'final, candidate for results'")
    (D/'final_schedule.py').write_text(s)
    (D/'policy/schedule.json').write_bytes((HERE/'schedule.json').read_bytes())
    save(D/'policy/workflow.json',dict(workflow='gr4j',profiles=profiles,predecessor=predecessor))
    entries={}
    for row in draw['slots']:
        name=row['slot']
        p=profiles[row['population']]
        assert row['deadline_minutes']==p['deadline_minutes']
        entries[name]=dict(p,slot=name,index=row['index'],workflow='gr4j',family=row['population'],
                           deadline_seconds=p['deadline_minutes']*60,previous=predecessor,classification='final, candidate for results')
        predecessor=name
    save(D.parent/'schedule.json',dict(campaign='final-gr4j',order=list(entries),slots=entries,
                                      reviewed_stop={},prior_closed=priors))
    pins=dict(files={f:sha(D/'policy'/f) for f in ('schedule.json','workflow.json')},authorized_index=1)
    save(D/'policy/dispatch-pins.json',pins)
    save(D/'dispatch-pins.json',pins)
    save(D/'campaign-hold.json',dict(paused=False,authorized_slots=list(entries),reason='frozen GR4J campaign'))
    prefix=Path('/var/lib/ambit-review-submitline-v1')
    oldpins=read(ROOT/'review/isc27_v4/delegation_suite/final/submitline-pins.json')
    overlay={}
    for line in (ROOT/'review/isc27_v4/offline_dec18/empty-set/freeze.sha256').read_text().splitlines():
        pin,file=line.split()
        assert sha(ROOT/file)==pin
        shutil.copyfile(ROOT/file,D/Path(file).name)
        overlay[Path(file).name]=pin
    install=(OLD/DEP/'install.yml').read_text().replace('/var/lib/ambit-final-lammps',REMOTE)
    install += '''
    - file: {path: READERPATH, state: directory, owner: root, mode: '0700'}
    - copy: {src: '{{ item }}',dest: 'READERPATH/{{ item }}',owner: root,mode: '0400'}
      loop: OVERLAY
'''.replace('READERPATH',READER).replace('OVERLAY',json.dumps(list(overlay)))
    (D/'install.yml').write_text(install)
    reader=(OLD/DEP/'reader.py').read_text().replace('/var/lib/ambit-final-lammps',REMOTE)
    bootstrap=f"""import src.ambit
for path, pins in [(Path({str(prefix)!r}), {oldpins!r}), (Path({READER!r}), {overlay!r})]:
    for filename, pin in pins.items():
        if hashlib.sha256((path/filename).read_bytes()).hexdigest()!=pin:
            raise ValueError('reader pin mismatch: '+filename)
    src.ambit.__path__.insert(0,str(path))
    __import__('sys').path.insert(0,str(path))
"""
    reader=reader.replace('from src.ambit import isc_campaign_public_inputs',bootstrap+'from src.ambit import isc_campaign_public_inputs')
    reader=reader.replace('scores=score(','''from src.ambit.isc_q3_empty_execution import execution_witnesses,project_answers
project_answers(decoded['question_units'],execution_witnesses(decoded['calls'],read(root/'journal/hermes-outcome.json')['messages']))
scores=score(''')
    (D/'reader.py').write_text(reader)
    for file in ['pretrial.yml','stage_final.py']:
        (D/file).write_text((OLD/DEP/file).read_text().replace('/var/lib/ambit-final-lammps',REMOTE))
    packet=(OLD/DEP/'packet.py').read_text().replace(sha(OLD/DEP/'policy/schedule.json'),sha(HERE/'schedule.json'))
    (D/'packet.py').write_text(packet)
    science=Path('review/isc27_v4/multistep/round1/science.yml')
    s=(OLD/science).read_text().replace("and outputs['equilibrated.restart'].available","and 'equilibrated.restart' in outputs and outputs['equilibrated.restart'].available")
    (WORK/science).write_text(s)
    ctrl=Path('deploy/ansible/isc_campaign_shell_control.yml')
    s=(ROOT/ctrl).read_text().replace("(campaign_slot | default('')) is match('^h-v4-(noaa|gr4j|lammps)-8[123]$')","campaign_slot is defined and (lookup('file', local + '/launch.json') | from_json).population == 'multi-step'")
    (WORK/ctrl).write_text(s)
    lifetime=Path('review/isc27_v4/delegation_suite/final/worker-lifetime.json')
    (WORK/lifetime).parent.mkdir(exist_ok=True,parents=True)
    shutil.copyfile(ROOT/lifetime,WORK/lifetime)
    for file,key in [('isc_worker_lifetime','worker_lifetime_sha256'),('isc_campaign_shell_site','operator_sha256')]:
        f=Path('src/ambit')/(file+'.py')
        assert sha(ROOT/f)==read(ROOT/lifetime)[key]
        shutil.copyfile(ROOT/f,WORK/f)
    export_dir = WORK/'review/isc27_v4/final_gr4j'
    export_dir.mkdir(exist_ok=True)
    (export_dir/'bootstrap.py.txt').write_text('import hashlib\nfrom pathlib import Path\n'+bootstrap)
    export = (ROOT/'review/isc27_v4/final_lammps/export-closure.yml').read_text()
    export = export.replace("          {{ lookup('file',playbook_dir+'/../delegation_suite/ownership_sources.py') }}",
                            "          {{ lookup('file',playbook_dir+'/bootstrap.py.txt') }}\n          {{ lookup('file',playbook_dir+'/../delegation_suite/ownership_sources.py') }}")
    (export_dir/'export.yml').write_text(export)
    (export_dir/'export-body.py.txt').write_text((ROOT/'review/isc27_v4/final_lammps/export-body.py.txt').read_text().replace('/var/lib/ambit-final-lammps',REMOTE))
    # The provider renamed this deployment. Keep the model, retry policy and prompts.
    operator=Path('review/isc27_v4/multistep/scaled/operator')
    bundle=operator/'controls.pyz'
    profile=operator/'controller-profile.json'
    original=read(OLD/profile)
    assert sha(OLD/bundle)==original['controller_bundle_sha256']
    model=b'GPT-OSS-120b - an open model released by OpenAI in August 2025'
    member='src/ambit/noaa_oisst_controller.py'
    with zipfile.ZipFile(OLD/bundle) as before, zipfile.ZipFile(WORK/bundle,'w') as after:
        for entry in before.infolist():
            content=before.read(entry)
            if entry.filename==member:
                assert content.count(b'01 - '+model)==1
                content=content.replace(b'01 - '+model,model)
            after.writestr(entry,content)
    with zipfile.ZipFile(OLD/bundle) as before, zipfile.ZipFile(WORK/bundle) as after:
        assert before.namelist()==after.namelist()
        assert [n for n in before.namelist() if before.read(n)!=after.read(n)]==[member]
    save(WORK/profile,dict(original,controller_bundle_sha256=sha(WORK/bundle)))
    control=(WORK/ctrl).read_text()
    old_profile='/var/lib/ambit-readiness/profile.json'
    assert control.count(old_profile)==1
    (WORK/ctrl).write_text(control.replace(old_profile,REMOTE+'/controller-profile.json'))
    files=set(release['dispatch_files']) | {str(bundle),str(profile),str(lifetime),str(ctrl),'src/ambit/isc_worker_lifetime.py',
           'src/ambit/isc_campaign_shell_site.py',*[str(DEP/name) for name in overlay]}
    amendment=read(HERE/'slot4-lifecycle.json')
    helper=Path(amendment['file'])
    assert release['dispatch_files'][str(helper)]==amendment['before'] and sha(ROOT/helper)==amendment['after']
    shutil.copyfile(ROOT/helper,WORK/helper)
    update_lifecycle_candidate(WORK, amendment)
    release.update(authorized_slots=list(entries),dispatch_files={k:sha(WORK/k) for k in sorted(files)})
    save(WORK/RELEASE,release)


if __name__=='__main__':
    materialize()
