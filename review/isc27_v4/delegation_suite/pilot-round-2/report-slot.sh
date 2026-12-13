#!/bin/bash
set -euo pipefail
slot=${1:?}
case "$slot" in h-v4-noaa-52|h-v4-lammps-52|h-v4-gr4j-52) ;; *) exit 2 ;; esac
d=review/isc27_v4/delegation_suite
w=temp/provider-deploy/run
out="$d/pilot-round-2"
archive=$(mktemp -t ambit-pilot-export)
trap 'rm -f "$archive"' EXIT
AMBIT_ANSIBLE_LIMIT=white-lion-login ./deploy/ansible/run_white_lion_ansible.sh "$d/pilot-export.yml" -e slot="$slot" -e profile_dir=pilot-round-2 -e output="$archive"
PYTHONPATH="$PWD" /opt/homebrew/bin/python3.11 "$d/pilot_report.py" "$w" "$slot" "$archive" "$out"
cp "$w/review/isc27_v4/stage_campaign/final_freeze/results/$slot/custody.log" "$out/$slot/custody.log"
