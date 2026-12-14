#!/bin/bash
set -euo pipefail
repo=$PWD
work=$repo/temp/multi-round-one-dispatch
d=review/isc27_v4/multistep/round3
op=review/isc27_v4/stage_campaign/final_freeze
out=$repo/$d/results
mkdir -p "$out"
for slot in h-v4-lammps-83 h-v4-gr4j-83; do
 rc=0
 (cd "$work" && bash "$op/deployment/dispatch.sh" "$slot") > "$work/temp/$slot-dispatch.log" 2>&1 || rc=$?
 result="$work/$op/results/$slot"
 if [[ ! -f "$result/packet.json" || ! -f "$result/custody.log" ]]; then exit 1; fi
 archive=$(mktemp -t ambit-multi-round3)
 AMBIT_ANSIBLE_LIMIT=white-lion-login ./deploy/ansible/run_white_lion_ansible.sh "$d/export.yml" -e slot="$slot" -e output="$archive" > "$work/temp/$slot-export.log" 2>&1
 PYTHONPATH="$repo" /opt/homebrew/bin/python3.11 review/isc27_v4/delegation_suite/pilot_report.py "$work" "$slot" "$archive" "$out"
 cp "$result/metrics.json" "$result/custody.log" "$out/$slot/"
 rm -f "$archive"
 python3 review/isc27_v4/multistep/round2/tables.py "$d"
 if (( rc )); then exit "$rc"; fi
done
