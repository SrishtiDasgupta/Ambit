#!/usr/bin/env bash
set -euo pipefail
umask 077

if (( $# != 3 )) || [[ ! $1 =~ ^ambit-worker-profiles-noaa-(h[ca]|r[cfam])[0-9]{3}$ ]]; then
    echo 'usage: run_hermes_qualification_v01.sh RUN_ID PREVIOUS_STAGE PREVIOUS_SESSION' >&2
    exit 2
fi
playbooks=$(cd "$(dirname "$0")" && pwd)
repository=$(cd "$playbooks/../.." && pwd)
id=$1
label=${id#ambit-}
stage=obs-stage-20261121-worker-profiles-001
logs="$repository/temp/$id"
wrapper="$playbooks/run_white_lion_ansible.sh"
workers=white-lion-node4:white-lion-node5:white-lion-node6:white-lion-node7
hosts="white-lion-login:$workers"
hosts_json='["white-lion-login","white-lion-node4","white-lion-node5","white-lion-node6","white-lion-node7"]'
[[ -f "$logs/bundle.json" && ! -e "$logs/runtime-pins.log" ]] || exit 2
[[ ${AMBIT_HERMES_BUNDLE_PIN:-} =~ ^[0-9a-f]{64}$ && -n ${AMBIT_HERMES_PYTHON:-} ]] || exit 2
[[ $(shasum -a 256 "$logs/bundle.json" | cut -d' ' -f1) == "$AMBIT_HERMES_BUNDLE_PIN" ]] || exit 2
stage=$(cd "$repository" && python3 -B -m src.ambit.noaa_fixed_b_qualification "$logs/bundle.json")
observer=(-e "observer_session_id=obs-live-$label" -e "observer_session_stage_id=$stage")
control() {
    AMBIT_ANSIBLE_LIMIT="$hosts" "$wrapper" "$playbooks/noaa_oisst_observer_control_v01.yml" \
        "${observer[@]}" -e "ambit_oisst_run_id=$id" -e "ambit_oisst_observer_action=$1"
}
close_capture() {
    trap - EXIT
    local error=0
    control stop > "$logs/observer-stop.log" 2>&1 || error=1
    AMBIT_ANSIBLE_LIMIT="$hosts" "$wrapper" "$playbooks/slurm_observer_session_audit_v01.yml" \
        -e "observer_audit_session_id=obs-live-$label" -e "observer_audit_stage_id=$stage" \
        -e "observer_audit_id=obs-audit-$label" -e "{\"observer_audit_hosts\":$hosts_json}" \
        > "$logs/observer-audit.log" 2>&1 || error=1
    if jq -e '.observer_target != null' "$logs/bundle.json" >/dev/null; then
        control rollback > "$logs/observer-rollback.log" 2>&1 || error=1
    fi
    return "$error"
}
if [[ $id == *-r[cfam][0-9][0-9][0-9] ]]; then
    jq -e --arg stage "$2" --arg previous "$3" '.previous_stage == $stage and .previous_session == $previous' "$logs/bundle.json" >/dev/null || exit 2
fi
AMBIT_ANSIBLE_LIMIT="$hosts" "$wrapper" "$playbooks/hermes_profile_pins_v01.yml" \
    -e "ambit_profiles_id=$id" > "$logs/runtime-pins.log" 2>&1
previous_sessions=$(jq -c '{observer_session_previous_sessions:(.previous_sessions // {})}' "$logs/bundle.json")
AMBIT_ANSIBLE_LIMIT="$hosts" "$wrapper" "$playbooks/slurm_observer_session_activate_v01.yml" \
    "${observer[@]}" -e "observer_session_previous_stage_id=$2" -e "observer_session_previous_session_id=$3" \
    -e "$previous_sessions" \
    -e "{\"observer_session_hosts\":$hosts_json}" -e observer_session_activate=true > "$logs/observer-activate.log" 2>&1
trap close_capture EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
status=0
control check > "$logs/observer-check.log" 2>&1 || status=1
cases=(lost-reply missing worker-fetch login-fetch)
if [[ $id == *-ha[0-9][0-9][0-9] ]]; then cases=(agent); fi
if [[ $id == *-r[cfam][0-9][0-9][0-9] ]]; then
    cases=()
    while IFS= read -r item; do cases+=("$item"); done < <(jq -r '.cases[]' "$logs/bundle.json")
fi
for trial_case in "${cases[@]}"; do
    if (( status != 0 )); then break; fi
    AMBIT_ANSIBLE_LIMIT=white-lion-login "$wrapper" "$playbooks/hermes_science_trial_v01.yml" \
        -e "ambit_profiles_id=$id" -e "ambit_hermes_case=$trial_case" \
        -e "ambit_bundle_sha256=$AMBIT_HERMES_BUNDLE_PIN" -e "ambit_hermes_python=$AMBIT_HERMES_PYTHON" \
        > "$logs/$trial_case-play.log" 2>&1 || status=1
done
close_capture || status=1
# Export the active scope after a failed dispatch as well. The original
# return code and per-case diagnostics remain part of the assignment.
if [[ -f "$repository/temp/obs-audit-$label-white-lion-login.json" ]]; then
    if jq -e '.execution_contract == "ambit.measured-execution/v1"' "$logs/bundle.json" >/dev/null; then
        for host in white-lion-login white-lion-node{4..7}; do
            audit="$repository/temp/obs-audit-$label-$host.json"
            if [[ -f "$audit" ]] && jq -e '
                .capture_terminal.storage | (.streams | keys) != (.archive_terminal_receipts | keys)
            ' "$audit" >/dev/null; then
                AMBIT_ANSIBLE_LIMIT="$hosts" "$wrapper" "$playbooks/noaa_archive_terminals_v01.yml" \
                    -e "recovery_run=$id" -e "recovery_stage=$stage" -e "recovery_apply=true" \
                    -e "{\"recovery_hosts\":$hosts_json}" > "$logs/archive-terminals.log" 2>&1 || status=1
                break
            fi
        done
    fi
    AMBIT_ANSIBLE_LIMIT="$hosts" "$wrapper" "$playbooks/slurm_observer_archive_replay_v01.yml" \
        -e "observer_archive_session_id=obs-live-$label" -e "observer_archive_stage_id=$stage" \
        -e "observer_archive_replay_id=obs-replay-$label" -e observer_archive_analysis_parent=/var/lib/ambit/observer-sessions \
        -e "{\"observer_archive_replay_hosts\":$hosts_json}" > "$logs/archive-replay.log" 2>&1 || status=1
    if [[ -f "$repository/temp/obs-replay-$label-white-lion-login.json" ]]; then
        AMBIT_ANSIBLE_LIMIT="$hosts" "$wrapper" "$playbooks/worker_profile_archive_v01.yml" \
            -e "ambit_profiles_id=$id" -e "observer_session_stage_id=$stage" > "$logs/archive-export.log" 2>&1 || status=1
    fi
fi
AMBIT_ANSIBLE_LIMIT=localhost "$wrapper" "$playbooks/hermes_replay_v01.yml" -i 'localhost,' \
    -e "ambit_profiles_id=$id" -e ambit_replay_phase=site-input > "$logs/job-list.log" 2>&1
if jq -e '.stdout | fromjson | .cases | length > 0' "$logs/fixed-execution.json" >/dev/null; then
    AMBIT_ANSIBLE_LIMIT="$workers" "$wrapper" "$playbooks/noaa_oisst_worker_profiles_site_evidence_v01.yml" \
        -e "ambit_profiles_id=$id" > "$logs/site-policy.log" 2>&1 || status=1
fi
if [[ -f "$logs/sealed-inputs/white-lion-login.json" ]]; then
    replay_phase=replay
    if jq -e '.purpose == "campaign"' "$logs/bundle.json" >/dev/null; then replay_phase=campaign-replay; fi
    if jq -e '.execution_contract == "ambit.measured-execution/v1"' "$logs/bundle.json" >/dev/null; then replay_phase=measured-replay; fi
    AMBIT_ANSIBLE_LIMIT=localhost "$wrapper" "$playbooks/hermes_replay_v01.yml" -i 'localhost,' \
        -e "ambit_profiles_id=$id" -e "ambit_replay_phase=$replay_phase" > "$logs/attribution.log" 2>&1 || status=1
else
    status=1
fi
exit "$status"
