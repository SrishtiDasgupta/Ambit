#!/usr/bin/env bash
set -euo pipefail
umask 077

if (( $# != 1 )) || [[ ! $1 = /*/plan.json || ! -f $1 ]]; then
    echo 'usage: run_noaa_oisst_profile_campaign_v01.sh /absolute/path/to/plan.json' >&2
    exit 2
fi

plan=$1
campaign=$(dirname "$plan")
playbooks=$(cd "$(dirname "$0")" && pwd)
repository=$(cd "$playbooks/../.." && pwd)
wrapper="$playbooks/run_white_lion_ansible.sh"
cd "$repository"
[[ ! -e "$campaign/start-receipt.json" ]] || exit 2
export AMBIT_PROFILE_CAMPAIGN_PLAN="$plan"
AMBIT_PROFILE_CAMPAIGN_SHA256=$(shasum -a 256 "$plan" | cut -d' ' -f1)
export AMBIT_PROFILE_CAMPAIGN_SHA256
python3 - "$plan" "$campaign/start-receipt.json" "$AMBIT_PROFILE_CAMPAIGN_SHA256" <<'PY'
import json
from pathlib import Path
import sys
from src.ambit.noaa_oisst_profile_agent import blocks

plan = json.loads(Path(sys.argv[1]).read_bytes())
if plan['blocks'] != blocks() or plan['qualification']['validated'] is not True:
    raise ValueError('unqualified or altered profile campaign')
with Path(sys.argv[2]).open('x') as stream:
    json.dump({'plan_sha256': sys.argv[3], 'blocks': plan['blocks']}, stream, indent=2)
PY

stage=obs-stage-20261121-worker-profiles-001
previous=obs-live-worker-profiles-noaa-mixedb
hosts=white-lion-login:white-lion-node4:white-lion-node5:white-lion-node6:white-lion-node7
workers=white-lion-node4:white-lion-node5:white-lion-node6:white-lion-node7
hosts_json='["white-lion-login","white-lion-node4","white-lion-node5","white-lion-node6","white-lion-node7"]'

for number in 01 02 03 04 05; do
    id="ambit-worker-profiles-noaa-ag$number"
    label=${id#ambit-}
    logs="$repository/temp/$id"
    mkdir -m 0700 "$logs"
    [[ $(shasum -a 256 "$plan" | cut -d' ' -f1) == "$AMBIT_PROFILE_CAMPAIGN_SHA256" ]] || exit 2
    echo "Starting fixed-order agent block $number, $id"
    run_rc=0
    "$playbooks/run_worker_profile_fixed_v01.sh" "$id" "$stage" "$stage" "$previous" || run_rc=$?
    if [[ -f "$logs/fixed-execution.json" ]]; then
        AMBIT_ANSIBLE_LIMIT="$workers" "$wrapper" "$playbooks/noaa_oisst_worker_profiles_site_evidence_v01.yml" \
            -e "ambit_profiles_id=$id" > "$logs/site-policy.log" 2>&1 || run_rc=1
    fi
    if [[ -f "temp/obs-audit-$label-white-lion-login.json" ]]; then
        AMBIT_ANSIBLE_LIMIT="$hosts" "$wrapper" "$playbooks/slurm_observer_archive_replay_v01.yml" \
            -e "observer_archive_session_id=obs-live-$label" -e "observer_archive_stage_id=$stage" \
            -e "observer_archive_replay_id=obs-replay-$label" \
            -e observer_archive_analysis_parent=/var/lib/ambit/observer-sessions \
            -e "{\"observer_archive_replay_hosts\":$hosts_json}" > "$logs/archive-replay.log" 2>&1 || run_rc=1
        if [[ -f "temp/obs-replay-$label-white-lion-login.json" ]]; then
            AMBIT_ANSIBLE_LIMIT="$hosts" "$wrapper" "$playbooks/worker_profile_archive_v01.yml" \
                -e "ambit_profiles_id=$id" -e "observer_session_stage_id=$stage" \
                > "$logs/archive-export.log" 2>&1 || run_rc=1
        fi
    fi
    if [[ -f "$logs/sealed-inputs/white-lion-login.tar.gz" && -f "$logs/site-policy-white-lion-node4.json" ]]; then
        python3 -B -m src.ambit.noaa_oisst_worker_profile_replay "$logs" \
            --output "$logs/attributed-operations-qualified.json" > "$logs/local-replay.log" 2>&1 || true
    fi
    if (( run_rc != 0 )); then
        echo "Block $number stopped. Retained evidence is in $logs."
        exit "$run_rc"
    fi
    echo "Finished block $number and retained its trials and source evidence."
    previous="obs-live-$label"
done
