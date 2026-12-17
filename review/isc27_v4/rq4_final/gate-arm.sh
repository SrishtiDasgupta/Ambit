#!/bin/bash
set -euo pipefail
export ANSIBLE_SSH_ARGS='-o ControlMaster=auto -o ControlPersist=30s -o ServerAliveInterval=10 -o ServerAliveCountMax=3 -o ConnectTimeout=10'
export ANSIBLE_SSH_CONTROL_PATH_DIR
ANSIBLE_SSH_CONTROL_PATH_DIR=$(mktemp -d /tmp/ambit-rq4-XXXXXX)
here=$(cd "$(dirname "$0")" && pwd)
suite="$here/../delegation_suite/final"
base="$here/../stage_campaign/final_freeze"
label=$1 tag=$2 width=$3 output=$4 workload=gate
: "${AMBIT_WHITE_LION_PROTOCOL_TOKEN:?reservation required}"
hosts=white-lion-login:white-lion-node1:white-lion-node2:white-lion-node3:white-lion-node4
workers=white-lion-node1:white-lion-node2:white-lion-node3:white-lion-node4
slot=isc-campaign-shell-$tag
py=/opt/homebrew/bin/python3.11
args=(-e "width=$width" -e "campaign_reader_root=/nfshome/ambit-final-releases/65c8bdfe5bbd1767d2f6a538f9a57040edcc763c" -e "label=$label" -e "tag=$tag" -e "slot=$slot" -e "review_temp=$PWD/temp" -e "workload=$workload" -e "output=$output")
run() {
    local phase=$1 limit=$2
    shift 2
    local task_timeout=${ANSIBLE_TASK_TIMEOUT:-0}
    case "$phase" in enable|restore) task_timeout=90 ;; esac
    ANSIBLE_TASK_TIMEOUT="$task_timeout" AMBIT_ANSIBLE_LIMIT=$limit ./deploy/ansible/run_white_lion_ansible.sh "$@" "${args[@]}" > "$output/$phase.log" 2>&1
}
run rotate "$hosts" "$suite/rotate.yml"
run storage head:login:compute "$suite/storage.yml"
    "$py" "$here/bundle.py" "$tag" "$label"
    run provision "$hosts" "$suite/provision.yml"
    run claim white-lion-login "$base/e2e/claim.yml"
    run stage white-lion-login "$here/gate_stage.yml"
    run association-in white-lion-login "$here/association.yml" -e association_phase=verify
    wide=0
    restore_assoc() {
        if ((wide)); then run association-back white-lion-login "$here/association.yml" -e association_phase=restore; fi
    }
    if ((width>3)); then
        wide=1
        trap 'restore_assoc || exit 1' EXIT
        if ! run association-up white-lion-login "$here/association.yml" -e association_phase=widen; then
            restore_assoc
            wide=0
            touch "$output/association-unavailable"
            exit 0
        fi
    fi
    gate=0 receiver=0
    close() {
        local rc=0
        if ((receiver)); then run receiver-end "$hosts" "$base/deployment/receiver.yml" -e phase=end || rc=1; fi
        if ((gate)); then run restore head:login:compute deploy/ansible/isc_f23_prolog_config.yml -e f23_action=restore -e "f23_tag=$tag" || rc=1; fi
        return "$rc"
    }
    trap 'rc=0; close || rc=1; restore_assoc || rc=1; if ((rc)); then exit 1; fi' EXIT
    gate=1
    run enable head:login:compute deploy/ansible/isc_f23_prolog_config.yml -e f23_action=enable -e "f23_tag=$tag" -e f23_mode=gate -e f23_uid=39200065 -e f23_watchdog_seconds=120 -e f23_name_independent=true
    receiver=1
    run receiver-begin "$hosts" "$base/deployment/receiver.yml" -e phase=begin -e final_prefix_catalog=true -e writable_inventory=true
    run control "$hosts" deploy/ansible/isc_campaign_shell_control.yml -e qualification_controller_slice=true -e "qualification_tag=$tag" -e qualification_observer_stage=stage_f24 -e qualification_subset=name-independent -e "qualification_bundle=temp/$slot/controls.pyz" -e "qualification_candidate=temp/$slot/candidate.json"
    close
    restore_assoc
    trap - EXIT
    "$py" "$suite/operator_status.py" "temp/$slot"
    run gates "$workers" deploy/ansible/isc_f23_prolog_receipts.yml -e "f23_tag=$tag"
    "$py" "$suite/rq4_gates.py" "$PWD/temp/isc-f23-prolog" "$tag" "$output/gates.json"
    run export "$hosts" deploy/ansible/isc_campaign_shell_export.yml -e "qualification_tag=$tag"
run acks white-lion-login "$here/gate_result.yml"
