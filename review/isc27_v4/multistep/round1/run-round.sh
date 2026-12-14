#!/bin/bash
set -euo pipefail
repo=$PWD
work=$repo/temp/multi-round-one-dispatch
d=review/isc27_v4/multistep/round1
op=review/isc27_v4/stage_campaign/final_freeze
mkdir -p "$work/temp" "$repo/$d/results"
for slot in h-v4-gr4j-81 h-v4-lammps-81; do
 if [[ "$slot" == h-v4-gr4j-81 && ${1:-} == resume-pre-agent ]]; then
   bash "$d/resume.sh" > "$work/temp/$slot-resume.log" 2>&1
 else
   (cd "$work" && bash "$op/deployment/dispatch.sh" "$slot") > "$work/temp/$slot-dispatch.log" 2>&1
 fi
 archive=$(mktemp -t ambit-multi-export)
 AMBIT_ANSIBLE_LIMIT=white-lion-login ./deploy/ansible/run_white_lion_ansible.sh "$d/export.yml" -e slot="$slot" -e output="$archive" > "$work/temp/$slot-export.log" 2>&1
 PYTHONPATH="$repo" /opt/homebrew/bin/python3.11 review/isc27_v4/delegation_suite/pilot_report.py "$work" "$slot" "$archive" "$repo/$d/results"
 cp "$work/$op/results/$slot/metrics.json" "$repo/$d/results/$slot/"
 cp "$work/$op/results/$slot/custody.log" "$repo/$d/results/$slot/"
 rm -f "$archive"
done
