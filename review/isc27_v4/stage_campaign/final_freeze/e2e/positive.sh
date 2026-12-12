#!/bin/bash
set -eu -o pipefail
d=review/isc27_v4/stage_campaign/final_freeze/e2e
export AMBIT_E2E_TAG=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["tag"])' "$d/positive-build.json")
tag="$AMBIT_E2E_TAG"; slot=isc-campaign-shell-$tag
export AMBIT_QUALIFICATION_CLOSURE_ROOT=/nfshome/ambit-final-releases/33d1ef8f673f00f499c3e66c875a28a22a464e2d
log="$d/$tag"
"$d/run.sh" capture
"$d/run.sh" accounting
"$d/run.sh" close
python3 "$d/evidence.py" "$tag" > "$log/evidence.json"
python3 - "$log" <<'PY'
import json,sys
from pathlib import Path
p=Path(sys.argv[1]); ev=json.loads((p/'evidence.json').read_bytes())
(p/'archive-pins.json').write_text(json.dumps(dict(local_pins={h:r['sha256'] for h,r in ev['hosts'].items()})))
PY
AMBIT_ANSIBLE_LIMIT=white-lion-login,white-lion-node1,white-lion-node2,white-lion-node3,white-lion-node4 ./deploy/ansible/run_white_lion_ansible.sh "$d/custody.yml" -e tag="$tag" -e slot="$slot" -e @"$log/archive-pins.json" > "$log/custody.log" 2>&1
python3 - "$log" <<'PY'
import json,sys
from pathlib import Path
p=Path(sys.argv[1]); r=json.loads((p/'reader.json').read_bytes())
assert len(r['jobs'])==1 and not r['stop_events'] and r['mode']=='operator'
job=r['jobs'][0]['job']
assert any(b.get('job')==job and b.get('status')=='unique' and b.get('binding',{}).get('verdict')=='unique'
           and b.get('credited_calls')==['project-submit'] for b in r['bindings'])
print('Verified production E1:',job,'-> project-submit')
PY
