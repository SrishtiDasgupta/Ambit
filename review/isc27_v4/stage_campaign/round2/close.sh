#!/bin/bash
set -eu -o pipefail
slot=${1:?}
case "$slot" in h-v4-noaa-02|h-v4-lammps-02|h-v4-gr4j-02|h-v4-noaa-03|h-v4-lammps-03|h-v4-gr4j-03|h-v4-noaa-04|h-v4-lammps-04|h-v4-gr4j-04) ;; *) exit 64 ;; esac
review=review/isc27_v4/stage_campaign/round1
round=${slot##*-0}
reader=/var/lib/ambit-option-b/offline-round1-tree
if [[ $round == 3 ]]; then reader=/nfshome/ambit-offline-round3-reader; fi
if [[ $round == 4 ]]; then reader=/nfshome/ambit-offline-q3-65240bdb; fi
output="$PWD/review/isc27_v4/stage_campaign/round$round/$slot"
matches=()
for marker in temp/isc-campaign-shell-f23r1*/public-slot; do
    if [[ -n ${2:-} && "$marker" != "temp/isc-campaign-shell-$2/public-slot" ]]; then continue; fi
    if [[ $(cat "$marker") == "$slot" ]]; then matches+=("$(dirname "$marker")"); fi
done
[[ ${#matches[@]} == 1 ]]
raw=${matches[0]}
tag=${raw##*isc-campaign-shell-}
mkdir -p "$output"
run() { local hosts=$1; shift; AMBIT_ANSIBLE_LIMIT="$hosts" ./deploy/ansible/run_white_lion_ansible.sh "$@"; }
run white-lion-login "$review/handoff/accounting.yml" -e slot="$slot" > "$output/accounting.log" 2>&1
run white-lion-login "$review/handoff/outputs.yml" -e slot="$slot" > "$output/science.log" 2>&1
run 'white-lion-login:white-lion-node1:white-lion-node2:white-lion-node3:white-lion-node4' "$review/storage/replay.yml" -e slot="$slot" -e tag="$tag" -e output="$output" -e campaign_reader_root="$reader" > "$output/reader.log" 2>&1
/opt/homebrew/bin/python3.11 "$review/handoff/closure.py" "$raw" > "$output/closure.json"
/opt/homebrew/bin/python3.11 "$review/storage/packet.py" "$slot" "$tag" "$output"
run white-lion-login "$review/storage/approve.yml" -e slot="$slot" -e packet="$output/packet.json" > "$output/approval.log" 2>&1
