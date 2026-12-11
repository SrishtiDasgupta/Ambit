#!/bin/bash
set -euo pipefail
R=review/isc27_v4/stage_campaign/readiness_round1
run() { AMBIT_ANSIBLE_LIMIT=head:login:compute ./deploy/ansible/run_white_lion_ansible.sh "$@"; }
previous=
for slot in rdcontrol-r1a-plain rdcontrol-r1b-variant rdcontrol-r1c-plain; do
 run "$R/../option_b/verification/trial.yml" -e slot="$slot" -e previous="$previous" > "$R/$slot.log" 2>&1
 previous=$slot
done
run "$R/teardown.yml" -e last_slot="$previous" > "$R/reset-restored.log" 2>&1
