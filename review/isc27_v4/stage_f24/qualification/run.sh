#!/usr/bin/env bash
# Run one fixed qualification window from the repository root.
set -euo pipefail

tag=$1
subset=$2
bundle=$3
out="temp/isc-campaign-shell-$tag"
scope='head:login:compute'
workers='white-lion-node1,white-lion-node2,white-lion-node3,white-lion-node4'
hosts="white-lion-login,$workers"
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

case "$subset" in
    qualification) set -- -e "qualification_fixture=${4:?Supply the independent scientific fixture}" ;;
    sustained) set -- -e "qualification_worker_helper=${4:?Supply the pinned sustained worker helper}" ;;
    *) exit 64 ;;
esac
if [[ -n ${F24_QUALIFICATION_CANDIDATE:-} ]]; then
    set -- "$@" -e "qualification_candidate=$F24_QUALIFICATION_CANDIDATE"
fi
test -s "$bundle"
run "$scope" deploy/ansible/campaign_storage_preflight.yml \
    -e campaign_require_storage=true -e campaign_expected_storage_hosts=19 \
    -e observer_free_minimum=2147483648 -e shared_free_minimum=10737418240 > "$out/storage.log" 2>&1
run "$scope" deploy/ansible/isc_f23_prolog_config.yml \
    -e f23_action=enable -e "f23_tag=$tag" -e f23_mode=gate -e f23_uid=39200065 \
    -e f23_watchdog_seconds=120 > "$out/enable.log" 2>&1
trap restore EXIT
if [[ $subset == qualification ]]; then
    run "$hosts" deploy/ansible/isc_campaign_proxy_evidence.yml -e "proxy_trial=$tag" \
        -e proxy_phase=begin -e "proxy_evidence_output=$PWD/$out" > "$out/proxy-begin.log" 2>&1
fi

rc=0
run "$hosts" deploy/ansible/isc_campaign_shell_control.yml \
    -e "qualification_tag=$tag" -e qualification_observer_stage=stage_f24 -e "qualification_subset=$subset" \
    -e "qualification_bundle=$bundle" "$@" > "$out/control.log" 2>&1 || rc=$?
if [[ $subset == qualification ]]; then
    run "$hosts" deploy/ansible/isc_campaign_proxy_evidence.yml -e "proxy_trial=$tag" \
        -e proxy_phase=end -e "proxy_evidence_output=$PWD/$out" > "$out/proxy-end.log" 2>&1 || rc=$?
fi
restore
trap - EXIT
run "$workers" deploy/ansible/isc_f23_prolog_receipts.yml -e "f23_tag=$tag" > "$out/gates.log" 2>&1 || rc=$?
run "$hosts" deploy/ansible/isc_campaign_shell_export.yml -e "qualification_tag=$tag" > "$out/export.log" 2>&1 || rc=$?
exit "$rc"
