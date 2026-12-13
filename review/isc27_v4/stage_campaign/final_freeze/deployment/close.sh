#!/bin/bash
set -eu -o pipefail
slot=${1:?}
d=review/isc27_v4/stage_campaign/final_freeze/deployment
python3 "$d/gates.py" "$d/../schedule.json" "$slot" >/dev/null
review=review/isc27_v4/stage_campaign/round1
round=${slot##*-}
reader=${AMBIT_FINAL_READER_ROOT:?integrated root-owned package required}
output="$PWD/$d/../results/$slot"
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
run 'white-lion-login:white-lion-node1:white-lion-node2:white-lion-node3:white-lion-node4' "$d/assemble.yml" -e slot="$slot" -e tag="$tag" -e campaign_reader_root="$reader" > "$output/catalog.log" 2>&1
run 'white-lion-login:white-lion-node1:white-lion-node2:white-lion-node3:white-lion-node4' "$d/replay.yml" -e slot="$slot" -e tag="$tag" -e output="$output" -e campaign_reader_root="$reader" > "$output/reader.log" 2>&1
/opt/homebrew/bin/python3.11 "$review/handoff/closure.py" "$raw" > "$output/closure.json"
/opt/homebrew/bin/python3.11 "$d/packet.py" "$slot" "$tag" "$output"
python3 "$d/gates.py" "$d/../schedule.json" "$slot" "$output/packet.json"
run white-lion-login "$d/approve.yml" -e slot="$slot" -e packet="$output/packet.json" > "$output/approval.log" 2>&1

# Approval follows archive closure and verification. Retire only this trial's local copies.
run 'white-lion-node1:white-lion-node2:white-lion-node3:white-lion-node4' "$d/custody.yml" -e require_closed_copy=true -e "{\"tags_to_archive\":[\"isc-campaign-shell-$tag\"]}" > "$output/custody.log" 2>&1
