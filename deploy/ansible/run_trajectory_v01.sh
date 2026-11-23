#!/usr/bin/env bash
set -euo pipefail
umask 077
[[ $# == 2 && $1 =~ ^ambit-worker-profiles-traj-t[0-9]{3}$ && $2 =~ ^[0-9a-f]{64}$ ]] || exit 2
cd "$(dirname "$0")/../.."
run=$1
pin=$2
root=temp/$run
[[ -f $root/plan.json && ! -e $root/observer-activate.log ]] || exit 2
[[ $(shasum -a 256 "$root/plan.json" | cut -d' ' -f1) == "$pin" ]] || exit 2
jq -e '.schema=="ambit.trajectory-fixed/v1" and .workflow=="lammps-lj-pair-histogram/v1"' "$root/plan.json" >/dev/null
[[ -f $root/preview-$pin.json ]] || exit 2
w=./deploy/ansible/run_white_lion_ansible.sh
play=deploy/ansible
hosts=white-lion-login:white-lion-node4:white-lion-node5:white-lion-node6:white-lion-node7
list='["white-lion-login","white-lion-node4","white-lion-node5","white-lion-node6","white-lion-node7"]'
label=${run#ambit-}
session=obs-live-$label
stage=$(jq -er '.stage' "$root/plan.json")
previous=$(jq -er '.selected_activation' "$root/plan.json")
site() { AMBIT_ANSIBLE_LIMIT="$hosts" "$w" "$play/$1.yml" "${@:2}"; }
control() { site noaa_oisst_observer_control_v01 -e "observer_session_id=$session" -e "observer_session_stage_id=$stage" -e "ambit_oisst_run_id=$run" -e "ambit_oisst_observer_action=$1"; }
close_capture() {
    trap - EXIT
    local errors=0
    control stop > "$root/observer-stop.log" 2>&1 || errors=1
    site slurm_observer_session_audit_v01 -e "observer_audit_session_id=$session" -e "observer_audit_stage_id=$stage" -e "observer_audit_id=obs-audit-$label" -e "{\"observer_audit_hosts\":$list}" > "$root/observer-audit.log" 2>&1 || errors=1
    site trajectory_final -e "traj_run=$run" > "$root/final-state.log" 2>&1 || errors=1
    return "$errors"
}
site slurm_observer_session_activate_v01 -e "observer_session_id=$session" -e "observer_session_stage_id=$stage" -e "observer_session_previous_stage_id=$stage" -e "observer_session_previous_session_id=$previous" -e "{\"observer_session_hosts\":$list}" -e observer_session_activate=true > "$root/observer-activate.log" 2>&1
trap close_capture EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
rc=0
control check > "$root/observer-check.log" 2>&1 || rc=1
while IFS= read -r name; do
    if (( rc != 0 )); then break; fi
    AMBIT_ANSIBLE_LIMIT=white-lion-login "$w" "$play/trajectory_trial.yml" -e "traj_run=$run" -e "traj_case=$name" -e "traj_pin=$pin" > "$root/$name-play.log" 2>&1 || rc=1
done < <(jq -r '.assignments[].case' "$root/plan.json")
close_capture || rc=1
site slurm_observer_archive_replay_v01 -e "observer_archive_session_id=$session" -e "observer_archive_stage_id=$stage" -e "observer_archive_replay_id=obs-replay-$label" -e observer_archive_analysis_parent=/var/lib/ambit/observer-sessions -e "{\"observer_archive_replay_hosts\":$list}" > "$root/archive-replay.log" 2>&1 || rc=1
site worker_profile_archive_v01 -e "ambit_profiles_id=$run" -e "observer_session_stage_id=$stage" > "$root/archive-export.log" 2>&1 || rc=1
exit "$rc"
