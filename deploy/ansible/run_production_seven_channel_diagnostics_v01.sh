#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -ne 1 ]]; then
    echo "usage: $0 RUN_ID" >&2
    exit 2
fi

run_id="$1"
if [[ ! "$run_id" =~ ^production-seven-channel-qualification-[0-9]{8}-[0-9]{3}$ ]]; then
    echo "RUN_ID has an invalid format: $run_id" >&2
    exit 2
fi

ansible_limit="${AMBIT_ANSIBLE_LIMIT:-white-lion-node3}"
if [[ "$ansible_limit" != "white-lion-node3" ]]; then
    echo "seven-channel diagnostics require AMBIT_ANSIBLE_LIMIT=white-lion-node3" >&2
    exit 2
fi
export AMBIT_ANSIBLE_LIMIT="$ansible_limit"

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "$script_dir/run_white_lion_ansible.sh" \
    "$script_dir/production_seven_channel_diagnostics_v01.yml" \
    -e "ambit_p7_diagnostic_run_id=$run_id"
