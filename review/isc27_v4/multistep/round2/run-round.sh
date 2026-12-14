#!/bin/bash
set -euo pipefail
repo=$PWD
work=$repo/temp/multi-round-one-dispatch
d=review/isc27_v4/multistep/round1
op=review/isc27_v4/stage_campaign/final_freeze
out=review/isc27_v4/multistep/round2/results
mkdir -p "$work/temp" "$repo/$out"
for slot in h-v4-gr4j-82 h-v4-lammps-82; do
 (cd "$work" && bash "$op/deployment/dispatch.sh" "$slot") > "$work/temp/$slot-dispatch.log" 2>&1
 archive=$(mktemp -t ambit-multi-export)
 AMBIT_ANSIBLE_LIMIT=white-lion-login ./deploy/ansible/run_white_lion_ansible.sh "$d/export.yml" -e slot="$slot" -e output="$archive" > "$work/temp/$slot-export.log" 2>&1
 PYTHONPATH="$repo" /opt/homebrew/bin/python3.11 review/isc27_v4/delegation_suite/pilot_report.py "$work" "$slot" "$archive" "$repo/$out"
 cp "$work/$op/results/$slot/metrics.json" "$repo/$out/$slot/"
 cp "$work/$op/results/$slot/custody.log" "$repo/$out/$slot/"
 rm -f "$archive"
done
