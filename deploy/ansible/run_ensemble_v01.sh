#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/../.."
[[ $# == 2 && $1 =~ ^ambit-worker-profiles-ens-e[0-9]{3}$ && $2 =~ ^[0-9a-f]{64}$ ]] || exit 2
run=$1
pin=$2
folder=temp/$run
[[ $(shasum -a 256 "$folder/plan.json" | cut -d' ' -f1) == "$pin" && ! -e $folder/observer-activate.log ]] || exit 2
jq -e '.schema=="ambit.ensemble-fixed/v1" and .workflow=="gr4j-shared-input/v1"' "$folder/plan.json" >/dev/null
[[ $(jq -er '.plan_sha256' "$folder/preview.json") == "$pin" ]] || exit 2
wrapper=./deploy/ansible/run_white_lion_ansible.sh
hosts=white-lion-login:white-lion-node4
host_json='["white-lion-login","white-lion-node4"]'
label=${run#ambit-}
session=obs-live-$label
stage=$(jq -er '.stage' "$folder/plan.json")
previous=$(jq -er '.selected_activation' "$folder/plan.json")

site() {
    AMBIT_ANSIBLE_LIMIT="$hosts" "$wrapper" "deploy/ansible/$1.yml" "${@:2}"
}
control() {
    site noaa_oisst_observer_control_v01 -e "observer_session_id=$session" -e "observer_session_stage_id=$stage" \
        -e "ambit_oisst_run_id=$run" -e "ambit_oisst_observer_action=$1" -e "{\"oisst_observed_hosts\":$host_json}"
}
close_capture() {
    trap - EXIT
    local failure=0
    control stop > "$folder/observer-stop.log" 2>&1 || failure=1
    site slurm_observer_session_audit_v01 -e "observer_audit_session_id=$session" -e "observer_audit_stage_id=$stage" \
        -e "observer_audit_id=obs-audit-$label" -e "{\"observer_audit_hosts\":$host_json}" > "$folder/observer-audit.log" 2>&1 || failure=1
    site ensemble_final -e "ensemble_run=$run" > "$folder/final-state.log" 2>&1 || failure=1
    return "$failure"
}
site slurm_observer_session_activate_v01 -e "observer_session_id=$session" -e "observer_session_stage_id=$stage" \
    -e "observer_session_previous_stage_id=$stage" -e "observer_session_previous_session_id=$previous" \
    -e "{\"observer_session_hosts\":$host_json}" -e observer_session_activate=true > "$folder/observer-activate.log" 2>&1
trap close_capture EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
rc=0
control check > "$folder/observer-check.log" 2>&1 || rc=1
while IFS= read -r name; do
    if (( rc )); then break; fi
    AMBIT_ANSIBLE_LIMIT=white-lion-login "$wrapper" deploy/ansible/ensemble_trial.yml \
        -e "ensemble_run=$run" -e "ensemble_case=$name" -e "ensemble_pin=$pin" > "$folder/$name-play.log" 2>&1 || rc=1
done < <(jq -r '.assignments[].case' "$folder/plan.json")
close_capture || rc=1
site slurm_observer_archive_replay_v01 -e "observer_archive_session_id=$session" -e "observer_archive_stage_id=$stage" \
    -e "observer_archive_replay_id=obs-replay-$label" -e observer_archive_analysis_parent=/var/lib/ambit/observer-sessions \
    -e "{\"observer_archive_replay_hosts\":$host_json}" > "$folder/archive-replay.log" 2>&1 || rc=1
site worker_profile_archive_v01 -e "ambit_profiles_id=$run" -e "observer_session_stage_id=$stage" \
    -e "{\"prof_hosts\":$host_json}" > "$folder/archive-export.log" 2>&1 || rc=1
exit "$rc"
