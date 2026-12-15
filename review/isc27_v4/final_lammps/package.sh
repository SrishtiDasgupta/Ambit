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
AMBIT_ANSIBLE_LIMIT=white-lion-login ./deploy/ansible/run_white_lion_ansible.sh "$base/export-closure.yml" -e slot="$slot" -e output="$work/temp/$slot.closure.b64" > "$base/$slot.export.log" 2>&1
/opt/homebrew/bin/python3.11 review/isc27_v4/delegation_suite/pilot_report.py "$work" "$slot" "$work/temp/$slot.closure.b64" "$base/results"
# The original closure scores remain in custody. Publish the authoritative final Q3 projection.
q3_export="$work/temp/$slot.final-q3.b64"
AMBIT_ANSIBLE_LIMIT=white-lion-login ./deploy/ansible/run_white_lion_ansible.sh "$base/reader-revision-2/replay.yml" -e slot="$slot" -e output="$q3_export" -e '{"final_empty_execution_witness":true}'
/opt/homebrew/bin/python3.11 "$base/reader-revision-2/compare_replay.py" "$base/results/$slot" "$q3_export" "$base/results/$slot/final-q3" "$base/reader-revision-3/extension.json"
tag=$(/opt/homebrew/bin/python3.11 -c 'import json,sys; print(json.load(open(sys.argv[1]))["capture_tag"])' "$base/results/$slot/packet.json")
/opt/homebrew/bin/python3.11 review/isc27_v4/delegation_suite/transcript_check.py "$base/results/$slot" "$work/temp/isc-campaign-shell-$tag" "$base/results/$slot/final-q3"
/opt/homebrew/bin/python3.11 "$base/report_final.py" "$work" "$slot"
