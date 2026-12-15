"""Generate the read-only export playbook; reuse the first scoring pass verbatim."""
from pathlib import Path
import sys
import hashlib
import json
from final_schedule import authorize

here=Path(__file__).resolve().parent
repo=here.parents[2]
work=Path(sys.argv[1]).resolve()
slot=sys.argv[2]
entry=authorize(here,slot)
release=json.loads((here/'dispatch-release.json').read_bytes())
for n,h in release['dispatch_files'].items():
    if hashlib.sha256((work/n).read_bytes()).hexdigest()!=h:raise ValueError(n)
src=repo/'review/isc27_v4/delegation_suite/pilot-export.py'
code=src.read_text()
a=code.index('scores = score(')
b=code.index('result = dict(',a)
code=code[:a]+"""first=json.loads((root/'reader.json').read_bytes())
if first['slot']!=slot or first['input_manifest_sha256']!=hashlib.sha256(manifest_bytes).hexdigest():
    raise ValueError('Closure reader provenance differs')
scores=first['questions']
"""+code[b:]
code=code.replace("checker_root=Path('/var/lib/ambit-option-b')","checker_root=custody,submission_directories={j:(root/'scheduler'/(j+'.workdir')).read_text().strip().split('|',1)[1] for j in manifest['jobs'] if (root/'scheduler'/(j+'.workdir')).is_file()}")
code=code.replace('data = normalize',"""sys.path.insert(0,'/var/lib/ambit-final-lammps')
from final_schedule import authorize
entry=authorize(Path('/var/lib/ambit-final-lammps/policy'),slot)
custody=Path('/var/lib/ambit-option-b') if entry['family']=='ordinary' else Path('/var/lib/ambit-multistep-releases')/entry['workload_sha256']
data = normalize""")
code=code.replace("print(b64encode","result['metrics']=json.loads((root/'metrics.json').read_bytes())\nprint(b64encode")
(here/'export-body.py.txt').write_text(code)
play=(repo/'review/isc27_v4/reconciliation/export-natural.yml').read_text().replace("playbook_dir+'/../delegation_suite/pilot-export.py'","playbook_dir+'/export-body.py.txt'").replace("playbook_dir+'/reader-package.json'","playbook_dir+'/../reconciliation/reader-package.json'")
(here/'export-closure.yml').write_text(play)
