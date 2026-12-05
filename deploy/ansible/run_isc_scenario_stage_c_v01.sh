#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
scenario=${1:?Use s4, s2b, e1a, e1-native, e1-native-r2, e1-p1, s3 or s3-e1}
case "$scenario" in
    s4|s2b|e1a|e1-native|e1-native-r2|e1-p1|s3|s3-e1) ;;
    *) exit 2 ;;
esac
run=ambit-worker-profiles-isc-$scenario
[[ $scenario != s3 ]] || run=ambit-worker-profiles-isc-s3r1
label=${run#ambit-}
stage=obs-stage-20261125-traj-combined-001
native=false
if [[ $scenario == e1-native* || $scenario == s3-e1 ]]; then
    native=true
    stage=obs-stage-isc-e1-native-001
fi
if [[ $scenario == e1-p1 ]]; then
    python3.11 -c 'from src.ambit.isc_perf_probe import START, STOP; import time; assert START <= time.time() < STOP-1200, "Stage P window closed to new live controls"'
    native=true
    stage=obs-stage-isc-p1-e1
fi
previous_stage=obs-stage-20261121-worker-profiles-001
session=obs-live-$label
previous=obs-live-worker-profiles-isc-a002
hosts=white-lion-login:white-lion-node4:white-lion-node5:white-lion-node6:white-lion-node7
host_json='["white-lion-login","white-lion-node4","white-lion-node5","white-lion-node6","white-lion-node7"]'
root=temp/$run
if [[ $scenario == s2b ]]; then
    test -s "$root/historical.dly"
    test -s "$root/historical-receipt.json"
fi
if [[ $scenario == s3 ]]; then
    python3.11 -c 'import json; from pathlib import Path; assert json.loads(Path("review/isc27_v4/stage_c/e1a_qualification.json").read_bytes())["qualified"]'
fi
if [[ $scenario == s3-e1 ]]; then
    python3 -c 'import hashlib,json,sys; from pathlib import Path; p=json.loads(Path(sys.argv[1]).read_bytes()); q=Path("review/isc27_v4/stage_d/e1_live_qualification.json").read_bytes(); assert hashlib.sha256(q).hexdigest()==p["e1_live_qualification_sha256"] and json.loads(q)["qualified"]' "$root/plan.json"
fi
test -f "$root/plan.json" && test ! -e "$root/observer-activate.log"
wrapper=./deploy/ansible/run_white_lion_ansible.sh
archive_options=()
if [[ $native == true ]]; then
    archive_options=(-e observer_archive_recover_delivery_shutdown=true)
fi
site() { AMBIT_ANSIBLE_LIMIT="$hosts" "$wrapper" "deploy/ansible/$1.yml" "${@:2}"; }
control() {
    site noaa_oisst_observer_control_v01 -e "observer_session_id=$session" \
      -e "observer_session_stage_id=$stage" -e "ambit_oisst_run_id=$run" -e "ambit_oisst_observer_action=$1"
}
armed=false
close() {
    local rc=$?
    trap - EXIT INT TERM
    if [[ $armed == true ]]; then
        echo "Stopping, sealing, and restoring the $scenario observer"
        control stop > "$root/observer-stop.log" 2>&1 || rc=1
        site slurm_observer_session_audit_v01 -e "observer_audit_session_id=$session" -e "observer_audit_stage_id=$stage" \
          -e "observer_audit_id=obs-audit-$label" -e "{\"observer_audit_hosts\":$host_json}" \
          > "$root/observer-audit.log" 2>&1 || rc=1
        AMBIT_ANSIBLE_LIMIT="$hosts" "$wrapper" deploy/ansible/isc_scenario_stage_c_terminal_recovery_v01.yml \
          -e "recovery_run=$run" -e "recovery_stage=$stage" -e "{\"recovery_hosts\":$host_json,\"recovery_apply\":true}" \
          > "$root/archive-terminal-recovery.log" 2>&1 || [[ $native == true ]] || rc=1
        site slurm_observer_archive_replay_v01 -e "observer_archive_session_id=$session" -e "observer_archive_stage_id=$stage" \
          -e "observer_archive_replay_id=obs-replay-$label" -e observer_archive_analysis_parent=/var/lib/ambit/observer-sessions \
          -e "{\"observer_archive_replay_hosts\":$host_json}" ${archive_options[@]+"${archive_options[@]}"} \
          > "$root/archive-replay.log" 2>&1 || rc=1
        AMBIT_ANSIBLE_LIMIT="$hosts" "$wrapper" deploy/ansible/isc_scenario_stage_c_restore_v01.yml \
          -e "campaign_observer_run=$run" > "$root/observer-restore.log" 2>&1 || rc=1
        site worker_profile_archive_v01 -e "ambit_profiles_id=$run" -e "observer_session_stage_id=$stage" \
          -e "{\"prof_hosts\":$host_json}" > "$root/archive-export.log" 2>&1 || rc=1
    fi
    exit "$rc"
}
trap close EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
shasum -a 256 -c review/isc27_v4/stage_c/contract.sha256
if [[ $native == true ]]; then
    shasum -a 256 -c review/isc27_v4/stage_d/contract.sha256
fi
echo "Checking and starting the $scenario observer on White Lion"
site campaign_storage_preflight -e campaign_require_storage=true > "$root/storage.log" 2>&1
site slurm_observer_session_activate_v01 -e "observer_session_id=$session" -e "observer_session_stage_id=$stage" \
  -e "observer_session_previous_stage_id=$previous_stage" -e "observer_session_previous_session_id=$previous" \
  -e "{\"observer_session_hosts\":$host_json}" -e observer_session_activate=true > "$root/observer-activate.log" 2>&1 || {
    tail -n 42 "$root/observer-activate.log" >&2
    exit 1
}
armed=true
control check > "$root/observer-check.log" 2>&1
if [[ $scenario == s4 ]]; then
    controller=src/ambit/isc_scenario_detached_login.py
elif [[ $scenario == s2b ]]; then
    controller=src/ambit/isc_gr4j_node_cache_s2b.py
elif [[ $scenario == e1a ]]; then
    controller=src/ambit/isc_e1a_controls.py
elif [[ $native == true ]]; then
    controller="$root/control.py"
else
    controller=src/ambit/isc_s3_restart_chain.py
fi
pin=$(shasum -a 256 "$controller" | cut -d' ' -f1)
workflow_pin=$(shasum -a 256 src/ambit/noaa_oisst_workflow.py | cut -d' ' -f1)
playbook="isc_scenario_${scenario}_v01"
if [[ $scenario == e1-native* || $scenario == e1-p1 ]]; then
    playbook=isc_scenario_e1a_v01
    echo "Running the fixed E1 native qualification controls"
    AMBIT_ANSIBLE_LIMIT=white-lion-login "$wrapper" "deploy/ansible/$playbook.yml" \
      -e "run_id=$run" -e "stage=$stage" -e "isc_e1a_controller_sha256=$pin" \
      > "$root/fixed-controller.log" 2>&1
    exit
elif [[ $scenario == e1a ]]; then
    echo "Running the fixed E1a qualification controls"
elif [[ $scenario == s3-e1 ]]; then
    echo "Running the five fixed S3 chains on the qualified E1 release"
    AMBIT_ANSIBLE_LIMIT=white-lion-login "$wrapper" deploy/ansible/isc_scenario_s3_v01.yml \
      -e "run_id=$run" -e "stage=$stage" -e "isc_s3_controller_sha256=$pin" \
      > "$root/fixed-controller.log" 2>&1
    exit
else
    echo "Running the five fixed $scenario assignments"
fi
AMBIT_ANSIBLE_LIMIT=white-lion-login "$wrapper" "deploy/ansible/$playbook.yml" \
  -e "isc_${scenario}_controller_sha256=$pin" -e "isc_${scenario}_workflow_sha256=$workflow_pin" \
  > "$root/fixed-controller.log" 2>&1
