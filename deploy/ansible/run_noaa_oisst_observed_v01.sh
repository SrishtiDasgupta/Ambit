#!/usr/bin/env bash
set -euo pipefail
umask 077

if (( $# > 1 )); then
    echo 'usage: run_noaa_oisst_observed_v01.sh [unique-lowercase-label]' >&2
    exit 2
fi

playbooks=$(cd "$(dirname "$0")" && pwd)
repository=$(cd "$playbooks/../.." && pwd)
wrapper="$playbooks/run_white_lion_ansible.sh"
mode=${AMBIT_OISST_MODE:-routes}
stamp=$(date -u +%Y%m%dt%H%M%Sz)
case "$mode" in
    routes)
        label=${1:-$stamp}
        workflow_play="$playbooks/noaa_oisst_paired_feasibility_v01.yml"
        previous_default=obs-live-20261120-split-ckpt-002
        ;;
    controllers)
        label=${1:-controller-$stamp}
        workflow_play="$playbooks/noaa_oisst_controller_pilot_v01.yml"
        previous_default=obs-live-oisst-20261120t205347z
        ;;
    policy-fixed|policy-agent|policy-repeat|policy-qualify)
        label=${1:-$mode-$stamp}
        workflow_play="$playbooks/noaa_oisst_controller_pilot_v01.yml"
        previous_default=obs-live-oisst-listener-20261120t221634z
        stage_default=obs-stage-20261120-listener-001
        ;;
    *) echo 'Unknown NOAA run mode.' >&2; exit 2 ;;
esac
stage=${AMBIT_OISST_OBSERVER_STAGE:-${stage_default:-obs-stage-20261119-fast-001}}
previous_stage=${AMBIT_OISST_PREVIOUS_STAGE:-$stage}
previous=${AMBIT_OISST_PREVIOUS_SESSION:-$previous_default}
shared_root=${AMBIT_OISST_SHARED_ROOT:-/nfshome/user_srishti}
base_python=${AMBIT_OISST_BASE_PYTHON:-/usr/bin/python3.10}

if [[ ! $label =~ ^[a-z0-9-]{1,30}$ || ! $stage =~ ^obs-stage-[a-z0-9-]{1,48}$ ||
      ! $previous_stage =~ ^obs-stage-[a-z0-9-]{1,48}$ || ! $previous =~ ^obs-live-[a-z0-9-]{1,36}$ ]]; then
    echo 'Invalid NOAA run label or observer receipt ID.' >&2
    exit 2
fi

run_id="ambit-oisst-$label"
session="obs-live-oisst-$label"
audit="obs-audit-oisst-$label"
local_run="$repository/temp/$run_id"
hosts=(white-lion-login white-lion-node4 white-lion-node5 white-lion-node6 white-lion-node7)
hosts_json='["white-lion-login","white-lion-node4","white-lion-node5","white-lion-node6","white-lion-node7"]'
scope=$(IFS=:; echo "${hosts[*]}")
for host in "${hosts[@]}"; do
    for receipt in "$stage" "$previous_stage" "$previous"; do
        if [[ ! -f "$repository/temp/$receipt-$host.json" ]]; then
            echo "Missing reviewed observer receipt: $receipt-$host.json" >&2
            exit 2
        fi
    done
done
mkdir -m 0700 "$local_run"

workload_args=(
    -e "ambit_oisst_run_id=$run_id"
    -e "ambit_oisst_shared_root=$shared_root"
    -e "ambit_oisst_python=$base_python"
    -e ambit_oisst_bootstrap=true
)
if [[ $mode == policy-* ]]; then
    workload_args+=(-e "ambit_oisst_study=${mode#policy-}")
fi
if [[ ${AMBIT_OISST_FILESYSTEM_SCOPE:-false} == true ]]; then
    if [[ $mode != policy-qualify ]]; then
        echo 'The dedicated login cgroup requires the fixed NOAA qualification.' >&2
        exit 2
    fi
    workload_args+=(-e "ambit_oisst_filesystem_stage=$stage")
fi
if [[ $mode == policy-agent || $mode == policy-repeat ]]; then
    workload_args+=(-e "ambit_oisst_fixed_label=${AMBIT_OISST_FIXED_LABEL:-policy-fixed-20261120t225425z}")
fi
if [[ $mode == policy-repeat ]]; then
    workload_args+=(-e "ambit_oisst_qualification_label=${AMBIT_OISST_QUALIFICATION_LABEL:?Set the reviewed qualification label.}"
        -e "ambit_oisst_repeat_block=${AMBIT_OISST_REPEAT_BLOCK:?Set the frozen repeat block.}")
fi
observer_args=(
    -e "observer_session_id=$session"
    -e "observer_session_stage_id=$stage"
    -e "ambit_oisst_run_id=$run_id"
)
armed=false

control_observer() {
    local action=$1
    AMBIT_ANSIBLE_LIMIT="$scope" "$wrapper" "$playbooks/noaa_oisst_observer_control_v01.yml" \
        "${observer_args[@]}" -e "ambit_oisst_observer_action=$action" \
        2>&1 | tee "$local_run/observer-$action.log"
}

finish() {
    local result=$?
    trap - EXIT
    if [[ $armed == true ]]; then
        if control_observer stop; then
            if (( result != 130 && result != 143 )); then
                AMBIT_ANSIBLE_LIMIT=white-lion-login "$wrapper" "$playbooks/noaa_oisst_retained_reports_v01.yml" \
                    "${workload_args[@]}" 2>&1 | tee "$local_run/workload-reports.log" \
                    || { (( result != 0 )) || result=1; }
                AMBIT_ANSIBLE_LIMIT="$scope" "$wrapper" "$playbooks/slurm_observer_session_audit_v01.yml" \
                    -e "observer_audit_session_id=$session" \
                    -e "observer_audit_stage_id=$stage" \
                    -e "observer_audit_id=$audit" \
                    -e "{\"observer_audit_hosts\":$hosts_json}" \
                    2>&1 | tee "$local_run/observer-audit.log" || { (( result != 0 )) || result=1; }
            fi
        else
            echo "Observer shutdown has an unresolved host outcome. Inspect $local_run/observer-stop.log." >&2
            if (( result == 0 )); then result=1; fi
        fi
    fi
    echo "NOAA run reports: $local_run"
    exit "$result"
}

trap finish EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# Dependency fetching and the separate reference calculation happen before capture.
AMBIT_ANSIBLE_LIMIT=white-lion-login "$wrapper" "$workflow_play" \
    --tags oisst_prepare "${workload_args[@]}" 2>&1 | tee "$local_run/prepare.log"

AMBIT_ANSIBLE_LIMIT="$scope" "$wrapper" "$playbooks/slurm_observer_session_activate_v01.yml" \
    "${observer_args[@]}" \
    -e "observer_session_previous_stage_id=$previous_stage" \
    -e "observer_session_previous_session_id=$previous" \
    -e "{\"observer_session_hosts\":$hosts_json}" \
    -e observer_session_activate=true 2>&1 | tee "$local_run/observer-activate.log"
armed=true
control_observer check

AMBIT_ANSIBLE_LIMIT=white-lion-login "$wrapper" "$workflow_play" \
    --tags oisst_execute "${workload_args[@]}" 2>&1 | tee "$local_run/execute.log"
