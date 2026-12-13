#!/bin/bash
set -eu -o pipefail
d=review/isc27_v4/stage_campaign/final_freeze/e2e
tag=${AMBIT_E2E_TAG:-$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["tag"])' "$d/build.json")}
[[ "$tag" =~ ^f23e2e[0-9]+$ ]]
slot=isc-campaign-shell-$tag
out="$PWD/temp/$slot"
base="$d/../deployment"
root=/nfshome/ambit-final-releases/ee1d8e9f8852bd4990b58dc1f4da77fabe4ea74b
closure_revision=33d1ef8f673f00f499c3e66c875a28a22a464e2d
prefix_catalog=false
if [[ ${AMBIT_E2E_FIXTURE:-fixture} == ../ownership/live/fixture ]]; then
    closure_revision=ccc6ccb3ca299174416321fca2d3a8530fc70d84
    root=/nfshome/ambit-final-releases/$closure_revision
    prefix_catalog=true
fi
if [[ ${AMBIT_E2E_FIXTURE:-fixture} == ../../stable_launcher/fixture || ${AMBIT_E2E_FIXTURE:-fixture} == ../../writable_guard/fixture ]]; then
    closure_revision=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["source_revision"])' "$base/reader-package.json")
    root=/nfshome/ambit-final-releases/$closure_revision
    prefix_catalog=true
fi
workers=white-lion-node1,white-lion-node2,white-lion-node3,white-lion-node4
hosts="white-lion-login,$workers"
mkdir -p "$d/$tag"
log="$PWD/$d/$tag"
run() { local phase=$1 limit=$2; shift 2; AMBIT_ANSIBLE_LIMIT="$limit" ./deploy/ansible/run_white_lion_ansible.sh "$@" > "$log/$phase.log" 2>&1; }
args=(-e "tag=$tag" -e "slot=$slot" -e "campaign_reader_root=$root")
case ${1:-preflight} in
preflight)
 run storage head:login:compute deploy/ansible/campaign_storage_preflight.yml -e campaign_require_storage=true -e campaign_expected_storage_hosts=19 -e observer_free_minimum=2147483648 -e shared_free_minimum=10737418240
 run fixture "$hosts" "$d/${AMBIT_E2E_FIXTURE:-fixture}.yml" "${args[@]}"
 ;;
capture)
 test -s "$log/storage.log" && test -s "$log/fixture.log"
 run claim "$hosts" "$d/claim.yml" "${args[@]}"
 restore() { run restore head:login:compute deploy/ansible/isc_f23_prolog_config.yml -e f23_action=restore -e f23_tag="$tag"; }
 run enable head:login:compute deploy/ansible/isc_f23_prolog_config.yml -e f23_action=enable -e f23_tag="$tag" -e f23_mode=gate -e f23_uid=39200065 -e f23_watchdog_seconds=120 -e f23_name_independent=true
 trap restore EXIT
 writable_inventory=false
 if [[ ${AMBIT_E2E_FIXTURE:-fixture} == ../../writable_guard/fixture ]]; then writable_inventory=true; fi
 run receiver-begin "$hosts" "$base/receiver.yml" "${args[@]}" -e phase=begin -e "final_prefix_catalog=$prefix_catalog" -e "writable_inventory=$writable_inventory"
 finish() { run receiver-end "$hosts" "$base/receiver.yml" "${args[@]}" -e phase=end; restore; }
 trap finish EXIT
 run proxy-begin "$hosts" deploy/ansible/isc_campaign_proxy_evidence.yml -e proxy_trial="$tag" -e proxy_phase=begin -e proxy_evidence_output="$out"
 rc=0
 run control "$hosts" deploy/ansible/isc_campaign_shell_control.yml -e qualification_controller_slice=true -e qualification_tag="$tag" -e qualification_observer_stage=stage_f24 -e qualification_subset=name-independent -e qualification_bundle="temp/$slot/controls.pyz" -e qualification_candidate="temp/$slot/candidate.json" || rc=1
 run proxy-end "$hosts" deploy/ansible/isc_campaign_proxy_evidence.yml -e proxy_trial="$tag" -e proxy_phase=end -e proxy_evidence_output="$out" || rc=1
 run receiver-end "$hosts" "$base/receiver.yml" "${args[@]}" -e phase=end || rc=1
 restore || rc=1
 trap - EXIT
 run gates "$workers" deploy/ansible/isc_f23_prolog_receipts.yml -e f23_tag="$tag" || rc=1
 run export "$hosts" deploy/ansible/isc_campaign_shell_export.yml -e qualification_tag="$tag" || rc=1
 exit "$rc"
 ;;
accounting)
 run accounting white-lion-login "$d/accounting.yml" "${args[@]}"
 ;;
close)
 closure_root=${AMBIT_QUALIFICATION_CLOSURE_ROOT:?full installed collector revision required}
 [[ "$closure_root" == "/nfshome/ambit-final-releases/$closure_revision" ]]
 args=(-e "tag=$tag" -e "slot=$slot" -e "campaign_reader_root=$closure_root")
 printf '%s\n' "$closure_root" > "$log/closure-root.txt"
 run journal white-lion-login "$d/../../round1/handoff/journal.yml" -e slot="$slot" -e output="$out"
 test -s "$log/accounting.log" && grep -q "failed=0" "$log/accounting.log" || exit 1
 run assemble "$hosts" "$d/assemble.yml" "${args[@]}"
 run reader "$hosts" "$d/replay.yml" "${args[@]}" -e output="$log"
 run normalizer white-lion-login "$d/normalize.yml" "${args[@]}" -e output="$log"
 ;;
esac
