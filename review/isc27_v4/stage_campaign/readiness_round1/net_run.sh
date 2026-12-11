#!/bin/bash
set -eu
tag=${1:?}
out=$PWD/temp/isc-campaign-shell-$tag
R=review/isc27_v4/stage_campaign/readiness_round1
proxy() {
 AMBIT_ANSIBLE_LIMIT=white-lion-login,white-lion-node1,white-lion-node2,white-lion-node3,white-lion-node4 ./deploy/ansible/run_white_lion_ansible.sh deploy/ansible/isc_campaign_proxy_evidence.yml -e proxy_trial="$tag" -e proxy_phase="$1" -e proxy_evidence_output="$out" > "$out/proxy-$1.log" 2>&1
}
proxy begin
trap 'proxy end' EXIT
bash "$R/run_control.sh" "$tag"
