#!/bin/bash
set -euo pipefail
d=review/isc27_v4/stage_campaign/final_freeze
tag=${1:?qualification tag}
[[ $tag =~ ^f23e2e[0-9]+$ ]]
slot=isc-campaign-shell-$tag
log="$PWD/$d/e2e/$tag"
test -s "$log/reader.json"
hosts=white-lion-login,white-lion-node1,white-lion-node2,white-lion-node3,white-lion-node4
run() { AMBIT_ANSIBLE_LIMIT="$hosts" ./deploy/ansible/run_white_lion_ansible.sh "$@"; }
python3 - "$slot" "$log/archive-pins.json" <<'PY'
import hashlib,json,sys
from pathlib import Path
src=Path('temp')/sys.argv[1]
pins={h:hashlib.sha256((src/(h+'-evidence.tar.gz')).read_bytes()).hexdigest()
      for h in ['white-lion-login',*(f'white-lion-node{i}' for i in range(1,5))]}
Path(sys.argv[2]).write_text(json.dumps({'local_pins':pins},sort_keys=True)+'\n')
PY
run "$d/e2e/custody.yml" -e slot="$slot" -e tag="$tag" -e "@$log/archive-pins.json" > "$log/custody.log" 2>&1
run "$d/readiness/qualify_runtime_acl.yml" -e closed_control="$tag" > "$log/runtime-repair.log" 2>&1
run "$d/readiness/runtime_access.yml" > "$log/runtime-readback.log" 2>&1
