#!/usr/bin/env bash
set -euo pipefail
umask 077

playbooks=$(cd "$(dirname "$0")" && pwd)
cd "$playbooks/../.."
campaign=temp/ambit-heat-profile-agent-v02
[[ $# == 0 && -f $campaign/plan.json && ! -e $campaign/start-receipt.json ]] || exit 2
wrapper="$playbooks/run_white_lion_ansible.sh"
hosts=white-lion-login:white-lion-node4:white-lion-node5:white-lion-node6:white-lion-node7
hosts_json='["white-lion-login","white-lion-node4","white-lion-node5","white-lion-node6","white-lion-node7"]'
stage=obs-stage-20261122-heat-fs-ag-v01
previous_stage=$stage
previous_session=obs-live-worker-profiles-heat-ag01
AMBIT_HEAT_AGENT_PLAN_PIN=$(shasum -a 256 "$campaign/plan.json" | cut -d ' ' -f 1)
export AMBIT_HEAT_AGENT_PLAN_PIN

python3.11 -B -m src.ambit.heat_profile_agent_report start "$campaign"

for number in 21 22 23 24 25; do
    run=ambit-worker-profiles-heat-ag$number
    label=${run#ambit-}
    logs="temp/$run"
    mkdir -m 0700 "$logs"
    echo "Preflight for heat block $number"
    AMBIT_ANSIBLE_LIMIT="$hosts" "$wrapper" "$playbooks/heat_profile_agent_preflight_v01.yml" \
        -e "heat_agent_block=$run" -e "heat_agent_plan_pin=$AMBIT_HEAT_AGENT_PLAN_PIN" > "$logs/preflight.log" 2>&1
    echo "Starting heat block $number"
    status=0
    "$playbooks/run_worker_profile_fixed_v01.sh" "$run" "$stage" "$previous_stage" "$previous_session" || status=$?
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
    python3.11 -B -m src.ambit.heat_profile_agent_report block "$campaign" "$logs" || status=1
    if (( status != 0 )); then
        echo "Stopped at assigned block $number after preserving available receipts"
        python3.11 -B -m src.ambit.heat_profile_agent_report campaign "$campaign"
        exit "$status"
    fi
    echo "Closed and replayed heat block $number"
    previous_stage=$stage
    previous_session=obs-live-$label
done
python3.11 -B -m src.ambit.heat_profile_agent_report campaign "$campaign"
