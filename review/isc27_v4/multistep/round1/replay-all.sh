#!/bin/bash
set -euo pipefail
d=review/isc27_v4/multistep/round1
commit=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["commit"])' "$d/reader.json")
work="$PWD/temp/multi-reader-$commit"
mkdir -p "$work"
bash review/isc27_v4/stage_campaign/final_freeze/deployment/package.sh "$commit" > "$work/install.log" 2>&1
for suffix in 51 52 61; do
 for flow in gr4j lammps noaa; do
  slot=h-v4-$flow-$suffix
  AMBIT_ANSIBLE_LIMIT=white-lion-login ./deploy/ansible/run_white_lion_ansible.sh "$d/replay.yml" -e slot="$slot" -e output="$work/$slot.b64" > "$work/$slot.log" 2>&1
 done
done
python3 "$d/compare_replays.py" "$work"
