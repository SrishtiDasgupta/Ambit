#!/bin/bash
set -euo pipefail
round=review/isc27_v4/stage_campaign/round4
previous=h-v4-gr4j-03
for flow in noaa lammps gr4j; do
    slot=h-v4-$flow-04
    AMBIT_ANSIBLE_LIMIT=white-lion-login ./deploy/ansible/run_white_lion_ansible.sh \
        "$round/../round1/storage/relocate.yml" > "$round/$flow-storage.log" 2>&1
    AMBIT_ANSIBLE_LIMIT=head:login:compute ./deploy/ansible/run_white_lion_ansible.sh \
        "$round/../round1/dispatch.yml" -e slot="$slot" -e previous="$previous" > "$round/$flow.log" 2>&1
    bash "$round/../round2/close.sh" "$slot"
    previous=$slot
done
