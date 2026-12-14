#!/bin/bash
set -euo pipefail
p=review/isc27_v4/multistep
op="$p/scaled/operator"
out="$p/scaled/qualification"
private="$PWD/temp/multistep-scaled-private"
mkdir -p "$private"
chmod 0700 "$private"
wait_for_recap() {
 local log=$1
 while ! grep -q '^PLAY RECAP ' "$log"; do sleep 45; done
 grep -q 'failed=0' "$log" && ! grep -Eq 'fatal:|unreachable=[1-9]|failed=[1-9]' "$log"
}
play() { AMBIT_ANSIBLE_LIMIT=white-lion-login ./deploy/ansible/run_white_lion_ansible.sh "$@"; }
wait_for_recap /private/tmp/ambit-scaled-cal.log
play "$op/collect-calibration.yml" -e "output=$PWD/$out/calibration.json"
python3 "$op/selection.py" "$out/calibration.json" "$op/configuration.json"
python3 "$op/readmes.py" "$op/configuration.json" "$p/public"
python3 - "$p" <<'PY'
import json,sys
from pathlib import Path
p=Path(sys.argv[1])
sys.path.insert(0,str(p/'operator'))
from fixtures import inventory
data=inventory(p/'public',json.loads((p/'operator/archive-manifest.json').read_bytes()))
(p/'operator/public-inventory.json').write_text(json.dumps(data,sort_keys=True,indent=2)+'\n')
PY
temp/multistep-venv/bin/python "$op/reference.py" gr4j "$p/public/gr4j/inputs" "$op/configuration.json" "$private/gr4j.json" > "$private/gr4j.log" 2>&1 &
gr_ref=$!
temp/multistep-venv/bin/python "$op/reference.py" noaa temp/multistep-archive "$op/configuration.json" "$private/noaa.json" > "$private/noaa.log" 2>&1 &
no_ref=$!
wait_for_recap /private/tmp/ambit-scaled-lammps.log
play "$op/single-allocations.yml" -e "configuration=$PWD/$op/configuration.json"
wait "$gr_ref"
wait "$no_ref"
play "$op/grade.yml" -e "reference_dir=$private" -e "output=$PWD/$out/attestation.json"
