#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -ne 2 ]]; then
    echo "usage: run_production_native_authority_binding_input_v01.sh RUN_ID /ABSOLUTE/VARS.yml" >&2
    exit 2
fi

run_id="$1"
vars_file="$2"
if [[ ! "$run_id" =~ ^[A-Za-z0-9][A-Za-z0-9._:-]+$ ]]; then
    echo "native binding-input run ID is invalid" >&2
    exit 2
fi
if [[ "$vars_file" != /* || ! -f "$vars_file" || -L "$vars_file" ]]; then
    echo "vars file must be an absolute regular non-symlink file" >&2
    exit 2
fi
vars_file="$(realpath "$vars_file")"

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
project_root="$(cd -- "$script_dir/../.." && pwd -P)"
output="$project_root/temp/${run_id}.native-binding-input.log"
if [[ -e "$output" || -L "$output" ]]; then
    echo "retained native binding-input log already exists: $output" >&2
    exit 2
fi
mkdir -p "$project_root/temp"

AMBIT_ANSIBLE_LIMIT="white-lion-node3"
export AMBIT_ANSIBLE_LIMIT
"$script_dir/run_white_lion_ansible.sh" \
    "$script_dir/production_native_authority_binding_input_v01.yml" \
    -e "@$vars_file" \
    | tee "$output"

echo "native_binding_input_log=$output"
echo "verification=pass"
