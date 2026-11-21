#!/usr/bin/env bash
set -euo pipefail
umask 077

if (( $# != 1 )) || [[ ! $1 =~ ^policy-(agent|repeat|fixed|qualify)-[a-z0-9-]{1,16}$ ]] || (( ${#1} > 30 )); then
    echo 'usage: run_noaa_oisst_policy_replay_v01.sh RUN_LABEL' >&2
    exit 2
fi
label=$1
playbooks=$(cd "$(dirname "$0")" && pwd)
repository=$(cd "$playbooks/../.." && pwd)
wrapper="$playbooks/run_white_lion_ansible.sh"
stage=${AMBIT_OISST_OBSERVER_STAGE:-obs-stage-20261120-listener-001}
scope=white-lion-login:white-lion-node4:white-lion-node5:white-lion-node6:white-lion-node7
hosts='["white-lion-login","white-lion-node4","white-lion-node5","white-lion-node6","white-lion-node7"]'
local_run="$repository/temp/ambit-oisst-$label"

AMBIT_ANSIBLE_LIMIT="$scope" "$wrapper" "$playbooks/slurm_observer_archive_replay_v01.yml" \
    -e "observer_archive_session_id=obs-live-oisst-$label" \
    -e "observer_archive_stage_id=$stage" \
    -e "observer_archive_replay_id=obs-replay-oisst-$label" \
    -e observer_archive_analysis_parent=/var/lib/ambit/observer-sessions \
    -e "{\"observer_archive_replay_hosts\":$hosts}" 2>&1 | tee "$local_run/replay.log"

AMBIT_ANSIBLE_LIMIT="$scope" "$wrapper" "$playbooks/noaa_oisst_native_join_v01.yml" \
    -e "ambit_oisst_join_label=$label" -e "ambit_oisst_join_stage=$stage" 2>&1 | tee "$local_run/native-join.log"
