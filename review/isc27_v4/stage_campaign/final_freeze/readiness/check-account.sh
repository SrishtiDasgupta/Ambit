#!/bin/bash
set -euo pipefail
d=review/isc27_v4/stage_campaign/final_freeze/readiness
run() { AMBIT_ANSIBLE_LIMIT="$1" ./deploy/ansible/run_white_lion_ansible.sh "$2"; }
hosts=white-lion-login,white-lion-node1,white-lion-node2,white-lion-node3,white-lion-node4
rc=0
run white-lion-login "$d/account.yml" > "$d/account.log" 2>&1 || rc=$?
run "$hosts" "$d/inventory.yml" > "$d/inventory.log" 2>&1
run "$hosts" "$d/packages.yml" > "$d/packages.log" 2>&1
exit "$rc"
