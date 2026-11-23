#!/usr/bin/env bash
set -euo pipefail
umask 077

if (( $# != 1 )) || [[ ! $1 =~ ^(screen|matrix|restart-check)$ ]]; then
    echo 'usage: run_cavity_qualification_v01.sh screen|matrix|restart-check' >&2
    exit 2
fi
mode=$1
playbooks=$(cd "$(dirname "$0")" && pwd)
repository=$(cd "$playbooks/../.." && pwd)
cd "$repository"
suffix=$mode
[[ $mode != screen ]] || suffix=screen-002
run=ambit-worker-profiles-cavity-$suffix
label=${run#ambit-}
logs="temp/$run"
stage=obs-stage-20261121-worker-profiles-001
previous=obs-live-worker-profiles-cavity-screen
if [[ $mode != screen ]]; then
    previous=obs-live-worker-profiles-cavity-screen-002
fi
[[ -f "$logs/plan.json" && ! -e "$logs/observer-activate.log" ]] || exit 2
wrapper="$playbooks/run_white_lion_ansible.sh"
hosts=white-lion-login:white-lion-node4:white-lion-node5:white-lion-node6:white-lion-node7
hosts_json='["white-lion-login","white-lion-node4","white-lion-node5","white-lion-node6","white-lion-node7"]'

status=0
"$playbooks/run_worker_profile_fixed_v01.sh" "$run" "$stage" "$stage" "$previous" || status=$?
if [[ -f "temp/obs-audit-$label-white-lion-login.json" ]]; then
    AMBIT_ANSIBLE_LIMIT="$hosts" "$wrapper" "$playbooks/slurm_observer_archive_replay_v01.yml" \
        -e "observer_archive_session_id=obs-live-$label" -e "observer_archive_stage_id=$stage" \
        -e "observer_archive_replay_id=obs-replay-$label" \
        -e observer_archive_analysis_parent=/var/lib/ambit/observer-sessions \
        -e "{\"observer_archive_replay_hosts\":$hosts_json}" > "$logs/archive-replay.log" 2>&1 || status=1
    if [[ -f "temp/obs-replay-$label-white-lion-login.json" ]]; then
        AMBIT_ANSIBLE_LIMIT="$hosts" "$wrapper" "$playbooks/worker_profile_archive_v01.yml" \
            -e "ambit_profiles_id=$run" -e "observer_session_stage_id=$stage" \
            > "$logs/archive-export.log" 2>&1 || status=1
    fi
fi
if [[ -f "$logs/fixed-execution.json" && -f "$logs/sealed-inputs/white-lion-node7.tar.gz" ]]; then
    python3 -B -m src.ambit.cavity_qualification_replay "$logs" --output "$logs/attributed-operations.json" \
        > "$logs/local-replay.log" 2>&1 || status=1
fi
exit "$status"
