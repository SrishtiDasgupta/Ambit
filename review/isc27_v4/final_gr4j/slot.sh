#!/bin/bash
set -euo pipefail
: "${AMBIT_WHITE_LION_PROTOCOL_TOKEN:?reservation required}"
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../../.." && pwd)
slot=$1
logs=${2:?"slot attempt directory required"}
hosts=white-lion-login:white-lion-node1:white-lion-node2:white-lion-node3:white-lion-node4
cd "$repo"
AMBIT_ANSIBLE_LIMIT=$hosts ./deploy/ansible/run_white_lion_ansible.sh review/isc27_v4/final_gr4j/rotate.yml > "$logs/rotation.log" 2>&1
AMBIT_ANSIBLE_LIMIT=head:login:compute ./deploy/ansible/run_white_lion_ansible.sh review/isc27_v4/delegation_suite/final/storage.yml > "$logs/storage.log" 2>&1
cd "$repo/temp/final-gr4j-dispatch"
bash review/isc27_v4/stage_campaign/final_freeze/deployment/dispatch.sh "$slot" > "$logs/dispatch.log" 2>&1
AMBIT_ANSIBLE_LIMIT=white-lion-login ./deploy/ansible/run_white_lion_ansible.sh review/isc27_v4/final_gr4j/export.yml -e "slot=$slot" -e "output=$PWD/temp/$slot.closure.b64" > "$logs/export.log" 2>&1
