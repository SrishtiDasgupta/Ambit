#!/usr/bin/env bash
# Run one fixed name-independent admission control from the repository root.
set -euo pipefail

tag=${1:?Supply a unique f23 tag}
bundle=${2:?Supply the local fixed Hermes control bundle}
test -s "$bundle"
case "$tag" in f23*[!a-z0-9]*|f23|*[!a-z0-9]*) exit 64 ;; f23*) ;; *) exit 64 ;; esac
out="temp/isc-campaign-shell-$tag"
scope='head:login:compute'
workers='white-lion-node1,white-lion-node2,white-lion-node3,white-lion-node4'
hosts="white-lion-login,$workers"
candidate='review/isc27_v4/stage_campaign/analysis_f25/observer-candidate.json'
mkdir -p "$out"

run() {
    local limit=$1
    shift
    AMBIT_ANSIBLE_LIMIT="$limit" ./deploy/ansible/run_white_lion_ansible.sh "$@"
}

restore() {
    run "$scope" deploy/ansible/isc_f23_prolog_config.yml \
        -e f23_action=restore -e "f23_tag=$tag" > "$out/restore.log" 2>&1
    run "$scope" deploy/ansible/isc_f23_prolog_config.yml \
        -e f23_action=inspect -e "f23_tag=${tag}restored" > "$out/inspect.log" 2>&1
}

run "$scope" deploy/ansible/campaign_storage_preflight.yml \
    -e campaign_require_storage=true -e campaign_expected_storage_hosts=19 \
    -e observer_free_minimum=2147483648 -e shared_free_minimum=10737418240 > "$out/storage.log" 2>&1
run "$scope" deploy/ansible/isc_f23_prolog_config.yml \
    -e f23_action=enable -e "f23_tag=$tag" -e f23_mode=gate -e f23_uid=39200065 \
    -e f23_watchdog_seconds=120 -e f23_name_independent=true > "$out/enable.log" 2>&1
trap restore EXIT
rc=0
run "$hosts" deploy/ansible/isc_campaign_shell_control.yml \
    -e "qualification_tag=$tag" -e qualification_observer_stage=stage_f24 \
    -e qualification_subset=name-independent -e "qualification_bundle=$bundle" \
    -e "qualification_candidate=$candidate" > "$out/control.log" 2>&1 || rc=$?
restore
trap - EXIT
run "$workers" deploy/ansible/isc_f23_prolog_receipts.yml -e "f23_tag=$tag" > "$out/gates.log" 2>&1 || rc=$?
run "$hosts" deploy/ansible/isc_campaign_shell_export.yml -e "qualification_tag=$tag" > "$out/export.log" 2>&1 || rc=$?
exit "$rc"
