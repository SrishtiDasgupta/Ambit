#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -ne 3 ]]; then
    echo "usage: run_lammps_distributed_attempt_capture_v01.sh STATIC_PROFILE ATTEMPT_PROFILE EXPECTED_NODE" >&2
    exit 2
fi

static_profile="$1"
attempt_profile="$2"
expected_node="$3"
if [[ "$static_profile" != /* || ! -f "$static_profile" || -L "$static_profile" ]]; then
    echo "static profile must be an absolute regular non-symlink file" >&2
    exit 2
fi
if [[ "$attempt_profile" != /* || ! -f "$attempt_profile" || -L "$attempt_profile" ]]; then
    echo "attempt profile must be an absolute regular non-symlink file" >&2
    exit 2
fi
if [[ ! "$expected_node" =~ ^white-lion-node([1-9]|1[0-6])$ ]]; then
    echo "expected node is outside the White Lion pilot compute set" >&2
    exit 2
fi

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
playbook="$script_dir/lammps_distributed_attempt_capture_v01.yml"
if [[ ! -f "$playbook" || -L "$playbook" ]]; then
    echo "capture playbook is unavailable or unsafe" >&2
    exit 2
fi

AMBIT_ANSIBLE_LIMIT="$expected_node"
export AMBIT_ANSIBLE_LIMIT

exec "$script_dir/run_white_lion_ansible.sh" \
    "$playbook" \
    -e "@$static_profile" \
    -e "@$attempt_profile" \
    -e "ambit_lammps_capture_target_group=$expected_node" \
    -e "ambit_lammps_capture_expected_node=$expected_node"
