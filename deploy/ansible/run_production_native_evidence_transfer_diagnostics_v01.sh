#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -lt 4 ]]; then
    echo "usage: run_production_native_evidence_transfer_diagnostics_v01.sh RUN_ID JOB_ID STEP_NUMBER NODE [NODE ...]" >&2
    exit 2
fi

run_id="$1"
job_id="$2"
step_number="$3"
shift 3
nodes=("$@")

if [[ ! "$run_id" =~ ^[A-Za-z0-9][A-Za-z0-9._:-]{0,255}$ ]]; then
    echo "run ID is invalid" >&2
    exit 2
fi
if [[ ! "$job_id" =~ ^[1-9][0-9]*$ ]]; then
    echo "job ID must be a positive integer" >&2
    exit 2
fi
if [[ ! "$step_number" =~ ^(0|[1-9][0-9]*)$ ]]; then
    echo "step number must be a non-negative integer" >&2
    exit 2
fi
if [[ "${#nodes[@]}" -lt 2 ]]; then
    echo "at least two expected nodes are required" >&2
    exit 2
fi

for ((index = 0; index < ${#nodes[@]}; index++)); do
    node="${nodes[$index]}"
    if [[ ! "$node" =~ ^white-lion-node(-small|[1-9][0-9]*)$ ]]; then
        echo "invalid White Lion compute node: $node" >&2
        exit 2
    fi
    if ((index > 0)) && [[ "${nodes[$((index - 1))]}" > "$node" ]]; then
        echo "expected nodes must be sorted" >&2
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
playbook="$script_dir/production_native_evidence_transfer_diagnostics_v01.yml"
output_base="$project_root/temp/ambit-native-transfer-job-${job_id}-step-${step_number}-diagnostic"
sequence=1
output="${output_base}-$(printf '%03d' "$sequence").log"
while [[ -e "$output" || -L "$output" ]]; do
    sequence=$((sequence + 1))
    output="${output_base}-$(printf '%03d' "$sequence").log"
done
mkdir -p "$project_root/temp"

expected_nodes_json="["
separator=""
for node in "${nodes[@]}"; do
    expected_nodes_json+="${separator}\"$node\""
    separator=,
done
expected_nodes_json+="]"

AMBIT_ANSIBLE_LIMIT=white-lion-login
export AMBIT_ANSIBLE_LIMIT

"$script_dir/run_white_lion_ansible.sh" \
    "$playbook" \
    -e "ambit_native_transfer_diagnostic_run_id=$run_id" \
    -e "ambit_native_transfer_diagnostic_job_id=$job_id" \
    -e "ambit_native_transfer_diagnostic_step_number=$step_number" \
    -e "{\"ambit_native_transfer_diagnostic_expected_nodes\":$expected_nodes_json}" \
    | tee "$output"

echo "saved=$output"
