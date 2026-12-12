#!/bin/bash
set -euo pipefail
d=review/isc27_v4/stage_campaign/final_freeze/deployment
group=fr$(date -u +%s)
out="$d/$group"
mkdir "$out"
run() { local hosts=$1; shift; AMBIT_ANSIBLE_LIMIT="$hosts" ./deploy/ansible/run_white_lion_ansible.sh "$@"; }
hosts=white-lion-login:white-lion-node1:white-lion-node2:white-lion-node3:white-lion-node4
run "$hosts" "$d/site_state.yml" > "$out/before.log" 2>&1
pin=$(shasum -a 256 "$d/../../option_b/projects/gr4j/inputs/current.dly" | cut -d' ' -f1)
[[ $(grep -c "$pin  /var/lib/gr4j/forcing/current.dly" "$out/before.log") == 4 ]]
wall=$(sed -nE 's/.* MaxTime=(UNLIMITED|[0-9]{2}:[0-9]{2}:[0-9]{2}) .*/\1/p' "$out/before.log")
[[ -n "$wall" ]]
run white-lion-login "$d/install.yml" > "$out/install.log" 2>&1
restore() { run "$hosts" "$d/reset_restore.yml" -e wall="$wall" > "$out/restored.log" 2>&1; }
trap restore EXIT
previous=
for assignment in a-plain b-variant c-plain; do
    slot="rdcontrol-$group$assignment"
    run head:login:compute "$d/pretrial.yml" -e slot="$slot" -e previous="$previous" > "$out/$assignment.log" 2>&1
    previous=$slot
done
restore
trap - EXIT
