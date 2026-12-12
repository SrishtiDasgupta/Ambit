#!/bin/bash
set -euo pipefail
tag=${1:?unique f23 slot}
minutes=${2:-20}
out=temp/isc-campaign-shell-$tag
test -s "$out/controls.pyz"
run() { local hosts=$1; shift; AMBIT_ANSIBLE_LIMIT="$hosts" ./deploy/ansible/run_white_lion_ansible.sh "$@"; }
workers=white-lion-node1,white-lion-node2,white-lion-node3,white-lion-node4
hosts=white-lion-login,$workers
all=head:login:compute
run "$all" deploy/ansible/campaign_storage_preflight.yml -e campaign_require_storage=true -e campaign_expected_storage_hosts=19 -e observer_free_minimum=2147483648 -e shared_free_minimum=10737418240 > "$out/storage.log" 2>&1
run "$all" deploy/ansible/isc_f23_prolog_config.yml -e f23_action=enable -e f23_campaign_minutes="$minutes" -e f23_tag="$tag" -e f23_mode=gate -e f23_uid=39200065 -e f23_watchdog_seconds=120 -e f23_name_independent=true > "$out/enable.log" 2>&1
restore() { run "$all" deploy/ansible/isc_f23_prolog_config.yml -e f23_action=restore -e f23_tag="$tag" > "$out/restore.log" 2>&1; }
trap restore EXIT
rc=0
run "$hosts" deploy/ansible/isc_campaign_shell_control.yml -e qualification_controller_slice=true -e qualification_tag="$tag" -e qualification_observer_stage=stage_f24 -e qualification_lifecycle_minutes="$minutes" -e qualification_lifecycle_control=true -e qualification_subset=name-independent -e qualification_bundle="$out/controls.pyz" -e qualification_candidate=review/isc27_v4/stage_campaign/readiness_round1/capture.json > "$out/control.log" 2>&1 || rc=$?
restore
trap - EXIT
run "$workers" deploy/ansible/isc_f23_prolog_receipts.yml -e f23_tag="$tag" > "$out/gates.log" 2>&1
run "$hosts" deploy/ansible/isc_campaign_shell_export.yml -e qualification_tag="$tag" > "$out/export.log" 2>&1
exit "$rc"
