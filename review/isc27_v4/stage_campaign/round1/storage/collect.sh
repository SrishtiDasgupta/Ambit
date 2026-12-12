#!/bin/bash
set -euo pipefail
slot=${1:?slot}
tag=${2:?capture tag}
case "$slot" in h-v4-noaa-01|h-v4-lammps-01|h-v4-gr4j-01) ;; *) exit 64;; esac
review=review/isc27_v4/stage_campaign/round1
trial="$PWD/temp/isc-campaign-shell-$tag"
output="$PWD/$review/storage/$slot"
mkdir -p "$output"
run() { local hosts=$1; shift; AMBIT_ANSIBLE_LIMIT="$hosts" ./deploy/ansible/run_white_lion_ansible.sh "$@"; }
run white-lion-login "$review/handoff/accounting.yml" -e slot="$slot" > "$output/accounting.log" 2>&1
run white-lion-login "$review/handoff/outputs.yml" -e slot="$slot" > "$output/science.log" 2>&1
run 'white-lion-login:white-lion-node1:white-lion-node2:white-lion-node3:white-lion-node4' "$review/storage/replay.yml" -e slot="$slot" -e tag="$tag" -e output="$output" > "$output/reader.log" 2>&1
python3 "$review/handoff/closure.py" "$trial" > "$output/closure.json"
