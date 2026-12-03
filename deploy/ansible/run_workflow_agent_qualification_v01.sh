#!/usr/bin/env bash
set -euo pipefail
umask 077
[[ $# == 3 && $2 =~ ^ambit-worker-profiles-((heat-sh|traj-t|ens-e)[29][0-9]{2}|traj-t(30[1-9]|31[0-9]|320)|ens-e(33[1-9]|34[0-9]|350))$ && $3 =~ ^[a-f0-9]{64}$ ]] || exit 2
case "$1:$2" in
    heat:ambit-worker-profiles-heat-sh*) play=seeded_heat; prefix=heat ;;
    trajectory:ambit-worker-profiles-traj-t*) play=trajectory; prefix=traj ;;
    ensemble:ambit-worker-profiles-ens-e*) play=ensemble; prefix=ensemble ;;
    *) exit 2 ;;
esac
cd "$(dirname "$0")/../.."
run=$2
pin=$3
root=temp/$run
plan=$root/plan.json
[[ $(shasum -a 256 "$plan" | cut -d' ' -f1) == "$pin" && ! -e $root/observer-activate.log ]] || exit 2
jq -e --arg run "$run" '.run_id==$run and
    ((.purpose=="agent-qualification" and .agent_assignment.id==($run+"/agent")) or
     (.purpose=="observer-qualification" and .observer_release != null and (.assignments|length)>0) or
     (.purpose=="observer-calibration" and .observer_release != null and .assignments==[]))' "$plan" >/dev/null
if [[ $run =~ ens-e(33[1-9]|34[0-9]|350)$ ]]; then
    jq -e '.adapter_revision == "ambit.ensemble-archive-input/v1"' "$plan" >/dev/null
fi
if [[ $run =~ [23][0-9]{2}$ ]]; then
    jq -e '.purpose=="agent-qualification" and .launch_path=="paper-agent/v1" and .assignments==[]' "$plan" >/dev/null
fi
stage=$(jq -er .stage "$plan")
observer=$(python3 -B -m src.ambit.campaign_observer_release "$plan")
previous_stage=$(jq -r --arg stage "$stage" '.previous_stage // $stage' <<<"$observer")
hosts=$(jq -er '.hosts | keys | join(":")' "$plan")
list=$(jq -ec '.hosts | keys' "$plan")
previous=$(jq -ec .qualification_predecessors "$plan")
leader=$(jq -er '."white-lion-login"' <<<"$previous")
label=${run#ambit-}
session=obs-live-$label
w=./deploy/ansible/run_white_lion_ansible.sh
site() { AMBIT_ANSIBLE_LIMIT="$hosts" "$w" "deploy/ansible/$1.yml" "${@:2}"; }
control() {
    site noaa_oisst_observer_control_v01 -e "observer_session_id=$session" -e "observer_session_stage_id=$stage" \
        -e "ambit_oisst_run_id=$run" -e "ambit_oisst_observer_action=$1" -e "{\"oisst_observed_hosts\":$list}"
}
close() {
    trap - EXIT
    local failed=0
    control stop >"$root/observer-stop.log" 2>&1 || failed=1
    site slurm_observer_session_audit_v01 -e "observer_audit_session_id=$session" \
        -e "observer_audit_stage_id=$stage" -e "observer_audit_id=obs-audit-$label" \
        -e "{\"observer_audit_hosts\":$list}" >"$root/observer-audit.log" 2>&1 || failed=1
    if [[ "$observer" != null ]]; then
        site workflow_agent_final_v01 -e "workflow_agent_run=$run" >"$root/final-state.log" 2>&1 || failed=1
        site campaign_observer_restore_v01 -e "campaign_observer_run=$run" >"$root/observer-restore.log" 2>&1 || failed=1
    fi
    return "$failed"
}

AMBIT_ANSIBLE_LIMIT=white-lion-login:white-lion-node4:white-lion-node5:white-lion-node6:white-lion-node7 \
    "$w" deploy/ansible/campaign_storage_preflight.yml -e campaign_require_storage=true >"$root/storage.log" 2>&1
site slurm_observer_session_activate_v01 -e "observer_session_id=$session" -e "observer_session_stage_id=$stage" \
    -e "observer_session_previous_stage_id=$previous_stage" -e "observer_session_previous_session_id=$leader" \
    -e "{\"observer_session_hosts\":$list,\"observer_session_previous_sessions\":$previous}" \
    -e observer_session_activate=true >"$root/observer-activate.log" 2>&1
trap close EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
status=0
control check >"$root/observer-check.log" 2>&1 || status=1
if (( status == 0 )); then
    if jq -e '.purpose == "observer-calibration"' "$plan" >/dev/null; then
        site campaign_observer_socket_control_v01 -e "campaign_observer_run=$run" >"$root/socket-control.log" 2>&1 || status=1
    fi
    cases=()
    controls_first=false
    if jq -e '.purpose == "agent-qualification" and .adapter_revision == "ambit.ensemble-archive-input/v1" and .launch_path != "paper-agent/v1"' "$plan" >/dev/null; then
        controls_first=true
    elif jq -e '.purpose == "agent-qualification"' "$plan" >/dev/null; then
        cases+=(agent)
    fi
    if jq -e '.purpose == "observer-qualification" or (.execution_contract == "ambit.measured-execution/v1" and .launch_path != "paper-agent/v1")' "$plan" >/dev/null; then
        while IFS= read -r case_name; do
            [[ $case_name =~ ^[a-z][a-z0-9-]+$ ]] || exit 2
            cases+=("$case_name")
        done < <(jq -r '.assignments[].case' "$plan")
    fi
    if [[ $controls_first == true ]]; then cases+=(agent); fi
    for case_name in ${cases[@]+"${cases[@]}"}; do
        if [[ $controls_first == true && $case_name == agent && $status != 0 ]]; then break; fi
        AMBIT_ANSIBLE_LIMIT=white-lion-login "$w" "deploy/ansible/${play}_trial.yml" \
            -e "${prefix}_run=$run" -e "${prefix}_case=$case_name" -e "${prefix}_pin=$pin" \
            >"$root/$case_name-play.log" 2>&1 || status=1
    done
fi
close || status=1
if [[ "$observer" == null ]]; then
    site workflow_agent_final_v01 -e "workflow_agent_run=$run" >"$root/final-state.log" 2>&1 || status=1
fi
site slurm_observer_archive_replay_v01 -e "observer_archive_session_id=$session" \
    -e "observer_archive_stage_id=$stage" -e "observer_archive_replay_id=obs-replay-$label" \
    -e observer_archive_analysis_parent=/var/lib/ambit/observer-sessions \
    -e "{\"observer_archive_replay_hosts\":$list}" >"$root/archive-replay.log" 2>&1 || status=1
site worker_profile_archive_v01 -e "ambit_profiles_id=$run" -e "observer_session_stage_id=$stage" \
    -e "{\"prof_hosts\":$list}" >"$root/archive-export.log" 2>&1 || status=1
exit "$status"
