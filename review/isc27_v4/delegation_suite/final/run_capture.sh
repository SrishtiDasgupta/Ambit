#!/bin/bash
# Called inside the window's UID reservation with an already-built, frozen bundle.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../../../.." && pwd)
cd "$repo"
tag=${1:?window tag}
label=${2:?window reservation}
output=${3:?empty output directory}
[[ "$tag" =~ ^f23e2e[0-9]+$ && "$label" =~ ^suite-[a-z0-9-]+-[abcdefg]$ && "$output" == /* ]]
: "${AMBIT_WHITE_LION_PROTOCOL_TOKEN:?window reservation required}"
slot=isc-campaign-shell-$tag
bundle="$repo/temp/$slot"
base="$here/../../stage_campaign/final_freeze"
reader=/nfshome/ambit-final-releases/65c8bdfe5bbd1767d2f6a538f9a57040edcc763c
workers=white-lion-node1:white-lion-node2:white-lion-node3:white-lion-node4
hosts="white-lion-login:$workers"
mkdir -m 0700 "$output"
args=(-e "tag=$tag" -e "slot=$slot" -e "label=$label" -e "output=$output" -e "review_temp=$repo/temp" -e "campaign_reader_root=$reader")
run() {
    local phase=$1 limit=$2
    shift 2
    AMBIT_ANSIBLE_LIMIT="$limit" ./deploy/ansible/run_white_lion_ansible.sh "$@" > "$output/$phase.log" 2>&1 || {
        echo "Stopped at $phase. See $output/$phase.log" >&2
        return 1
    }
}
if [[ "$label" == *-g ]]; then
    (cd "$here" && /opt/homebrew/bin/python3.11 -c 'from qualify_g import verify_freeze; verify_freeze()')
else
(cd "$here" && /opt/homebrew/bin/python3.11 -c 'from pathlib import Path; from freeze import verify; verify(Path("freeze.json"))')
fi
test -s "$bundle/controls.pyz" && test -s "$bundle/operator-plan.json"
run relocate "$hosts" "$here/rotate.yml"
run storage head:login:compute "$here/storage.yml"
run provision "$hosts" "$here/provision.yml" "${args[@]}"
run claim "$hosts" "$base/e2e/claim.yml" "${args[@]}"
gate=0
receiver=0
proxy=0
finish() {
    local rc=$?
    trap - EXIT
    if ((proxy)); then run proxy-end "$hosts" deploy/ansible/isc_campaign_proxy_evidence.yml -e "proxy_trial=$tag" -e proxy_phase=end -e "proxy_evidence_output=$bundle" || rc=1; fi
    if ((receiver)); then run receiver-end "$hosts" "$base/deployment/receiver.yml" "${args[@]}" -e phase=end || rc=1; fi
    if ((gate)); then run restore head:login:compute deploy/ansible/isc_f23_prolog_config.yml -e f23_action=restore -e "f23_tag=$tag" || rc=1; fi
    return "$rc"
}
trap 'finish || exit 1' EXIT
gate=1
run enable head:login:compute deploy/ansible/isc_f23_prolog_config.yml -e f23_action=enable -e "f23_tag=$tag" -e f23_mode=gate -e f23_uid=39200065 -e f23_watchdog_seconds=120 -e f23_name_independent=true
receiver=1
run receiver-begin "$hosts" "$base/deployment/receiver.yml" "${args[@]}" -e phase=begin -e final_prefix_catalog=true -e writable_inventory=true
proxy=1
run proxy-begin "$hosts" deploy/ansible/isc_campaign_proxy_evidence.yml -e "proxy_trial=$tag" -e proxy_phase=begin -e "proxy_evidence_output=$bundle"
run control "$hosts" deploy/ansible/isc_campaign_shell_control.yml -e qualification_controller_slice=true -e "qualification_tag=$tag" -e qualification_observer_stage=stage_f24 -e qualification_subset=name-independent -e "qualification_bundle=temp/$slot/controls.pyz" -e "qualification_candidate=temp/$slot/candidate.json"
finish
/opt/homebrew/bin/python3.11 "$here/operator_status.py" "$bundle"
run gates "$workers" deploy/ansible/isc_f23_prolog_receipts.yml -e "f23_tag=$tag"
/opt/homebrew/bin/python3.11 "$here/rq4_gates.py" "$repo/temp/isc-f23-prolog" "$tag" "$output/rq4-gates.json"
run export "$hosts" deploy/ansible/isc_campaign_shell_export.yml -e "qualification_tag=$tag"
run accounting white-lion-login "$base/e2e/accounting.yml" "${args[@]}"
run journal white-lion-login "$base/../round1/handoff/journal.yml" -e "slot=$slot" -e "output=$bundle"
run assemble "$hosts" "$base/e2e/assemble.yml" "${args[@]}"
run replay "$hosts" "$base/e2e/replay.yml" "${args[@]}"
run collect white-lion-login "$here/collect.yml" "${args[@]}"
if [[ "$label" == *-f ]]; then
    exec /opt/homebrew/bin/python3.11 "$here/worker_control.py" "$tag" "$bundle" "$output"
fi
/opt/homebrew/bin/python3.11 "$here/prepare_evidence.py" "$(basename "$label" | awk -F- '{print toupper($NF)}')" "$bundle/operator-plan.json" "$output"
