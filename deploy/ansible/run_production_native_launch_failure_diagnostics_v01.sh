#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -lt 3 ]]; then
    echo "usage: run_production_native_launch_failure_diagnostics_v01.sh JOB_ID STEP_NUMBER NODE [NODE ...]" >&2
    exit 2
fi

job_id="$1"
step_number="$2"
shift 2
nodes=("$@")

if [[ ! "$job_id" =~ ^[1-9][0-9]*$ ]]; then
    echo "job ID must be a positive integer" >&2
    exit 2
fi
if [[ ! "$step_number" =~ ^(0|[1-9][0-9]*)$ ]]; then
    echo "step number must be a non-negative integer" >&2
    exit 2
fi

for ((index = 0; index < ${#nodes[@]}; index++)); do
    node="${nodes[$index]}"
    if [[ ! "$node" =~ ^white-lion-node(-small|[1-9][0-9]*)$ ]]; then
        echo "invalid White Lion compute node: $node" >&2
        exit 2
    fi
    for ((prior = 0; prior < index; prior++)); do
        if [[ "${nodes[$prior]}" == "$node" ]]; then
            echo "duplicate White Lion compute node: $node" >&2
            exit 2
        fi
    done
done

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
project_root="$(cd -- "$script_dir/../.." && pwd -P)"
playbook="$script_dir/production_native_launch_failure_diagnostics_v01.yml"
output_base="$project_root/temp/ambit-native-launch-job-${job_id}-step-${step_number}-diagnostic"
sequence=1
output="${output_base}-$(printf '%03d' "$sequence").log"
while [[ -e "$output" || -L "$output" ]]; do
    sequence=$((sequence + 1))
    output="${output_base}-$(printf '%03d' "$sequence").log"
done
mkdir -p "$project_root/temp"

limit=""
expected_nodes_json="["
separator=""
for node in "${nodes[@]}"; do
    limit+="${limit:+:}$node"
    expected_nodes_json+="${separator}\"$node\""
    separator=,
done
expected_nodes_json+="]"

AMBIT_ANSIBLE_LIMIT="$limit"
export AMBIT_ANSIBLE_LIMIT

"$script_dir/run_white_lion_ansible.sh" \
    "$playbook" \
    -e "ambit_native_launch_diagnostic_job_id=$job_id" \
    -e "ambit_native_launch_diagnostic_step_number=$step_number" \
    -e "ambit_native_launch_diagnostic_journalctl_sha256=ca3b76ba26742083629418e1105c24d0617b26892a475ee1f8b93431e7c353b3" \
    -e "{\"ambit_native_launch_diagnostic_expected_nodes\":$expected_nodes_json}" \
    | tee "$output"

echo "saved=$output"
echo "=== compact native launch failure summary ==="
(
    rg -n \
        'ambit-native-launch-node-v01|request is incomplete|failed|failure|response|capture-failure|verification' \
        "$output" || true
) | tail -n 200
