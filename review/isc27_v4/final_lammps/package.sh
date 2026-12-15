#!/bin/bash
set -euo pipefail
slot=${1:?one scheduled slot required}
base=review/isc27_v4/final_lammps
work="$PWD/temp/final-lammps-dispatch"
python3 - "$base" "$slot" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from final_schedule import authorize
authorize(Path(sys.argv[1]),sys.argv[2])
PY
AMBIT_ANSIBLE_LIMIT=white-lion-login ./deploy/ansible/run_white_lion_ansible.sh "$base/export-closure.yml" -e slot="$slot" -e output="$work/temp/$slot.closure.b64" > "$base/slot-1.export.log" 2>&1
/opt/homebrew/bin/python3.11 review/isc27_v4/delegation_suite/pilot_report.py "$work" "$slot" "$work/temp/$slot.closure.b64" "$base/results"
/opt/homebrew/bin/python3.11 "$base/report_final.py" "$work" "$slot"
