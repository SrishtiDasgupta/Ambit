#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "${BASH_SOURCE[0]}")/../.."

window=${1:?Pass the locally recorded operator confirmation of the exclusive window}
hosts=white-lion-login:white-lion-node4:white-lion-node5:white-lion-node6:white-lion-node7
host_json='["white-lion-login","white-lion-node4","white-lion-node5","white-lion-node6","white-lion-node7"]'
stage=obs-stage-20261121-worker-profiles-001
previous=obs-live-worker-profiles-isc-a002
design=docs/ambit/isc_observer_overhead_v1.json
design_pin=54da19ff1224119c4dce6fd8a6cb4ae0e617933544c63ea470bb660b378044bf
controller_pin=$(shasum -a 256 src/ambit/isc_noaa_overhead_arm.py | cut -d' ' -f1)
wrapper=./deploy/ansible/run_white_lion_ansible.sh
site() { AMBIT_ANSIBLE_LIMIT="$hosts" "$wrapper" "deploy/ansible/$1.yml" "${@:2}"; }
preflight() { site isc_observer_overhead_preflight_v01 -e "overhead_preflight_id=isc-overhead-preflight-$1"; }
check() {
    python3.11 -m src.ambit.isc_observer_overhead_stage_c "$@"
}
test "$(shasum -a 256 "$design" | cut -d' ' -f1)" = "$design_pin"
shasum -a 256 -c review/isc27_v4/stage_c/contract.sha256
check window "$window"

for number in 01 02 03 04; do
    test ! -e "temp/ambit-noaa-observation-h$number"
done
preflight c-base
baseline=temp/isc-overhead-preflight-c-base.json
check state "$baseline" "$baseline"

for number in 01 02 03 04; do
    check window "$window"
    arm=ambit-noaa-observation-h$number
    root=temp/$arm
    observer_run=ambit-worker-profiles-noaa-oh$number
    label=${observer_run#ambit-}
    session=obs-live-$label
    mode=OFF
    [[ $number != 01 && $number != 04 ]] || mode=ON
    mkdir "$root" "temp/$observer_run"
    echo "Starting RF914 arm $number ($mode)"
    preflight "c-h$number-before" > "$root/preflight-before.log" 2>&1
    check state "$baseline" "temp/isc-overhead-preflight-c-h$number-before.json"
    armed=false
    close_arm() {
        local rc=$?
        trap - EXIT INT TERM
        if [[ $armed == true ]]; then
            site noaa_oisst_observer_control_v01 -e "observer_session_id=$session" \
                -e "observer_session_stage_id=$stage" -e "ambit_oisst_run_id=$observer_run" \
                -e ambit_oisst_observer_action=stop > "$root/observer-stop.log" 2>&1 || rc=1
            site slurm_observer_session_audit_v01 -e "observer_audit_session_id=$session" \
                -e "observer_audit_stage_id=$stage" -e "observer_audit_id=obs-audit-$label" \
                -e "{\"observer_audit_hosts\":$host_json}" > "$root/observer-audit.log" 2>&1 || rc=1
        fi
        preflight "c-h$number-after" > "$root/preflight-after.log" 2>&1 || rc=1
        check state "$baseline" "temp/isc-overhead-preflight-c-h$number-after.json" || rc=1
        if [[ $armed == true ]]; then
            site slurm_observer_archive_replay_v01 -e "observer_archive_session_id=$session" \
                -e "observer_archive_stage_id=$stage" -e "observer_archive_replay_id=obs-replay-$label" \
                -e observer_archive_analysis_parent=/var/lib/ambit/observer-sessions \
                -e "{\"observer_archive_replay_hosts\":$host_json}" > "$root/archive-replay.log" 2>&1 || rc=1
            site worker_profile_archive_v01 -e "ambit_profiles_id=$observer_run" \
                -e "observer_session_stage_id=$stage" -e "{\"prof_hosts\":$host_json}" \
                > "$root/archive-export.log" 2>&1 || rc=1
        fi
        set -e
        return "$rc"
    }
    trap close_arm EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM
    if [[ $mode == ON ]]; then
        site slurm_observer_session_activate_v01 -e "observer_session_id=$session" \
            -e "observer_session_stage_id=$stage" -e "observer_session_previous_stage_id=$stage" \
            -e "observer_session_previous_session_id=$previous" \
            -e "{\"observer_session_hosts\":$host_json}" -e observer_session_activate=true \
            > "$root/observer-activate.log" 2>&1
        armed=true
        site noaa_oisst_observer_control_v01 -e "observer_session_id=$session" \
            -e "observer_session_stage_id=$stage" -e "ambit_oisst_run_id=$observer_run" \
            -e ambit_oisst_observer_action=check > "$root/observer-check.log" 2>&1
    fi
    AMBIT_ANSIBLE_LIMIT=white-lion-login "$wrapper" deploy/ansible/isc_noaa_overhead_arm_v01.yml \
        -e "overhead_arm_id=$arm" -e "overhead_verified_mode=$mode" \
        -e "overhead_design_sha256=$design_pin" -e "overhead_controller_sha256=$controller_pin" \
        > "$root/arm.log" 2>&1
    close_arm
done
