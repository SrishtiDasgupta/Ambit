"""Materialize schedule-aware dispatch in an isolated copy of the qualified smoke driver."""
import hashlib
import json
from pathlib import Path
import shutil
import sys
from final_schedule import resolve

here=Path(__file__).resolve().parent
repo=here.parents[2]
work=Path(sys.argv[1]).resolve()
d=work/'review/isc27_v4/stage_campaign/final_freeze/deployment'
multi=work/'review/isc27_v4/multistep/round1'
sha=lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load=lambda p:json.loads(p.read_bytes())
def save(p,data):p.write_text(json.dumps(data,indent=2,sort_keys=True)+'\n')
def edit(p,old,new):
    s=p.read_text()
    if old not in s:raise ValueError((p,old))
    p.write_text(s.replace(old,new))
prior=load(multi/'release.json')
for name,h in prior['dispatch_files'].items():
    if sha(work/name)!=h:raise ValueError(name)
draw=load(here/'schedule.json')
entries={r['slot']:resolve(here,r['slot']) for r in draw['slots']}
first=next(iter(entries.values()))
pre=first['previous']
priorpacket=load(repo/'review/isc27_v4/reconciliation/smoke/site-correction/results'/pre/'packet.json')
idx=load(here/'dispatch-pins.json')['authorized_index']
selected=list(entries.values())[idx-1]
setup=dict(slots=entries,order=list(entries),campaign='final-lammps',prior_closed={pre:{k:priorpacket[k] for k in ('workflow','cohort')}},reviewed_stop={})
if selected['index'] > 1:
    predecessor = selected['previous']
    packet = load(here/'results'/predecessor/'packet.json')
    if packet['trial'] != predecessor:
        raise ValueError('Predecessor packet differs from the schedule')
    setup['prior_closed'][predecessor] = {k: packet[k] for k in ('workflow', 'cohort')}
save(d.parent/'schedule.json',setup)
save(d/'campaign-hold.json',dict(authorized_slots=[selected['slot']],paused=False,reason='Review after each slot'))
for name in ['workflow.json','dispatch-pins.json','final_schedule.py']:
    shutil.copyfile(here/name,d/name)
shutil.copyfile(here/'schedule.json',d/'draw.json')

policy=d/'policy'
policy.mkdir(exist_ok=True)
for n in ('workflow.json','dispatch-pins.json','schedule.json'):shutil.copyfile(here/n,policy/n)
g=d/'gates.py'
s=g.read_text()
g.write_text(s[:s.index('def assignment')]+'''from final_schedule import authorize
def assignment(schedule,slot):
    entry=authorize(Path(__file__).parent/'policy',slot)
    if schedule['slots'].get(slot)!=entry:
        raise ValueError('Projected schedule differs')
    return entry,entry['previous']

'''+s[s.index('def approve'):])
shutil.copyfile(here/'site.json',work/'review/isc27_v4/stage_campaign/readiness_round1/site.json')
for name in ('metrics.py','report_metrics.py'):
    shutil.copyfile(repo/'review/isc27_v4/multistep/round3'/name,multi/name)
remote='/var/lib/ambit-final-lammps'
install=d/'install.yml'
edit(install,'/var/lib/ambit-multistep-dispatch',remote)
edit(install,'    - copy:',"    - file: {path: '"+remote+"/policy',state: directory,owner: root,mode: '0700'}\n    - copy:")
edit(install,'        - {src: gates.py',"""        - {src: final_schedule.py, name: final_schedule.py}
        - {src: policy/workflow.json, name: policy/workflow.json}
        - {src: policy/dispatch-pins.json, name: policy/dispatch-pins.json}
        - {src: policy/schedule.json, name: policy/schedule.json}
        - {src: gates.py""")
edit(install,'../../../multistep/round1/stage.py','stage_final.py')
shutil.copyfile(here/'stage_final.py',d/'stage_final.py')
edit(d/'pretrial.yml','/var/lib/ambit-multistep-dispatch',remote)
p=d/'pretrial.yml'
s=p.read_text()
s='\n'.join('        wall: "{{ \'00:%02d:00\' | format((lookup(\'file\',playbook_dir+\'/../schedule.json\') | from_json).slots[slot].job_minutes) }}"' if line.startswith('        wall:') else line for line in s.splitlines())+'\n'
p.write_text(s)
# The frozen bundle consumes population and assignment_cohort explicitly.
edit(d/'prepare.py',"classification='test'","classification=entry['classification']")
edit(d/'prepare.py','partition_minutes=json.loads((HERE/"cohort-profile.json").read_bytes())[flow][entry["cohort"]]','partition_minutes=entry["job_minutes"]')
edit(d/'prepare.py',"    budget=trial_seconds(flow,policy_fields)","    budget=trial_seconds(flow,policy_fields)\n    if budget!=entry['deadline_seconds']:raise ValueError('Controller deadline differs')")
p=d/'packet.py'
s=p.read_text()
a=s.index("if int(slot.rsplit")
b=s.index('if any(session',a)
block=s[s.index('    launch =',a):b]
import textwrap
p.write_text(s[:a]+"from gates import assignment\nentry,_=assignment(json.loads((Path(__file__).parent.parent/'schedule.json').read_bytes()),slot)\n"+textwrap.dedent(block)+s[b:])
edit(p,"expected = json.loads((Path(__file__).parent/'cohort-profile.json').read_bytes())[f['flow']][f['cohort']]","expected = entry['job_minutes']")
edit(p,"slot.split('-')[2]","entry['workflow']")
edit(p,"packet = dict(protocol=","packet = dict(classification=entry['classification'],schedule_sha256="+repr(sha(here/'schedule.json'))+",protocol=")
edit(d/'close.sh','round=${slot##*-}',"family=$(python3 -c \"import json,sys; print(json.load(open(sys.argv[1]))['slots'][sys.argv[2]]['family'])\" \"$d/../schedule.json\" \"$slot\")")
edit(d/'close.sh','run white-lion-login review/isc27_v4/multistep/round1/science.yml', '''if [[ "$family" == ordinary ]]; then science="$review/handoff/outputs.yml"; else science=review/isc27_v4/multistep/round1/science.yml; fi
run white-lion-login "$science"''')
edit(d/'close.sh',"run 'white-lion-login:white-lion-node1:white-lion-node2:white-lion-node3:white-lion-node4' \"$d/assemble.yml\"",'''run white-lion-login review/isc27_v4/final_lammps/route_records.yml -e slot="$slot" > "$output/routes.log" 2>&1
run 'white-lion-login:white-lion-node1:white-lion-node2:white-lion-node3:white-lion-node4' "$d/assemble.yml"''')
final=work/'review/isc27_v4/final_lammps';final.mkdir(exist_ok=True)
shutil.copyfile(here/'route_records.yml',final/'route_records.yml')
shutil.copyfile(repo/'review/isc27_v4/multistep/round3/route_accounting.py',final/'route_accounting.py')
edit(multi/'science.yml',"slot in ['h-v4-gr4j-84','h-v4-lammps-84']","(lookup('file',playbook_dir+'/../../stage_campaign/final_freeze/schedule.json')|from_json).slots[slot].family=='multi-step'")
edit(multi/'science.yml',"slot=='h-v4-lammps-84'","(lookup('file',playbook_dir+'/../../stage_campaign/final_freeze/schedule.json')|from_json).slots[slot].family=='multi-step'")
p=d/'reader.py'
s=p.read_text()
normal=(repo/p.relative_to(work)).read_text()
a=s.index('custody=');b=s.index("jobs = read(trial/",a)
na=normal.index('readme = Path');nb=normal.index("jobs = read(trial/",na)
s=s[:a]+"if entry['family']=='ordinary':\n    custody=Path('/var/lib/ambit-option-b')\n"+textwrap.indent(normal[na:nb],'    ')+"else:\n"+textwrap.indent(s[a:b],'    ')+s[b:]
s=s.replace("slot = sys.argv[1]","slot = sys.argv[1]\nsys.path.insert(0,"+repr(remote)+")\nfrom final_schedule import authorize\nentry=authorize(Path("+repr(remote+"/policy")+"),slot)")
s=s.replace("population='multi-step'","population=entry['population']")
s=s.replace('from gates import project_result',"sys.path.insert(0,"+repr(remote)+")\nfrom gates import project_result")
p.write_text(s)
# Validate membership before every side-effecting or analysis play, including direct entry.
guard="""- hosts: login
  gather_facts: false
  tasks:
    - command:
        argv: [python3,'{{ playbook_dir }}/GATE','{{ playbook_dir }}/SCHEDULE','{{ slot }}']
      delegate_to: localhost
      become: false
      changed_when: false
"""
for p in (d/'pretrial.yml',d/'inputs.yml',d/'dispatch.yml',d/'approve.yml',d/'assemble.yml',d/'replay.yml',multi/'science.yml',final/'route_records.yml',*(work/'review/isc27_v4/stage_campaign/round1/handoff'/n for n in ('outputs.yml','accounting.yml','journal.yml'))):
    import os
    p.write_text(guard.replace('GATE',os.path.relpath(d/'gates.py',p.parent)).replace('SCHEDULE',os.path.relpath(d.parent/'schedule.json',p.parent))+p.read_text())
# Copy the final frozen export reader; choose its checker root from the gated fixture.
p=final/'export.yml'
s=(repo/'review/isc27_v4/reconciliation/export-multistep.yml').read_text()
s=s.replace("Path('/var/lib/ambit-multistep-releases')/json.loads((root/'project.json').read_bytes())['workload_sha256']", "(Path('/var/lib/ambit-multistep-releases')/json.loads((root/'project.json').read_bytes())['workload_sha256'] if entry['family']=='multi-step' else Path('/var/lib/ambit-option-b'))")
s=s.replace('          retained_dependencies={}',"          from pathlib import Path\n          sys.path.insert(0,'"+remote+"')\n          from final_schedule import authorize\n          entry=authorize(Path('"+remote+"/policy'),sys.argv[1])\n          retained_dependencies={}")
s=s.replace("playbook_dir+'/reader-package.json'","playbook_dir+'/../reconciliation/reader-package.json'")
p.write_text(s)
reader_pins=load(repo/'review/isc27_v4/reconciliation/final-artifact-reader/freeze.json')['files']
for name,pin in reader_pins.items():
    if sha(repo/name)!=pin:raise ValueError(name)
    (work/name).parent.mkdir(exist_ok=True,parents=True)
    shutil.copyfile(repo/name,work/name)
# Hash every operational file, including the gate imported by each stage.
paths=set(prior['dispatch_files'])
paths.update(str(p.relative_to(work)) for p in [*d.rglob('*.py'),*d.rglob('*.json'),*d.glob('*.yml'),*d.glob('*.sh'),*final.iterdir(),multi/'science.yml',*multi.glob('*metrics.py'),*(work/'review/isc27_v4/stage_campaign/round1/handoff'/n for n in ('outputs.yml','accounting.yml','journal.yml'))])
paths.update(str(work.joinpath(n).relative_to(work)) for n in load(repo/'review/isc27_v4/reconciliation/final-artifact-reader/freeze.json')['files'] if (work/n).exists())
pins={n:sha(work/n) for n in sorted(paths)}
prior.update(dispatch_files=pins,authorized_slots=[selected['slot']],classification=draw['label'],eligible_for_counts=False,reader_revision='2fad78b8',site_sha256=sha(here/'site.json'))
save(multi/'release.json',prior)
save(here/'dispatch-release.json',prior)
