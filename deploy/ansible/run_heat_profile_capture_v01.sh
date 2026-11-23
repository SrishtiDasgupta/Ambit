#!/usr/bin/env bash
set -euo pipefail
umask 077

if (( $# != 2 )) || [[ ! $1 =~ ^(control|pair)$ || ! $2 =~ ^(001|002)$ ]]; then
    echo 'usage: run_heat_profile_capture_v01.sh control|pair REVISION' >&2
    exit 2
fi
mode=$1
revision=$2
playbooks=$(cd "$(dirname "$0")" && pwd)
repository=$(cd "$playbooks/../.." && pwd)
cd "$repository"
stage=obs-stage-20261122-heat-fs-$revision
run=ambit-worker-profiles-heat-ctl-$revision
previous_stage=obs-stage-20261121-worker-profiles-001
previous=obs-live-worker-profiles-cavity-restart-check
if [[ $revision == 002 ]]; then
    previous_stage=obs-stage-20261122-heat-fs-001
    previous=obs-live-worker-profiles-heat-ctl-001
fi
if [[ $mode == pair ]]; then
    [[ -s temp/$run/qualification.json ]] || exit 2
    previous_stage=$stage
    previous=obs-live-${run#ambit-}
    run=ambit-worker-profiles-heat-$revision
fi
label=${run#ambit-}
logs="temp/$run"
[[ -f "$logs/plan.json" && ! -e "$logs/observer-activate.log" ]] || exit 2
wrapper="$playbooks/run_white_lion_ansible.sh"
hosts=white-lion-login:white-lion-node4:white-lion-node5:white-lion-node6:white-lion-node7
hosts_json='["white-lion-login","white-lion-node4","white-lion-node5","white-lion-node6","white-lion-node7"]'

status=0
"$playbooks/run_worker_profile_fixed_v01.sh" "$run" "$stage" "$previous_stage" "$previous" || status=$?
if [[ -f "temp/obs-audit-$label-white-lion-login.json" ]]; then
    AMBIT_ANSIBLE_LIMIT="$hosts" "$wrapper" "$playbooks/slurm_observer_archive_replay_v01.yml" \
        -e "observer_archive_session_id=obs-live-$label" -e "observer_archive_stage_id=$stage" \
        -e "observer_archive_replay_id=obs-replay-$label" \
        -e observer_archive_analysis_parent=/var/lib/ambit/observer-sessions \
        -e "{\"observer_archive_replay_hosts\":$hosts_json}" > "$logs/archive-replay.log" 2>&1 || status=1
    if [[ -f "temp/obs-replay-$label-white-lion-login.json" ]]; then
        AMBIT_ANSIBLE_LIMIT="$hosts" "$wrapper" "$playbooks/worker_profile_archive_v01.yml" \
            -e "ambit_profiles_id=$run" -e "observer_session_stage_id=$stage" > "$logs/archive-export.log" 2>&1 || status=1
    fi
fi
exit "$status"
