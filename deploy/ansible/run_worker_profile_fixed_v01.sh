#!/usr/bin/env bash
set -euo pipefail
umask 077

if (( $# != 4 )) || [[ ! $1 =~ ^ambit-worker-profiles-[a-z0-9-]{1,20}$ ]]; then
    echo 'usage: run_worker_profile_fixed_v01.sh ID STAGE PRIOR_STAGE PRIOR_SESSION' >&2
    exit 2
fi
run=$1
stage=$2
previous_stage=$3
previous=$4
session="obs-live-${run#ambit-}"
playbooks=$(cd "$(dirname "$0")" && pwd)
repository=$(cd "$playbooks/../.." && pwd)
wrapper="$playbooks/run_white_lion_ansible.sh"
hosts=white-lion-login:white-lion-node4:white-lion-node5:white-lion-node6:white-lion-node7
hosts_json='["white-lion-login","white-lion-node4","white-lion-node5","white-lion-node6","white-lion-node7"]'
logs="$repository/temp/$run"
[[ -d $logs && ! -e "$logs/fixed-execution.json" ]] || exit 2
workload=lammps_worker_profile_fixed_v01.yml
if [[ $run == ambit-worker-profiles-cavity-* ]]; then
    workload=cavity_fixed_v01.yml
fi
if [[ $run == ambit-worker-profiles-heat-* ]]; then
    workload=heat_profile_fixed_v01.yml
fi
if [[ $run =~ ^ambit-worker-profiles-heat-ag2[1-5]$ ]]; then
    [[ ${AMBIT_HEAT_AGENT_PLAN_PIN:-} =~ ^[0-9a-f]{64}$ ]] || exit 2
    workload=heat_profile_agent_block_v01.yml
fi
if [[ $run == ambit-worker-profiles-noaa-* ]]; then
    workload=noaa_oisst_worker_profiles_fixed_v01.yml
    for host in white-lion-login white-lion-node4 white-lion-node5 white-lion-node6 white-lion-node7; do
        receipt="$repository/temp/noaa-worker-profile-preflight-$host.json"
        saved="$logs/preflight-$host.json"
        if [[ -e $saved ]]; then
            cmp -s "$receipt" "$saved"
        else
            install -m 0600 "$receipt" "$saved"
        fi
    done
fi
observer=(-e "observer_session_id=$session" -e "observer_session_stage_id=$stage")
study=()
if [[ $workload == heat_profile_agent_block_v01.yml ]]; then
    study=(-e "heat_agent_plan_pin=$AMBIT_HEAT_AGENT_PLAN_PIN" -e "heat_agent_block=$run")
fi
if [[ $run =~ ^ambit-worker-profiles-noaa-ag0[1-5]$ ]]; then
    [[ -f ${AMBIT_PROFILE_CAMPAIGN_PLAN:-} && ${AMBIT_PROFILE_CAMPAIGN_SHA256:-} =~ ^[0-9a-f]{64}$ ]] || exit 2
    study=(-e "ambit_profile_campaign_plan=$AMBIT_PROFILE_CAMPAIGN_PLAN" \
           -e "ambit_profile_campaign_sha256=$AMBIT_PROFILE_CAMPAIGN_SHA256")
fi
armed=false

control() {
    AMBIT_ANSIBLE_LIMIT="$hosts" "$wrapper" "$playbooks/noaa_oisst_observer_control_v01.yml" \
        "${observer[@]}" -e "ambit_oisst_run_id=$run" -e "ambit_oisst_observer_action=$1"
}

finish() {
    local status=$?
    trap - EXIT
    if [[ $armed == true ]]; then
        control stop > "$logs/observer-stop.log" 2>&1 || status=1
        AMBIT_ANSIBLE_LIMIT="$hosts" "$wrapper" "$playbooks/slurm_observer_session_audit_v01.yml" \
            -e "observer_audit_session_id=$session" -e "observer_audit_stage_id=$stage" \
            -e "observer_audit_id=obs-audit-${run#ambit-}" -e "{\"observer_audit_hosts\":$hosts_json}" \
            > "$logs/observer-audit.log" 2>&1 || status=1
    fi
    exit "$status"
}

trap finish EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

AMBIT_ANSIBLE_LIMIT="$hosts" "$wrapper" "$playbooks/slurm_observer_session_activate_v01.yml" \
    "${observer[@]}" -e "observer_session_previous_stage_id=$previous_stage" \
    -e "observer_session_previous_session_id=$previous" -e "{\"observer_session_hosts\":$hosts_json}" \
    -e observer_session_activate=true > "$logs/observer-activate.log" 2>&1
armed=true
control check > "$logs/observer-check.log" 2>&1
AMBIT_ANSIBLE_LIMIT=white-lion-login "$wrapper" "$playbooks/$workload" \
    "${observer[@]}" ${study[@]+"${study[@]}"} -e "ambit_profiles_id=$run" > "$logs/fixed-execution.log" 2>&1
