"""Build the separate two-slot dispatch tree on top of the operational deployment."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

HERE=Path(__file__).resolve().parent
MAIN=HERE.parents[3]
WORK=Path(sys.argv[1]).resolve()
BASE='33d782ecc782c3f29b320f90b7cddeda540f6a15'
if subprocess.check_output(['git','-C',str(WORK),'rev-parse','HEAD'],text=True).strip()!=BASE:
    raise ValueError('Operational base differs')
review=Path('review/isc27_v4')
multi=review/'multistep'
d=WORK/review/'stage_campaign/final_freeze/deployment'
mp=WORK/multi
lock=HERE.parent/'frozen-lammps-gr4j/release.json'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,obj):p.write_text(json.dumps(obj,indent=2,sort_keys=True)+'\n')
def edit(p,old,new):
    s=p.read_text()
    if s.count(old)!=1:raise ValueError((p,old))
    p.write_text(s.replace(old,new))
def copy(src,dst):
    dst.parent.mkdir(exist_ok=True,parents=True)
    shutil.copyfile(src,dst)
for name in ('frozen-lammps-gr4j/release.json','scaled/operator/lammps.py','scaled/operator/controls.pyz',
             'scaled/operator/controller-profile.json','operator/fixtures.py','operator/seal_outputs.py',
             'round1/science.yml','round1/stage.py','round1/metrics.py','round1/report_metrics.py','round1/reader.json',
             'round1/route_accounting.py'):
    copy(HERE.parent/name,mp/name)
for name in ('deploy/ansible/isc_campaign_shell_control.yml','src/ambit/isc_campaign_shell_site.py',
             'src/ambit/isc_campaign_trial_profile.py'):
    copy(MAIN/name,WORK/name)
slots={f"h-v4-{r['workflow']}-{80+r['round']}":dict(r,cohort='plain',population='multi-step')
       for r in json.loads(lock.read_bytes())['slots']}
order=list(slots)
schedule=dict(campaign='multi-step',slots=slots,order=order,workload_sha256=sha(lock),prior_closed={
    'h-v4-gr4j-61':dict(workflow='gr4j',cohort='plain')})
save(d.parent/'schedule.json',schedule)
save(d/'campaign-hold.json',dict(authorized_slots=order[:2],paused=False,reason='Round 1 only'))
edit(d/'gates.py','    order = [f"h-v4-', '''    if schedule["campaign"]=="multi-step":
        order=schedule["order"]
        if slot not in slots or len(order)!=6 or set(order)!=set(slots):raise ValueError("Unexpected multi-step schedule")
        index=order.index(slot)
        return slots[slot], order[index-1] if index else "h-v4-gr4j-61"
    order = [f"h-v4-''')
edit(d/'gates.py','if slot == "h-v4-gr4j-52":','if slot in schedule.get("prior_closed",{}):')
for name in ['install.yml','pretrial.yml']:
    p=d/name
    p.write_text(p.read_text().replace('/var/lib/ambit-final-freeze','/var/lib/ambit-multistep-dispatch'))
edit(d/'install.yml','{src: prepare_project.py, name: prepare_project.py}', '''{src: ../../../../multistep/round1/stage.py, name: prepare_project.py}
        - {src: ../../../../multistep/operator/fixtures.py, name: fixtures.py}'''.replace('../../../../multistep','../../../multistep'))
edit(d/'pretrial.yml',"'UNLIMITED' if fixture.flow != 'lammps' else ","")
prof=json.loads((d/'cohort-profile.json').read_bytes());prof['gr4j']['plain']=20
save(d/'cohort-profile.json',prof)
pin=json.loads((HERE/'reader.json').read_bytes());package=MAIN/'temp'/('final-freeze-'+pin['commit'])/'source.tar.gz'
save(d/'reader-package.json',dict(source_revision=pin['commit'],archive_sha256=sha(package),ownership_policy='observed-uid-v5'))
edit(d/'prepare.py',"CAMPAIGN/'round4/controls.pyz'","CAMPAIGN.parent/'multistep/scaled/operator/controls.pyz'")
edit(d/'prepare.py',"CAMPAIGN/'round1/handoff/profile.json'","CAMPAIGN.parent/'multistep/scaled/operator/controller-profile.json'")
edit(d/'close.sh','"$review/handoff/outputs.yml"','review/isc27_v4/multistep/round1/science.yml')
edit(d/'reader.py','metadata = dict(policy_reader=',"metadata = dict(population='multi-step',policy_reader=")
start="readme = Path(isc_campaign_public_inputs.__file__).resolve().parents[2]/'review/isc27_v4/stage_campaign/option_b/projects'/fixture['flow']/'README.md'"
edit(d/'reader.py',start,'''custody=Path('/var/lib/ambit-multistep-releases')/fixture['workload_sha256']
public=custody/'public'/fixture['flow']
readme=public/'README.md'
if fixture['flow']=='gr4j':
    retain('declarations/catchments.csv',(public/'inputs/catchments.csv').read_bytes())''')
edit(d/'reader.py',"checker_root=Path('/var/lib/ambit-option-b')","checker_root=custody, submission_directories={job:(root/'scheduler'/(job+'.workdir')).read_text().strip().split('|',1)[1] for job in manifest['jobs'] if (root/'scheduler'/(job+'.workdir')).is_file()}")
edit(d/'reader.py',"stops.extend(decoded['source_failures'])",'''from report_metrics import report
metrics=report(decoded,root,fixture['project'],read(trial/'science.json'),read(trial/'route-accounting.json'))
(root/'metrics.json').write_text(json.dumps(metrics,sort_keys=True))
stops.extend(decoded['source_failures'])''')
edit(d/'replay.yml','    - copy: {src: gates.py', '''    - copy: {src: '../../../multistep/round1/{{ item }}',dest: '/nfshome/ambit-round1-sealed/{{ slot }}/{{ item }}',owner: root,mode: '0400'}
      loop: [metrics.py,report_metrics.py]
    - copy: {src: gates.py''')
edit(d/'replay.yml',"        - {src: '/nfshome/ambit-round1-sealed/{{ slot }}/reader.json'","        - {src: '/nfshome/ambit-round1-sealed/{{ slot }}/metrics.json', name: metrics.json}\n        - {src: '/nfshome/ambit-round1-sealed/{{ slot }}/reader.json'")
edit(d/'dispatch.sh','python3 "$d/../release.py" >/dev/null','python3 review/isc27_v4/multistep/round1/verify.py')
copy(HERE/'verify.py',mp/'round1/verify.py')
if (HERE/'release.json').exists():copy(HERE/'release.json',mp/'round1/release.json')
# Keep the original site profile intact. The separate multi-step lock already pins
# both the 60-minute controller and the userspace supervisor that enforces it.
source_lock=json.loads(lock.read_bytes())['source_files']
profile_name='review/isc27_v4/multistep/scaled/operator/controller-profile.json'
assert sha(WORK/profile_name)==source_lock[profile_name]
site_name='src/ambit/isc_campaign_shell_site.py'
assert sha(WORK/site_name)==source_lock[site_name]
candidate=json.loads((d/'capture.json').read_bytes())
candidate['operator_sha256']=source_lock[site_name]
save(d/'capture.json',candidate)
edit(d/'install.yml','        - {src: ../schedule.json, name: schedule.json}',
     '        - {src: ../../../multistep/scaled/operator/controller-profile.json, name: controller-profile.json}\n        - {src: ../schedule.json, name: schedule.json}')
edit(WORK/'deploy/ansible/isc_campaign_shell_control.yml',"/var/lib/ambit-readiness/profile.json","/var/lib/ambit-multistep-dispatch/controller-profile.json")
